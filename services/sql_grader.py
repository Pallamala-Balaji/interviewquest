import json
import re
import sqlite3
import time
from dataclasses import dataclass, field

MAX_LENGTH = 2000       # longest answer accepted
MAX_ROWS = 1000         # most rows sent back
MAX_SECONDS = 2.0       # a query running longer than this is stopped
MAX_PAGES = 2000        # caps the memory a query can use
DENIED_FUNCTIONS = {'load_extension'}

READ = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
WRITE = {sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE}


@dataclass
class Outcome:
    status: str                                   # 'error', 'wrong', or 'correct'
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    truncated: bool = False
    error: str = ''
    reason: str = ''                              # 'columns', 'rows', or 'values' when the answer is wrong


def _authorizer(mode):
    """Decide, action by action, what the player's statement may do."""
    allowed = (READ | WRITE) if mode == 'modify' else READ

    def check(action, arg1, arg2, db_name, source):
        if action == sqlite3.SQLITE_FUNCTION and (arg2 or '').lower() in DENIED_FUNCTIONS:
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY
    return check


def _open(setup_sql, mode):
    """A brand-new in-memory database with the practice tables, locked down for the player."""
    conn = sqlite3.connect(':memory:', isolation_level=None)     # no hidden BEGIN, so only the player's statement runs
    conn.executescript(setup_sql)
    conn.execute('PRAGMA max_page_count = {}'.format(MAX_PAGES))
    if mode == 'select':
        conn.execute('PRAGMA query_only = ON')
    deadline = time.monotonic() + MAX_SECONDS
    conn.set_authorizer(_authorizer(mode))
    conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 1000)
    return conn


def _unlock(conn):
    """Remove the limits so the stage's own trusted queries can run."""
    conn.set_authorizer(None)
    conn.set_progress_handler(None, 0)


def _plain(value):
    return value.hex() if isinstance(value, (bytes, bytearray)) else value


def _fetch(cursor):
    columns = [item[0] for item in cursor.description] if cursor.description else []
    rows = cursor.fetchmany(MAX_ROWS + 1)
    truncated = len(rows) > MAX_ROWS
    return columns, [[_plain(v) for v in row] for row in rows[:MAX_ROWS]], truncated


def _friendly(error):
    text = str(error)
    if 'not authorized' in text:
        return 'That kind of statement is not allowed in this stage.'
    if 'interrupted' in text:
        return 'Your query took too long and was stopped.'
    if 'one statement at a time' in text:
        return 'Write one statement at a time.'
    return text[0].upper() + text[1:] if text else 'Something went wrong.'


def _number(value):
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return round(float(value), 6)
    return value


def _sort_key(row):
    return json.dumps(row, default=str)


def same_rows(player_rows, expected_rows, ordered):
    """Compare two results. Numbers compare as numbers, NULL equals only NULL, duplicates are kept.

    If the solution has an ORDER BY the order must match. Otherwise both lists are sorted first.
    """
    first = [[_number(v) for v in row] for row in player_rows]
    second = [[_number(v) for v in row] for row in expected_rows]
    if not ordered:
        first.sort(key=_sort_key)
        second.sort(key=_sort_key)
    return first == second


def describe_schema(setup_sql):
    """The tables and columns the player can use, for the bar along the bottom of the screen."""
    conn = sqlite3.connect(':memory:')
    try:
        conn.executescript(setup_sql)
        names = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        tables = []
        for name in names:
            columns = [r[1] for r in conn.execute('PRAGMA table_info("{}")'.format(name.replace('"', '')))]
            tables.append({'name': name, 'columns': columns})
        return tables
    finally:
        conn.close()


def _expected(stage):
    """Run the stage's own solution (trusted) and return its result."""
    conn = sqlite3.connect(':memory:')
    try:
        conn.executescript(stage.setup_sql)
        cursor = conn.execute(stage.solution_sql)
        if stage.check_mode == 'modify':
            cursor.fetchall()
            cursor = conn.execute(stage.verify_sql)
        return _fetch(cursor)
    finally:
        conn.close()


def grade(stage, player_sql):
    """Run the player's answer in a locked-down copy of the practice tables and compare it with the solution."""
    if not isinstance(player_sql, str) or not player_sql.strip():
        return Outcome('error', error='Write a query first.')
    if len(player_sql) > MAX_LENGTH:
        return Outcome('error', error='Your answer is too long.')

    conn = None
    try:
        conn = _open(stage.setup_sql, stage.check_mode)
        cursor = conn.execute(player_sql)
        if stage.check_mode == 'modify':
            cursor.fetchall()
            _unlock(conn)
            cursor = conn.execute(stage.verify_sql)
        columns, rows, truncated = _fetch(cursor)
    except sqlite3.Error as error:
        return Outcome('error', error=_friendly(error))
    finally:
        if conn is not None:
            conn.close()

    expected_columns, expected_rows, _ = _expected(stage)
    ordered = bool(re.search(r'\border\s+by\b', stage.solution_sql, re.IGNORECASE))
    outcome = Outcome('wrong', columns=columns, rows=rows, truncated=truncated)
    if len(columns) != len(expected_columns):
        outcome.reason = 'columns'
    elif truncated or len(rows) != len(expected_rows):
        outcome.reason = 'rows'
    elif not same_rows(rows, expected_rows, ordered):
        outcome.reason = 'values'
    else:
        outcome.status = 'correct'
    return outcome