from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APITestCase

from game.models import Achievement, GameSession, Leaderboard


User = get_user_model()
PASSWORD = "Planet-route-797!"


class AccessAndNavigationTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.player = User.objects.create_user(username="tester", password=PASSWORD)
        cls.admin = User.objects.create_superuser(username="admin", password=PASSWORD)

    def test_guest_can_read_public_pages_but_not_private_endpoints(self):
        self.assertRedirects(self.client.get("/"), reverse("leaderboard"))
        for name, args in (
            ("leaderboard", []),
            ("public-profile", [self.player.username]),
            ("rest_framework:login", []),
        ):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200)
        for name in ("register", "token_obtain_pair", "token_refresh"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 405)
        for name in ("my-profile", "latest-save", "achievements", "daily-quest"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 401)
        self.assertEqual(self.client.put(reverse("save-run", args=[uuid4()]), {}).status_code, 401)
        self.assertRedirects(self.client.get(reverse("admin:index")), "/admin/login/?next=/admin/")

    def test_login_redirects_player_to_profile_and_admin_requires_staff(self):
        profile = reverse("my-profile")
        for password in ("wrong", PASSWORD):
            with self.subTest(password_valid=password == PASSWORD):
                login = self.client.post(
                    reverse("rest_framework:login"),
                    {"username": self.player.username, "password": password, "next": profile},
                )
                if password == PASSWORD:
                    self.assertRedirects(login, profile)
                else:
                    self.assertEqual(login.status_code, 200)
                    self.assertEqual(login.context["form"].errors.as_data()["__all__"][0].code, "invalid_login")

        self.assertEqual(self.client.get(profile).data["username"], self.player.username)
        self.assertEqual(self.client.get(reverse("latest-save")).status_code, 404)
        self.assertRedirects(self.client.get(reverse("admin:index")), "/admin/login/?next=/admin/")

    def test_admin_can_open_each_data_section(self):
        self.assertRedirects(self.client.post(reverse("admin:login"), {
            "username": self.admin.username, "password": PASSWORD, "next": reverse("admin:index"),
        }), reverse("admin:index"))
        session = GameSession.objects.create(user=self.player, run_id=uuid4(), score=1200)
        for name in (
            "auth_user", "game_userprofile", "game_gamesession", "game_leaderboard",
            "game_achievement", "game_playerachievement",
        ):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(f"admin:{name}_changelist")).status_code, 200)
        detail = self.client.get(reverse("admin:game_gamesession_change", args=[session.pk]))
        self.assertContains(detail, "1200")

    @override_settings(DEBUG=False)
    def test_unmatched_url_uses_custom_404(self):
        response = self.client.get("/no-such-page/")
        self.assertTemplateUsed(response, "404.html")
        self.assertContains(response, "Страница не найдена", status_code=404)
        self.assertContains(response, f'href="{reverse("leaderboard")}"', status_code=404)
        self.assertEqual(self.client.get(reverse("public-profile", args=["unknown"])).status_code, 404)

    def test_leaderboard_query_count_is_constant(self):
        def add_result():
            session = GameSession.objects.create(user=self.player, run_id=uuid4(), is_completed=True)
            Leaderboard.objects.create(session=session, score=1200, rank=1)

        add_result()
        with CaptureQueriesContext(connection) as one_row:
            response = self.client.get(reverse("leaderboard"))
        self.assertEqual(response.data["count"], 1)

        for _ in range(14):
            add_result()
        with CaptureQueriesContext(connection) as many_rows:
            response = self.client.get(reverse("leaderboard"))
        self.assertEqual(response.data["count"], 15)
        self.assertEqual(len(one_row), 2)
        self.assertEqual(len(many_rows), len(one_row))


class AchievementCrudTests(TestCase):
    def test_admin_create_read_update_delete_and_redirects(self):
        admin = User.objects.create_superuser(username="admin", password=PASSWORD)
        self.client.force_login(admin)
        index = reverse("admin:game_achievement_changelist")
        initial_count = Achievement.objects.count()

        form_data = {"code": "explorer", "name": "Исследователь", "description": "Первая версия"}
        response = self.client.post(reverse("admin:game_achievement_add"), form_data)
        self.assertRedirects(response, index)
        self.assertEqual(Achievement.objects.count(), initial_count + 1)
        achievement = Achievement.objects.get(code="explorer")
        change = reverse("admin:game_achievement_change", args=[achievement.pk])
        self.assertContains(self.client.get(change), "Первая версия")

        self.assertRedirects(self.client.post(change, {**form_data, "description": "Обновлено"}), index)
        achievement.refresh_from_db()
        self.assertEqual(achievement.description, "Обновлено")

        delete = reverse("admin:game_achievement_delete", args=[achievement.pk])
        self.assertEqual(self.client.get(delete).status_code, 200)
        self.assertRedirects(self.client.post(delete, {"post": "yes"}), index)
        self.assertFalse(Achievement.objects.filter(pk=achievement.pk).exists())
        self.assertEqual(Achievement.objects.count(), initial_count)
