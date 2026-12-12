from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from game.models import Achievement, GameSession, Leaderboard, PlayerAchievement, TimeStampedModel, UserProfile


User = get_user_model()


class GameModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="tester")
        self.session = GameSession.objects.create(
            user=self.user, run_id=uuid4(), game_state={"coins": 4}, score=1200, is_completed=True,
        )
        self.result = Leaderboard.objects.create(session=self.session, score=1200, rank=1)
        self.achievement = Achievement.objects.create(code="explorer", name="Исследователь")
        self.award = PlayerAchievement.objects.create(user=self.user, achievement=self.achievement)

    def test_records_and_relationships(self):
        profile = UserProfile.objects.get(user=self.user)
        profile.bio = "Люблю игры"
        profile.save()
        self.user.refresh_from_db()
        self.result.refresh_from_db()
        self.achievement.refresh_from_db()
        self.award.refresh_from_db()
        self.assertEqual(self.user.profile.bio, "Люблю игры")
        self.assertEqual(self.user.game_sessions.get().game_state, {"coins": 4})
        self.assertEqual(self.result.session.result, self.result)
        self.assertEqual(self.result.session.user, self.user)
        self.assertEqual(self.result.score, 1200)
        self.assertEqual(self.achievement.name, "Исследователь")
        self.assertEqual(self.achievement.players.get(), self.user)
        self.assertEqual(self.user.earned_achievements.get(), self.award)

    def test_timestamps_are_inherited_and_only_updated_at_changes(self):
        self.assertTrue(TimeStampedModel._meta.abstract)
        for obj in (self.user.profile, self.session, self.result, self.achievement, self.award):
            with self.subTest(model=type(obj).__name__):
                obj.refresh_from_db()
                self.assertIsNotNone(obj.created_at)
                self.assertGreaterEqual(obj.updated_at, obj.created_at)

        created_at = datetime(2026, 12, 12, 8, tzinfo=UTC)
        updated_at = created_at + timedelta(minutes=5)
        with patch("django.utils.timezone.now", return_value=created_at):
            achievement = Achievement.objects.create(code="timed", name="Тест времени")
        with patch("django.utils.timezone.now", return_value=updated_at):
            achievement.name = "Обновлённое название"
            achievement.save()

        achievement.refresh_from_db()
        self.assertEqual(achievement.created_at, created_at)
        self.assertEqual(achievement.updated_at, updated_at)

    def test_model_validation_reports_fields_and_duplicate_code(self):
        self.capture_validation(
            GameSession(user=self.user, run_id=uuid4(), score=-1, difficulty="unknown"),
            {"score", "difficulty"},
        )
        self.capture_validation(UserProfile(user=self.user, avatar="wrong-url"), {"avatar", "user"})
        self.capture_validation(Achievement(code=self.achievement.code, name="Дубликат"), {"code"})

    def capture_validation(self, obj, fields):
        with self.assertRaises(ValidationError) as error:
            obj.full_clean()
        self.assertEqual(set(error.exception.message_dict), fields)

    def test_database_rejects_duplicate_relationships(self):
        duplicates = (
            UserProfile(user=self.user),
            GameSession(user=self.user, run_id=self.session.run_id),
            Leaderboard(session=self.session, score=1200, rank=1),
            PlayerAchievement(user=self.user, achievement=self.achievement),
        )
        for obj in duplicates:
            with self.subTest(model=type(obj).__name__):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    obj.save()
