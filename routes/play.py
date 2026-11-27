from flask import Blueprint, jsonify, request, url_for
from flask_login import current_user
from sqlalchemy import select

from extensions import db
from models import Level, LevelProgress, Stage, StageAttempt, StageProgress
from services.progress import complete_stage, ensure_progress, ensure_stage_progress
from services.sql_grader import MAX_LENGTH, grade

play_bp = Blueprint('play', __name__)

REASONS = {
    'columns': 'Your result has a different number of columns than the task asks for.',
    'rows': 'Your result has a different number of rows than the task asks for.',
    'values': 'The rows you got are not the rows the task asks for.',
}


def refuse(message, status):
    return jsonify(error=message), status


def load_stage(stage_id):
    """Find a stage this player may play. Returns (stage, level, None), or (None, None, response) to refuse."""
    if not current_user.is_authenticated:
        return None, None, refuse('Log in to play.', 401)
    stage = db.session.get(Stage, stage_id)
    level = db.session.get(Level, stage.level_id) if stage else None
    if stage is None or not stage.is_active or not level.is_active or not stage.is_playable:
        return None, None, refuse('There is no game for that stage.', 404)

    ensure_progress(current_user)
    world = db.session.get(LevelProgress, (current_user.id, level.id))
    if world is None or world.status == 'locked':
        return None, None, refuse('That world is still locked.', 403)
    ensure_stage_progress(current_user, level)
    progress = db.session.get(StageProgress, (current_user.id, stage.id))
    if progress is None or progress.status == 'locked':
        return None, None, refuse('That stage is still locked.', 403)
    return stage, level, None


def next_url(level, stage):
    following = db.session.scalar(
        select(Stage)
        .where(Stage.level_id == stage.level_id, Stage.is_active.is_(True), Stage.order_no > stage.order_no)
        .order_by(Stage.order_no)
        .limit(1)
    )
    if following is None:
        return url_for('levels.level_hub', slug=level.slug)
    return url_for('levels.stage_page', slug=level.slug, order_no=following.order_no)


@play_bp.route('/api/stage/<int:stage_id>/submit', methods=['POST'])
def submit(stage_id):
    stage, level, refused = load_stage(stage_id)
    if refused:
        return refused

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('sql'), str):
        return refuse('Send your answer as JSON, like {"sql": "SELECT ..."}.', 400)
    sql = data['sql']

    outcome = grade(stage, sql)
    db.session.add(StageAttempt(
        user_id=current_user.id, stage_id=stage.id, submitted_text=sql[:MAX_LENGTH], status=outcome.status))
    db.session.commit()

    result = {'status': outcome.status}
    if outcome.status == 'error':
        result['error'] = outcome.error
        return jsonify(result)

    result.update(columns=outcome.columns, rows=outcome.rows, truncated=outcome.truncated)
    if outcome.status == 'wrong':
        result['message'] = REASONS[outcome.reason]
        result['reply'] = stage.wrong_reply
    else:
        complete_stage(current_user, stage)       # opens the next stage; Phase 5 adds stars and XP
        result['reply'] = stage.success_reply
        result['next_url'] = next_url(level, stage)
    return jsonify(result)


@play_bp.route('/api/stage/<int:stage_id>/hint', methods=['POST'])
def hint(stage_id):
    stage, level, refused = load_stage(stage_id)
    if refused:
        return refused
    data = request.get_json(silent=True)
    number = data.get('n') if isinstance(data, dict) else None
    hints = stage.hints or []
    if isinstance(number, bool) or not isinstance(number, int) or not 1 <= number <= len(hints):
        return refuse('Ask for hint 1, 2, or 3.', 400)
    return jsonify(n=number, hint=hints[number - 1], total=len(hints))