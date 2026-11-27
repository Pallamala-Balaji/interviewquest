from types import SimpleNamespace

import pytest

import services.sql_grader as grader
from services.sql_grader import describe_schema, grade, same_rows

SETUP = """
CREATE TABLE t (id INTEGER PRIMARY KEY, name TEXT, n INTEGER);
INSERT INTO t VALUES (1, 'a', 10), (2, 'b', 20), (3, 'c', NULL), (4, 'a', 10);
"""


def stage(solution, mode='select', verify=None, setup=SETUP):
    return SimpleNamespace(setup_sql=setup, solution_sql=solution, check_mode=mode, verify_sql=verify)


def test_the_same_query_is_correct():
    outcome = grade(stage('SELECT name FROM t'), 'SELECT name FROM t')
    assert outcome.status == 'correct' and len(outcome.rows) == 4


def test_a_different_query_with_the_same_result_is_correct():
    solution = stage('SELECT name FROM t WHERE n = 10')
    assert grade(solution, 'SELECT name FROM t WHERE n >= 10 AND n <= 10').status == 'correct'


def test_column_names_are_ignored_but_the_number_of_columns_is_not():
    solution = stage('SELECT name FROM t')
    assert grade(solution, 'SELECT name AS who FROM t').status == 'correct'
    assert grade(solution, 'SELECT name, n FROM t').reason == 'columns'


def test_duplicate_rows_are_kept_not_merged():
    outcome = grade(stage('SELECT name FROM t'), 'SELECT DISTINCT name FROM t')
    assert outcome.status == 'wrong' and outcome.reason == 'rows'


def test_order_matters_only_when_the_solution_has_order_by():
    ordered = stage('SELECT id FROM t ORDER BY id')
    assert grade(ordered, 'SELECT id FROM t ORDER BY id DESC').reason == 'values'
    assert grade(ordered, 'SELECT id FROM t ORDER BY id').status == 'correct'
    unordered = stage('SELECT id FROM t')
    assert grade(unordered, 'SELECT id FROM t ORDER BY id DESC').status == 'correct'


def test_numbers_compare_as_numbers_and_text_does_not():
    assert grade(stage('SELECT 3'), 'SELECT 3.0').status == 'correct'
    assert grade(stage('SELECT 3'), "SELECT '3'").status == 'wrong'


def test_null_only_equals_null():
    solution = stage('SELECT id FROM t WHERE n IS NULL')
    assert grade(solution, 'SELECT id FROM t WHERE n IS NULL').status == 'correct'
    assert grade(solution, 'SELECT id FROM t WHERE n = NULL').reason == 'rows'
    assert same_rows([[None]], [[None]], False) and not same_rows([[None]], [[0]], False)


def test_sql_errors_come_back_as_messages():
    solution = stage('SELECT name FROM t')
    assert 'syntax error' in grade(solution, 'SELEC name FROM t').error.lower()
    assert 'no such table' in grade(solution, 'SELECT name FROM nowhere').error.lower()
    assert 'no such column' in grade(solution, 'SELECT missing FROM t').error.lower()


@pytest.mark.parametrize('sql', [
    "ATTACH ':memory:' AS other", 'PRAGMA table_info(t)', "INSERT INTO t VALUES (9, 'z', 1)",
    'DELETE FROM t', 'DROP TABLE t', 'CREATE TABLE x (a)', "SELECT load_extension('nothing')",
])
def test_dangerous_statements_are_refused_in_a_select_stage(sql):
    solution = stage('SELECT name FROM t')
    assert 'not allowed' in grade(solution, sql).error
    assert grade(solution, 'SELECT name FROM t').status == 'correct'      # the table is untouched


def test_only_one_statement_is_allowed():
    outcome = grade(stage('SELECT 1'), 'SELECT 1; SELECT 2')
    assert outcome.status == 'error' and 'one statement' in outcome.error


@pytest.mark.parametrize('value', ['', '   ', None, 5])
def test_empty_or_wrong_input_is_an_error(value):
    assert grade(stage('SELECT 1'), value).status == 'error'


def test_a_very_long_answer_is_refused():
    assert 'too long' in grade(stage('SELECT 1'), 'SELECT ' + '1' * 3000).error


def test_a_query_that_never_ends_is_stopped(monkeypatch):
    monkeypatch.setattr(grader, 'MAX_SECONDS', 0.2)
    forever = 'WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM r) SELECT count(*) FROM r'
    outcome = grade(stage('SELECT 1'), forever)
    assert outcome.status == 'error' and 'too long' in outcome.error


def test_a_huge_result_is_cut_off():
    many = 'WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM r WHERE n < 1500) SELECT n FROM r'
    outcome = grade(stage('SELECT 1'), many)
    assert outcome.truncated and len(outcome.rows) == grader.MAX_ROWS and outcome.status == 'wrong'


def test_a_change_stage_checks_the_table_afterwards():
    change = stage("INSERT INTO t VALUES (5, 'e', 50)", mode='modify', verify='SELECT id, name FROM t ORDER BY id')
    right = grade(change, "INSERT INTO t (id, name, n) VALUES (5, 'e', 50)")
    assert right.status == 'correct' and right.rows[-1] == [5, 'e']          # the player sees the table after the change
    assert grade(change, 'DELETE FROM t WHERE id = 1').status == 'wrong'
    assert grade(change, 'SELECT 1').status == 'wrong'


def test_a_change_stage_still_refuses_dangerous_statements():
    change = stage("INSERT INTO t VALUES (5, 'e', 50)", mode='modify', verify='SELECT count(*) FROM t')
    for sql in ('DROP TABLE t', 'CREATE TABLE x (a)', "ATTACH ':memory:' AS o", 'PRAGMA table_info(t)', 'BEGIN', 'COMMIT'):
        assert 'not allowed' in grade(change, sql).error


def test_describe_schema_lists_tables_and_columns():
    assert describe_schema(SETUP) == [{'name': 't', 'columns': ['id', 'name', 'n']}]