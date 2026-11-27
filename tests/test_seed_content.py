from sqlalchemy import select

from extensions import db
from models import Stage
from services.sql_grader import grade, describe_schema


def playable():
    return [s for s in db.session.scalars(select(Stage).order_by(Stage.level_id, Stage.order_no)) if s.is_playable]


def test_the_first_six_sql_stages_are_playable(app):
    assert [s.order_no for s in playable()] == [1, 2, 3, 4, 5, 6]


def test_every_solution_passes_its_own_check_and_returns_rows(app):
    for item in playable():
        outcome = grade(item, item.solution_sql)
        assert outcome.status == 'correct', item.slug
        assert outcome.rows, item.slug


def test_every_stage_has_the_full_set_of_content(app):
    for item in playable():
        assert 1 <= len(item.dialogue) <= 5, item.slug
        assert len(item.hints) == 3 and all(item.hints), item.slug
        assert item.task and item.success_reply and item.wrong_reply, item.slug
        assert item.tip and len(item.tip) <= 200, item.slug
        assert describe_schema(item.setup_sql), item.slug


def test_the_obvious_wrong_answers_do_not_pass(app):
    by_order = {s.order_no: s for s in playable()}
    assert grade(by_order[1], 'SELECT * FROM people').status == 'wrong'
    assert grade(by_order[3], 'SELECT * FROM payments WHERE coins > 500').status == 'wrong'      # forgot the district
    assert grade(by_order[4], 'SELECT name, age FROM people ORDER BY age LIMIT 3').status == 'wrong'   # youngest, not oldest
    assert grade(by_order[5], 'SELECT COUNT(*) FROM scrolls').status == 'wrong'                   # counted every scroll
    assert grade(by_order[6], 'SELECT guild, COUNT(*) FROM people').status == 'wrong'             # forgot GROUP BY