from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .models import FIRST_WIN, Achievement, GameSession, Leaderboard, PlayerAchievement
from .quests import daily_quest_for


class CompletedRunError(Exception):
    pass


@transaction.atomic
def save_run(user, run_id, data):
    # Блокируем пользователя, чтобы два запроса не завершили одну игру одновременно.
    get_user_model().objects.select_for_update().get(pk=user.pk)
    session, created = GameSession.objects.get_or_create(user=user, run_id=run_id, defaults=data)
    if not created:
        if all(getattr(session, field) == value for field, value in data.items()):
            return session, False, None
        if session.is_completed:
            raise CompletedRunError
        for field, value in data.items():
            setattr(session, field, value)
        session.save()

    if not session.is_completed:
        return session, created, None

    # Дата результата и квеста совпадают даже у запроса на границе суток.
    finished_at = timezone.now()
    day = timezone.localdate(finished_at)
    before = daily_quest_for(user, day)
    post_result(session, finished_at)
    quest = daily_quest_for(user, day)
    quest["just_completed"] = quest["is_completed"] and not before["is_completed"]
    if quest["just_completed"]:
        quest["message"] = "Отличная работа! Ты выполнил ежедневное задание."
    return session, created, quest


def post_result(session, finished_at):
    higher_scores = Leaderboard.objects.filter(
        session__difficulty=session.difficulty,
        session__user__is_active=True,
        score__gt=session.score,
    )
    Leaderboard.objects.create(
        session=session, score=session.score, rank=higher_scores.count() + 1, date_achieved=finished_at,
    )

    first_win = Achievement.objects.filter(code=FIRST_WIN).first()
    if first_win:
        PlayerAchievement.objects.get_or_create(user=session.user, achievement=first_win)
