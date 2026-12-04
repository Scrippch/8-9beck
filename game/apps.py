from django.apps import AppConfig


class GameConfig(AppConfig):
    name = "game"
    verbose_name = "Игра"

    def ready(self):
        from . import signals  # noqa: F401
