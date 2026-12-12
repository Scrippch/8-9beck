from datetime import UTC, datetime, timedelta
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APITestCase

from game.models import Achievement, GameSession, Leaderboard, PlayerAchievement


User = get_user_model()
PASSWORD = "Planet-route-797!"


class GameApiTests(APITestCase):
    def test_registration_login_refresh_and_profile_privacy(self):
        registration = {"username": "pilot", "password": PASSWORD, "is_superuser": True}
        self.assertEqual(self.client.post(reverse("register"), registration).status_code, 201)
        player = User.objects.get(username="pilot")
        self.assertFalse(player.is_superuser)
        self.assertNotEqual(player.password, PASSWORD)
        self.assertTrue(player.check_password(PASSWORD))
        self.assertEqual(self.client.get(reverse("my-profile")).status_code, 401)
        self.assertEqual(self.client.get(reverse("latest-save")).status_code, 401)
        self.assertEqual(self.client.get(reverse("achievements")).status_code, 401)
        self.assertEqual(self.client.get(reverse("daily-quest")).status_code, 401)

        tokens = self.client.post(reverse("token_obtain_pair"), registration)
        self.assertEqual(tokens.status_code, 200)
        self.assertIn("Задание на сегодня", tokens.data["daily_quest"]["message"])
        refresh = self.client.post(reverse("token_refresh"), {"refresh": tokens.data["refresh"]})
        self.assertEqual(refresh.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.data['access']}")
        self.assertEqual(tokens.data["daily_quest"], self.client.get(reverse("daily-quest")).data)
        profile = self.client.patch(reverse("my-profile"), {"date_of_birth": "2000-01-03", "bio": "Привет"})
        self.assertEqual(profile.status_code, 200)

        self.client.credentials()
        public = self.client.get(reverse("public-profile", args=["pilot"]))
        self.assertEqual(public.status_code, 200)
        self.assertEqual(public.data, {"username": "pilot", "bio": "Привет", "avatar": ""})

    def test_completion_and_retry_keep_one_result(self):
        self.enterContext(patch("django.utils.timezone.now", return_value=datetime(2026, 12, 12, 8, tzinfo=UTC)))
        player = User.objects.create_user(username="pilot")
        other = User.objects.create_user(username="other-pilot")
        self.client.force_authenticate(player)
        save_url = reverse("save-run", args=[uuid4()])
        data = {
            "difficulty": "normal", "game_state": {"coins": 4}, "score": 2000,
            "level": 2, "time_played": 35, "is_completed": False,
        }
        saved = self.client.put(save_url, data, format="json")
        self.assertEqual(saved.status_code, 201)
        self.assertNotIn("daily_quest", saved.data)
        session = GameSession.objects.get(user=player)
        self.assertEqual(session.game_state, {"coins": 4})
        self.assertFalse(session.is_completed)
        self.assertEqual(self.client.get(reverse("latest-save")).data["game_state"], {"coins": 4})
        self.assertEqual(self.client.get(reverse("daily-quest")).data["progress"], 0)
        self.assertEqual(self.client.get(reverse("leaderboard")).data["count"], 0)

        data["is_completed"] = True
        finished = self.client.put(save_url, data, format="json")
        self.assertEqual(finished.status_code, 200)
        self.assertTrue(finished.data["daily_quest"]["just_completed"])
        self.assertIn("Отличная работа!", finished.data["daily_quest"]["message"])
        retry = self.client.put(save_url, data, format="json")
        self.assertEqual(retry.status_code, 200)
        self.assertNotIn("daily_quest", retry.data)
        self.assertEqual(self.client.put(save_url, {**data, "score": 3000}, format="json").status_code, 409)
        self.assertEqual(Leaderboard.objects.count(), 1)
        session.refresh_from_db()
        self.assertTrue(session.is_completed)
        self.assertEqual(session.result.score, 2000)
        self.assertEqual(GameSession.objects.count(), 1)
        self.assertEqual(PlayerAchievement.objects.filter(user=player).count(), 1)
        self.assertEqual(self.client.get(reverse("achievements")).data["count"], 1)
        quest = self.client.get(reverse("daily-quest")).data
        self.assertEqual(quest["progress"], 2000)
        self.assertTrue(quest["is_completed"])

        self.client.force_authenticate(other)
        for endpoint in ("latest-save", "achievements", "daily-quest"):
            response = self.client.get(reverse(endpoint))
            if endpoint == "latest-save":
                self.assertEqual(response.status_code, 404)
            else:
                field = "count" if endpoint == "achievements" else "progress"
                self.assertEqual(response.data[field], 0)

    def test_daily_quest_rotates_and_counts_only_matching_runs_today(self):
        player = User.objects.create_user(username="pilot")
        self.client.force_authenticate(player)
        today = datetime(2026, 12, 12, 8, tzinfo=UTC)
        data = {
            "difficulty": "normal", "game_state": {}, "score": 2000,
            "level": 1, "time_played": 35, "is_completed": True,
        }

        with patch("django.utils.timezone.now", return_value=today):
            self.assertEqual(self.client.get(reverse("daily-quest")).data["kind"], "score")
            self.client.put(reverse("save-run", args=[uuid4()]), data, format="json")

        with patch("django.utils.timezone.now", return_value=today + timedelta(days=1)):
            quest = self.client.get(reverse("daily-quest")).data
            self.assertEqual((quest["kind"], quest["progress"]), ("games", 0))
            for progress in (1, 2, 3):
                result = self.client.put(reverse("save-run", args=[uuid4()]), data, format="json")
                quest = result.data["daily_quest"]
                self.assertEqual(quest["progress"], progress)
                self.assertEqual(quest["just_completed"], progress == 2)

        with patch("django.utils.timezone.now", return_value=today + timedelta(days=2)):
            result = self.client.put(reverse("save-run", args=[uuid4()]), data, format="json")
            self.assertEqual(result.data["daily_quest"]["kind"], "hard_game")
            self.assertEqual(result.data["daily_quest"]["progress"], 0)
            self.assertFalse(result.data["daily_quest"]["just_completed"])
            data["difficulty"] = "hard"
            result = self.client.put(reverse("save-run", args=[uuid4()]), data, format="json")
            self.assertEqual(result.data["daily_quest"]["progress"], 1)
            self.assertTrue(result.data["daily_quest"]["just_completed"])

    def test_public_leaderboard_ranks_filtered_results_and_ties(self):
        user = User.objects.create_user(username="pilot")
        today = timezone.localdate()
        yesterday = timezone.now() - timedelta(days=1)
        for difficulty, score, achieved in [
            ("hard", 3500, timezone.now()),
            ("normal", 2500, yesterday),
            ("normal", 2000, timezone.now()),
            ("normal", 2000, timezone.now()),
            ("normal", 1000, timezone.now()),
        ]:
            session = GameSession.objects.create(
                user=user, run_id=uuid4(), difficulty=difficulty, score=score, is_completed=True,
            )
            Leaderboard.objects.create(session=session, score=score, rank=1, date_achieved=achieved)
        response = self.client.get(reverse("leaderboard"), {
            "difficulty": "normal", "date_from": today.isoformat(), "date_to": today.isoformat(),
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual([(row["rank"], row["score"]) for row in response.data["results"]],
                         [(1, 2000), (1, 2000), (3, 1000)])
        self.assertEqual(self.client.get(reverse("leaderboard"), {"difficulty": "extreme"}).status_code, 400)


class GameAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username="admin", password=PASSWORD)
        self.player = User.objects.create_user(username="=1+1")
        self.client.force_login(self.admin)

    def test_xlsx_exports_only_selected_rows_and_columns(self):
        session = GameSession.objects.create(user=self.player, run_id=uuid4(), score=1200)
        GameSession.objects.create(user=self.player, run_id=uuid4(), score=900)
        url = reverse("admin:game_gamesession_changelist")
        selection = {"action": "export_xlsx", "_selected_action": [session.pk], "select_across": "0"}
        choose_fields = self.client.post(url, {**selection, "index": "0"})
        self.assertTemplateUsed(choose_fields, "admin/game/session_export.html")
        invalid = self.client.post(url, {**selection, "export_confirm": "1", "fields": ["game_state"]})
        self.assertTemplateUsed(invalid, "admin/game/session_export.html")
        self.assertEqual(invalid.context["form"].errors.as_data()["fields"][0].code, "invalid_choice")
        download = self.client.post(url, {**selection, "export_confirm": "1", "fields": ["user", "score"]})
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download["Content-Disposition"], 'attachment; filename="game-sessions.xlsx"')
        workbook = load_workbook(BytesIO(download.content), read_only=True)
        try:
            self.assertEqual(workbook.sheetnames, ["Игровые сессии"])
            rows = list(workbook.active.rows)
            self.assertEqual([[cell.value for cell in row] for row in rows], [["Игрок", "Очки"], ["=1+1", 1200]])
            self.assertEqual(rows[1][0].data_type, "s")
        finally:
            workbook.close()

    def test_admin_can_award_achievement_and_reset_password(self):
        achievement = Achievement.objects.create(code="demo", name="Награда преподавателя")
        response = self.client.post(reverse("admin:game_playerachievement_add"),
                                    {"user": self.player.pk, "achievement": achievement.pk})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(PlayerAchievement.objects.filter(user=self.player, achievement=achievement).exists())
        response = self.client.post(reverse("admin:auth_user_password_change", args=[self.player.pk]), {
            "usable_password": "true", "password1": PASSWORD, "password2": PASSWORD,
        })
        self.assertEqual(response.status_code, 302)
        self.player.refresh_from_db()
        self.assertTrue(self.player.check_password(PASSWORD))

    def test_admin_escapes_player_bio(self):
        self.player.profile.bio = "<script>alert(1)</script>"
        self.player.profile.save()
        response = self.client.get(reverse("admin:game_userprofile_changelist"))
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertNotContains(response, self.player.profile.bio)
