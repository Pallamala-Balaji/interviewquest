import json
import re

from sqlalchemy import select

from extensions import db
from models import Level, Stage
from services.progress import complete_stage
from tests.conftest import get_user, sign_up


def stage(order_no):
    level = db.session.scalar(select(Level).where(Level.slug == 'sql'))
    return db.session.scalar(select(Stage).where(Stage.level_id == level.id, Stage.order_no == order_no))


def game_data(html):
    return json.loads(re.search(r"id='gameData'>(.*?)</script>", html, re.S).group(1))


def test_a_stage_with_content_shows_the_game_screen(client):
    sign_up(client)
    html = client.get('/level/sql/stage/1').data.decode()
    assert "id='game'" in html and "id='answer'" in html and "id='console'" in html
    data = game_data(html)
    assert data['guide'] == 'Mira the clerk' and data['hint_count'] == 3
    assert data['dialogue'][0].startswith('Welcome to Ledgerhold')
    assert data['task'] == 'Show everything stored in the scrolls table.'
    assert data['completed'] is False


def test_the_bottom_bar_lists_the_tables_and_columns(client):
    sign_up(client)
    html = client.get('/level/sql/stage/1').data.decode()
    assert 'scrolls</strong> (id, title, author, shelf, damaged)' in html
    assert 'people</strong> (id, name, guild, age, district, last_seen)' in html
    assert 'payments</strong> (id, who, coins, district)' in html


def test_nothing_secret_is_in_any_game_page(client):
    sign_up(client)
    user = get_user()
    for order_no in range(1, 7):
        html = client.get('/level/sql/stage/{}'.format(order_no)).data.decode()
        item = stage(order_no)
        assert item.solution_sql not in html
        assert item.hints[2] not in html            # the last hint nearly gives the answer away
        assert 'solution' not in game_data(html)
        complete_stage(user, item)


def test_a_cleared_stage_is_marked_complete_in_the_page_data(client):
    sign_up(client)
    complete_stage(get_user(), stage(1))
    assert game_data(client.get('/level/sql/stage/1').data.decode())['completed'] is True


def test_a_boss_shows_a_placeholder_not_a_game(client):
    sign_up(client)
    user = get_user()
    for order_no in range(1, 7):
        complete_stage(user, stage(order_no))
    html = client.get('/level/sql/stage/7').data.decode()
    assert "id='game'" not in html and 'boss battle' in html.lower()


def test_a_stage_without_content_says_it_is_being_written(client):
    sign_up(client)
    user = get_user()
    for order_no in range(1, 8):
        complete_stage(user, stage(order_no), score=90 if stage(order_no).kind != 'stage' else None)
    html = client.get('/level/sql/stage/8').data.decode()
    assert "id='game'" not in html and 'still being written' in html


def test_the_game_script_is_loaded_only_on_game_pages(client):
    sign_up(client)
    assert 'js/game.js' in client.get('/level/sql/stage/1').data.decode()
    assert 'js/game.js' not in client.get('/map').data.decode()