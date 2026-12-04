from django.contrib.auth import get_user_model
from django.db import transaction

from .models import FIRST_WIN, Achievement, GameSession, Leaderboard, PlayerAchievement


class CompletedRunError(Exception):
    pass


@transaction.atomic
def save_run(user, run_id, data):
    # Блокируем пользователя, чтобы два запроса не завершили одну игру одновременно.
    get_user_model().objects.select_for_update().get(pk=user.pk)
    session, created = GameSession.objects.get_or_create(user=user, run_id=run_id, defaults=data)
    if not created:
        if all(getattr(session, field) == value for field, value in data.items()):
            return session, False
        if session.is_completed:
            raise CompletedRunError
        for field, value in data.items():
            setattr(session, field, value)
        session.save()

    if session.is_completed:
        post_result(session)
    return session, created


def post_result(session):
    higher_scores = Leaderboard.objects.filter(
        session__difficulty=session.difficulty,
        session__user__is_active=True,
        score__gt=session.score,
    )
    Leaderboard.objects.create(session=session, score=session.score, rank=higher_scores.count() + 1)

    first_win = Achievement.objects.filter(code=FIRST_WIN).first()
    if first_win:
        PlayerAchievement.objects.get_or_create(user=session.user, achievement=first_win)
