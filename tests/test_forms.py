from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from game.admin import SessionExportForm


User = get_user_model()
PASSWORD = "Planet-route-797!"


class DjangoFormTests(TestCase):
    def test_login_form_reports_incorrect_credentials(self):
        player = User.objects.create_user(username="tester", password=PASSWORD)
        form = AuthenticationForm(data={"username": player.username, "password": PASSWORD})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.get_user(), player)

        form = AuthenticationForm(data={"username": player.username, "password": "wrong"})
        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors.as_data()["__all__"][0].code, "invalid_login")

    def test_export_form_validates_column_selection(self):
        form = SessionExportForm({"fields": ["user", "score"]})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["fields"], ["user", "score"])

        for fields, code in (([], "required"), (["private_field"], "invalid_choice")):
            with self.subTest(fields=fields):
                form = SessionExportForm({"fields": fields})
                self.assertFalse(form.is_valid())
                self.assertEqual(form.errors.as_data()["fields"][0].code, code)


class ApiFormTests(APITestCase):
    def test_registration_accepts_valid_data_and_rejects_invalid_data(self):
        url = reverse("register")
        weak = self.client.post(url, {"username": "tester", "password": "123"})
        self.assertEqual(weak.status_code, 400)
        self.assertIn("password", weak.data)
        self.assertFalse(User.objects.filter(username="tester").exists())

        valid = self.client.post(url, {"username": "tester", "password": PASSWORD})
        self.assertEqual(valid.status_code, 201)
        self.assertNotIn("password", valid.data)

        duplicate = self.client.post(url, {"username": "tester", "password": PASSWORD})
        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(duplicate.data["username"][0].code, "unique")
        self.assertEqual(User.objects.filter(username="tester").count(), 1)

    def test_jwt_login_rejects_wrong_password_and_missing_fields(self):
        User.objects.create_user(username="tester", password=PASSWORD)
        url = reverse("token_obtain_pair")
        missing = self.client.post(url, {"username": "tester"})
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(missing.data["password"][0].code, "required")

        invalid = self.client.post(url, {"username": "tester", "password": "wrong"})
        self.assertEqual(invalid.status_code, 401)
        self.assertNotIn("access", invalid.data)
