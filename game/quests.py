from django.db.models import Sum
from django.utils import timezone

from .models import GameSession, Leaderboard


DAILY_QUESTS = (
    ("score", 1500, "Набери 1500 очков в завершённых играх."),
    ("games", 2, "Заверши две игры на любой сложности."),
    ("hard_game", 1, "Заверши одну игру на сложном уровне."),
)


def daily_quest_for(user, day=None):
    day = day if day is not None else timezone.localdate()
    kind, target, description = DAILY_QUESTS[day.toordinal() % len(DAILY_QUESTS)]
    results = Leaderboard.objects.filter(session__user=user, date_achieved__date=day)
    if kind == "score":
        progress = results.aggregate(points=Sum("score", default=0))["points"]
    else:
        if kind == "hard_game":
            results = results.filter(session__difficulty=GameSession.Difficulty.HARD)
        progress = results.count()

    is_completed = progress >= target
    message = "Ежедневное задание уже выполнено." if is_completed else f"Задание на сегодня: {description}"
    return {
        "date": day.isoformat(),
        "kind": kind,
        "description": description,
        "target": target,
        "progress": progress,
        "is_completed": is_completed,
        "message": message,
    }
