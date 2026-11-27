import re

import pytest
from sqlalchemy import select

from app import create_app
from config import TestConfig
from extensions import db
from models import Level, Stage, StageAttempt, StageProgress
from tests.conftest import get_user, sign_up


def stage(order_no):
    level = db.session.scalar(select(Level).where(Level.slug == 'sql'))
    return db.session.scalar(select(Stage).where(Stage.level_id == level.id, Stage.order_no == order_no))


def answer(client, order_no, sql):
    return client.post('/api/stage/{}/submit'.format(stage(order_no).id), json={'sql': sql})


def status_of(user, order_no):
    return db.session.get(StageProgress, (user.id, stage(order_no).id)).status


def test_submitting_needs_login(client):
    assert answer(client, 1, 'SELECT 1').status_code == 401


def test_a_locked_stage_is_refused(client):
    sign_up(client)
    assert answer(client, 2, 'SELECT 1').status_code == 403


def test_a_boss_or_unknown_stage_has_no_game(client):
    sign_up(client)
    assert client.post('/api/stage/{}/submit'.format(stage(7).id), json={'sql': 'SELECT 1'}).status_code == 404
    assert client.post('/api/stage/99999/submit', json={'sql': 'SELECT 1'}).status_code == 404


@pytest.mark.parametrize('body', [None, {}, {'sql': 5}, {'sql': None}, [], 'SELECT 1'])
def test_a_bad_request_body_is_refused(client, body):
    sign_up(client)
    response = client.post('/api/stage/{}/submit'.format(stage(1).id), json=body)
    assert response.status_code == 400


def test_a_right_answer_clears_the_stage_and_opens_the_next(client):
    sign_up(client)
    user = get_user()
    response = answer(client, 1, 'SELECT * FROM scrolls;')
    body = response.get_json()
    assert body['status'] == 'correct' and len(body['rows']) == 10
    assert body['reply'] and body['next_url'].endswith('/level/sql/stage/2')
    assert status_of(user, 1) == 'completed' and status_of(user, 2) == 'unlocked'
    assert db.session.query(StageAttempt).filter_by(user_id=user.id, status='correct').count() == 1


def test_a_wrong_answer_shows_the_table_and_a_message_but_does_not_clear_the_stage(client):
    sign_up(client)
    user = get_user()
    body = answer(client, 1, 'SELECT title FROM scrolls').get_json()
    assert body['status'] == 'wrong' and body['columns'] == ['title']
    assert 'columns' in body['message'] and body['reply']
    assert status_of(user, 1) == 'unlocked' and status_of(user, 2) == 'locked'


def test_an_sql_error_comes_back_as_a_message(client):
    sign_up(client)
    body = answer(client, 1, 'SELEC * FROM scrolls').get_json()
    assert body['status'] == 'error' and 'syntax error' in body['error'].lower()
    assert db.session.query(StageAttempt).filter_by(status='error').count() == 1


def test_a_dangerous_statement_is_refused_and_nothing_changes(client):
    sign_up(client)
    body = answer(client, 1, 'DROP TABLE scrolls').get_json()
    assert body['status'] == 'error' and 'not allowed' in body['error']
    assert answer(client, 1, 'SELECT * FROM scrolls').get_json()['status'] == 'correct'


def test_the_solution_is_never_sent_to_the_browser(client):
    sign_up(client)
    solution = stage(3).solution_sql
    for body in (answer(client, 1, 'SELECT 1'), answer(client, 1, 'SELEC')):
        assert solution not in body.get_data(as_text=True)


def test_replaying_a_cleared_stage_is_fine(client):
    sign_up(client)
    user = get_user()
    answer(client, 1, 'SELECT * FROM scrolls')
    assert answer(client, 1, 'SELECT * FROM scrolls').get_json()['status'] == 'correct'
    assert status_of(user, 1) == 'completed' and status_of(user, 2) == 'unlocked'
    assert db.session.query(StageAttempt).filter_by(user_id=user.id).count() == 2


def test_the_first_six_stages_can_be_played_in_order(client):
    sign_up(client)
    user = get_user()
    for order_no in range(1, 7):
        body = answer(client, order_no, stage(order_no).solution_sql).get_json()
        assert body['status'] == 'correct', order_no
    assert body['next_url'].endswith('/level/sql/stage/7')
    assert status_of(user, 7) == 'unlocked'


def test_hints_come_one_at_a_time(client):
    sign_up(client)
    url = '/api/stage/{}/hint'.format(stage(1).id)
    for n in (1, 2, 3):
        body = client.post(url, json={'n': n}).get_json()
        assert body['n'] == n and body['hint'] and body['total'] == 3
    for bad in (0, 4, '1', True, None):
        assert client.post(url, json={'n': bad}).status_code == 400
    assert client.post(url, data='n=1').status_code == 400


def test_hints_follow_the_same_rules_as_answers(client):
    assert client.post('/api/stage/{}/hint'.format(stage(1).id), json={'n': 1}).status_code == 401
    sign_up(client)
    assert client.post('/api/stage/{}/hint'.format(stage(2).id), json={'n': 1}).status_code == 403


class CsrfConfig(TestConfig):
    WTF_CSRF_ENABLED = True


def test_answers_require_the_csrf_token():
    from seed.loader import seed_all
    app = create_app(CsrfConfig)
    with app.app_context():
        db.create_all()
        seed_all()
        client = app.test_client()
        token = re.search(r"name='csrf-token' content='([^']+)'", client.get('/signup').data.decode()).group(1)
        client.post('/signup', data={'name': 'Ada L', 'email': 'ada@example.com', 'password': 'password123',
                                     'confirm': 'password123', 'csrf_token': token})
        page = client.get('/level/sql/stage/1').data.decode()
        token = re.search(r"name='csrf-token' content='([^']+)'", page).group(1)
        url = '/api/stage/{}/submit'.format(stage(1).id)
        assert client.post(url, json={'sql': 'SELECT 1'}).status_code == 400
        assert client.post(url, json={'sql': 'SELECT 1'}, headers={'X-CSRFToken': token}).status_code == 200
        db.session.remove()
        db.drop_all()