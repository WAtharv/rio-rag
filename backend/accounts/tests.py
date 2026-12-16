"""Automated tests for user registration, login, logout, and route protection."""
from django.contrib.auth import get_user_model
from django.test import Client, TestCase

User = get_user_model()


class AuthenticationTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_unauthenticated_pages_redirect_and_apis_return_401(self):
        dash_resp = self.client.get("/")
        self.assertEqual(dash_resp.status_code, 302)
        self.assertIn("/accounts/login/", dash_resp["Location"])

        chat_resp = self.client.get("/chat/")
        self.assertEqual(chat_resp.status_code, 302)
        self.assertIn("/accounts/login/", chat_resp["Location"])

        for url, method in (
            ("/api/documents/", "get"),
            ("/api/documents/upload/", "post"),
            ("/api/chat/sessions/", "get"),
            ("/api/chat/ask/", "post"),
            ("/api/chat/reset/", "post"),
        ):
            resp = getattr(self.client, method)(url)
            self.assertEqual(resp.status_code, 401, f"Expected 401 for {url}")

    def test_register_login_and_logout_flow(self):
        reg_resp = self.client.post(
            "/accounts/register/",
            {
                "username": "alice",
                "email": "alice@example.com",
                "password1": "Str0ngPass!2026",
                "password2": "Str0ngPass!2026",
            },
        )
        self.assertEqual(reg_resp.status_code, 302)
        self.assertEqual(reg_resp["Location"], "/")
        self.assertTrue(User.objects.filter(username="alice").exists())

        dash_resp = self.client.get("/")
        self.assertEqual(dash_resp.status_code, 200)
        self.assertIn("alice", dash_resp.content.decode("utf-8"))

        logout_resp = self.client.post("/accounts/logout/")
        self.assertEqual(logout_resp.status_code, 302)
        self.assertEqual(logout_resp["Location"], "/accounts/login/")

        after_logout = self.client.get("/")
        self.assertEqual(after_logout.status_code, 302)

        login_resp = self.client.post(
            "/accounts/login/",
            {"username": "alice", "password": "Str0ngPass!2026"},
        )
        self.assertEqual(login_resp.status_code, 302)
        self.assertEqual(self.client.get("/").status_code, 200)
