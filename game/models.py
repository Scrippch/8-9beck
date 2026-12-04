from django.conf import settings
from django.core.validators import URLValidator
from django.db import models
from django.utils import timezone


FIRST_WIN = "first-win"


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Создано", auto_now_add=True)
    updated_at = models.DateTimeField("Обновлено", auto_now=True)

    class Meta:
        abstract = True


class UserProfile(TimeStampedModel):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    avatar = models.URLField("Аватар (URL)", max_length=500, blank=True,
                             validators=[URLValidator(schemes=["http", "https"])])
    bio = models.CharField("О себе", max_length=500, blank=True)
    date_of_birth = models.DateField("Дата рождения", blank=True, null=True)

    class Meta:
        verbose_name = "Профиль"
        verbose_name_plural = "Профили"

    def __str__(self):
        return self.user.get_username()


class GameSession(TimeStampedModel):
    class Difficulty(models.TextChoices):
        EASY = "easy", "Лёгкая"
        NORMAL = "normal", "Средняя"
        HARD = "hard", "Сложная"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="game_sessions")
    run_id = models.UUIDField("Идентификатор игры")
    difficulty = models.CharField("Сложность", max_length=10, choices=Difficulty.choices, default=Difficulty.NORMAL)
    game_state = models.JSONField("Состояние", default=dict, blank=True)
    score = models.PositiveIntegerField("Очки", default=0)
    level = models.PositiveIntegerField("Уровень", default=1)
    time_played = models.PositiveIntegerField("Время игры (с)", default=0)
    is_completed = models.BooleanField("Завершена", default=False)

    class Meta:
        verbose_name = "Игровая сессия"
        verbose_name_plural = "Игровые сессии"
        ordering = ["-updated_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["user", "run_id"], name="unique_user_run"),
        ]

    def __str__(self):
        return f"{self.user.get_username()} · {self.run_id}"


class Leaderboard(TimeStampedModel):
    session = models.OneToOneField(GameSession, on_delete=models.CASCADE, related_name="result")
    score = models.PositiveIntegerField("Очки")
    rank = models.PositiveIntegerField("Место при добавлении результата")
    date_achieved = models.DateTimeField("Дата результата", default=timezone.now)

    class Meta:
        verbose_name = "Результат"
        verbose_name_plural = "Таблица лидеров"

    def __str__(self):
        return f"{self.session.user.get_username()} · {self.score}"


class Achievement(TimeStampedModel):
    code = models.SlugField("Код", unique=True)
    name = models.CharField("Название", max_length=100)
    description = models.TextField("Описание", blank=True)
    players = models.ManyToManyField(settings.AUTH_USER_MODEL, through="PlayerAchievement")

    class Meta:
        verbose_name = "Достижение"
        verbose_name_plural = "Достижения"

    def __str__(self):
        return self.name


class PlayerAchievement(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="earned_achievements")
    achievement = models.ForeignKey(Achievement, on_delete=models.CASCADE)

    class Meta:
        verbose_name = "Назначенное достижение"
        verbose_name_plural = "Назначенные достижения"
        constraints = [
            models.UniqueConstraint(fields=["user", "achievement"], name="unique_user_achievement"),
        ]

    def __str__(self):
        return f"{self.user.get_username()} · {self.achievement.name}"
