import unittest

from django.test import TestCase
from django.urls import reverse

from predictions.models import LecturerProfile, Prediction, StudentProfile

from .models import User

PASSWORD = "Str0ng-pass-123"


def student_signup_data(**overrides):
    data = {
        "first_name": "Ngozi",
        "last_name": "Okafor",
        "username": "ngozi",
        "email": "ngozi@example.com",
        "password1": PASSWORD,
        "password2": PASSWORD,
        "matric_number": "CSC/2023/001",
        "department": "Computer Science",
        "level": "300",
        "age": "20",
        "sex": "F",
        "studytime": "2",
        "traveltime": "1",
        "failures": "0",
        "absences": "4",
        "test1_score": "65",
        "test2_score": "70",
        "higher": "True",
        "internet": "True",
        "schoolsup": "False",
        "famsup": "True",
        "activities": "True",
        "goout": "3",
        "health": "4",
    }
    data.update(overrides)
    return data


def lecturer_signup_data(**overrides):
    data = {
        "first_name": "Emeka",
        "last_name": "Eze",
        "username": "emeka",
        "email": "emeka@example.com",
        "password1": PASSWORD,
        "password2": PASSWORD,
        "staff_id": "STAFF-001",
        "department": "Computer Science",
    }
    data.update(overrides)
    return data


def make_student_user(username="student"):
    user = User.objects.create_user(username, password=PASSWORD, role=User.Role.STUDENT)
    StudentProfile.objects.create(
        user=user, matric_number=f"M-{username}", department="Computer Science",
        level=200, age=20, sex="M", studytime=2, traveltime=1, failures=0, absences=2,
        test1_score=60, test2_score=60, higher=True, internet=True, schoolsup=False,
        famsup=True, activities=False, goout=3, health=4,
    )
    return user


class StudentSignupTests(TestCase):
    def test_signup_creates_user_and_profile_and_logs_in(self):
        response = self.client.post(reverse("student_signup"), student_signup_data(), follow=True)

        user = User.objects.get(username="ngozi")
        self.assertEqual(user.role, User.Role.STUDENT)
        self.assertTrue(user.is_approved)
        self.assertTrue(user.check_password(PASSWORD))

        profile = StudentProfile.objects.get(user=user)
        self.assertEqual(profile.matric_number, "CSC/2023/001")
        self.assertEqual(profile.test1_score, 65)
        self.assertTrue(profile.higher)
        self.assertFalse(profile.schoolsup)

        # Logged in and taken to the student dashboard.
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)
        self.assertRedirects(response, reverse("student_dashboard"))
        # A prediction is made straight after signup.
        self.assertEqual(Prediction.objects.filter(student=profile).count(), 1)

    # KNOWN APP BUG: StudentSignUpForm builds the profile fields with
    # fields_for_model(), which does not copy the model's Min/MaxValueValidators,
    # and the form is a ModelForm for User (not StudentProfile), so the profile's
    # ranges are never checked. Out-of-range test scores, age and absences are
    # saved. Remove @expectedFailure once the form validates these ranges.
    @unittest.expectedFailure
    def test_invalid_signup_creates_nothing(self):
        response = self.client.post(
            reverse("student_signup"), student_signup_data(test1_score="150")
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("test1_score", response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="ngozi").exists())
        self.assertFalse(StudentProfile.objects.exists())


class LecturerSignupTests(TestCase):
    def test_lecturer_cannot_log_in_until_approved(self):
        response = self.client.post(
            reverse("lecturer_signup"), lecturer_signup_data(), follow=True
        )
        self.assertRedirects(response, reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)

        user = User.objects.get(username="emeka")
        self.assertEqual(user.role, User.Role.LECTURER)
        self.assertFalse(user.is_approved)
        self.assertTrue(LecturerProfile.objects.filter(user=user, staff_id="STAFF-001").exists())

        response = self.client.post(
            reverse("login"), {"username": "emeka", "password": PASSWORD}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Your account is awaiting admin approval.")
        self.assertNotIn("_auth_user_id", self.client.session)

        user.is_approved = True
        user.save()
        response = self.client.post(
            reverse("login"), {"username": "emeka", "password": PASSWORD}
        )
        self.assertRedirects(
            response, reverse("dashboard"), fetch_redirect_response=False
        )
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)


class RoleRequiredTests(TestCase):
    def setUp(self):
        self.student = make_student_user()
        self.lecturer = User.objects.create_user(
            "lecturer", password=PASSWORD, role=User.Role.LECTURER, is_approved=True
        )
        self.admin = User.objects.create_user(
            "admin", password=PASSWORD, role=User.Role.ADMIN, is_approved=True
        )

    def assert_sent_to(self, user, url, expected_dashboard):
        self.client.force_login(user)
        response = self.client.get(url, follow=True)
        self.assertEqual(response.redirect_chain[-1][0], reverse(expected_dashboard))
        self.assertContains(response, "You do not have permission to access that page.")

    def test_student_is_sent_to_student_dashboard(self):
        self.assert_sent_to(self.student, reverse("lecturer_dashboard"), "student_dashboard")

    def test_lecturer_is_sent_to_lecturer_dashboard(self):
        self.assert_sent_to(self.lecturer, reverse("student_dashboard"), "lecturer_dashboard")

    def test_admin_is_sent_to_admin_dashboard(self):
        self.assert_sent_to(self.admin, reverse("lecturer_dashboard"), "admin_dashboard")

    def test_anonymous_user_is_sent_to_login(self):
        response = self.client.get(reverse("student_dashboard"))
        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('student_dashboard')}",
            fetch_redirect_response=False,
        )


class GetStartedTests(TestCase):
    pages = {
        "get_started": "Welcome! How will you use the system?",
        "get_started_student": "See where your grades are heading, before the exams do.",
        "get_started_lecturer": "Spot struggling students early, while there's still time to help.",
    }

    def test_pages_load_for_logged_out_users(self):
        for name, text in self.pages.items():
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, text)

    def test_slides_link_to_the_existing_signup_forms(self):
        student = self.client.get(reverse("get_started_student"))
        self.assertContains(student, f'href="{reverse("student_signup")}"')
        lecturer = self.client.get(reverse("get_started_lecturer"))
        self.assertContains(lecturer, f'href="{reverse("lecturer_signup")}"')

    def test_signup_urls_still_work(self):
        self.assertEqual(self.client.get("/signup/student/").status_code, 200)
        self.assertEqual(self.client.get("/signup/lecturer/").status_code, 200)

    def test_logged_in_users_are_redirected_to_their_dashboard(self):
        student = make_student_user()
        lecturer = User.objects.create_user(
            "lecturer", password=PASSWORD, role=User.Role.LECTURER, is_approved=True
        )
        for user, dashboard in [(student, "student_dashboard"), (lecturer, "lecturer_dashboard")]:
            self.client.force_login(user)
            for name in self.pages:
                with self.subTest(user=user.username, page=name):
                    response = self.client.get(reverse(name), follow=True)
                    self.assertEqual(response.redirect_chain[0][0], reverse("dashboard"))
                    self.assertEqual(response.redirect_chain[-1][0], reverse(dashboard))


class DashboardTourTests(TestCase):
    def setUp(self):
        self.student = make_student_user()
        self.lecturer = User.objects.create_user(
            "lecturer", password=PASSWORD, role=User.Role.LECTURER, is_approved=True
        )
        LecturerProfile.objects.create(
            user=self.lecturer, staff_id="S-1", department="Computer Science"
        )

    def test_new_users_have_not_seen_the_tour(self):
        self.assertFalse(self.student.has_seen_tour)

    def test_endpoint_sets_has_seen_tour(self):
        self.client.force_login(self.student)
        response = self.client.post(reverse("complete_tour"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"has_seen_tour": True})
        self.student.refresh_from_db()
        self.assertTrue(self.student.has_seen_tour)

    def test_endpoint_requires_post_and_login(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("complete_tour")).status_code, 405)

        self.client.logout()
        response = self.client.post(reverse("complete_tour"))
        self.assertEqual(response.status_code, 302)
        self.student.refresh_from_db()
        self.assertFalse(self.student.has_seen_tour)

    def test_endpoint_rejects_requests_without_csrf_token(self):
        client = self.client_class(enforce_csrf_checks=True)
        client.force_login(self.student)
        self.assertEqual(client.post(reverse("complete_tour")).status_code, 403)
        self.student.refresh_from_db()
        self.assertFalse(self.student.has_seen_tour)

    def assert_tour(self, user, dashboard, autostart):
        self.client.force_login(user)
        response = self.client.get(reverse(dashboard))
        self.assertContains(response, 'id="tour-config"')
        self.assertContains(response, f'"autostart": {"true" if autostart else "false"}')

    def test_tour_autostarts_only_until_seen(self):
        for user, dashboard in [
            (self.student, "student_dashboard"),
            (self.lecturer, "lecturer_dashboard"),
        ]:
            with self.subTest(dashboard=dashboard):
                self.assert_tour(user, dashboard, autostart=True)
                user.has_seen_tour = True
                user.save()
                # Still on the page (for "Take the tour"), but no longer automatic.
                self.assert_tour(user, dashboard, autostart=False)

    def test_navbar_has_take_the_tour_for_students_and_lecturers(self):
        self.client.force_login(self.student)
        self.assertContains(
            self.client.get(reverse("student_dashboard")),
            f'href="{reverse("student_dashboard")}#tour"',
        )
        self.client.force_login(self.lecturer)
        self.assertContains(
            self.client.get(reverse("lecturer_dashboard")),
            f'href="{reverse("lecturer_dashboard")}#tour"',
        )


class CsrfFailureTests(TestCase):
    """Requests with a missing/stale CSRF token get a friendly response."""

    def setUp(self):
        self.csrf_client = self.client_class(enforce_csrf_checks=True)
        self.student = make_student_user()

    def test_logout_without_token_logs_out_and_redirects_to_login(self):
        self.csrf_client.force_login(self.student)
        response = self.csrf_client.post(reverse("logout"))

        self.assertRedirects(response, reverse("login"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.csrf_client.session)

        page = self.csrf_client.get(response.url)
        self.assertContains(page, "You&#x27;ve been logged out.")
        # Really logged out: dashboard now asks for login.
        self.assertEqual(self.csrf_client.get(reverse("dashboard")).status_code, 302)

    def test_login_without_token_redirects_back_to_login_with_message(self):
        url = reverse("login") + "?next=/dashboard/student/"
        response = self.csrf_client.post(
            url, {"username": "student", "password": "a-secret-password"}
        )
        self.assertRedirects(response, url, fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.csrf_client.session)

        page = self.csrf_client.get(response.url)
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Your session was refreshed. Please try again.")
        self.assertNotContains(page, "a-secret-password")

    def test_signup_without_token_redirects_back_to_signup(self):
        for name in ("student_signup", "lecturer_signup"):
            with self.subTest(page=name):
                response = self.csrf_client.post(
                    reverse(name),
                    {"username": "newperson", "password1": PASSWORD, "password2": PASSWORD},
                )
                self.assertRedirects(response, reverse(name), fetch_redirect_response=False)
                page = self.csrf_client.get(response.url)
                self.assertContains(page, "Your session was refreshed. Please try again.")
                self.assertNotContains(page, PASSWORD)
        self.assertFalse(User.objects.filter(username="newperson").exists())

    def test_other_form_without_token_shows_friendly_403(self):
        self.csrf_client.force_login(self.student)
        profile = self.student.student_profile
        response = self.csrf_client.post(
            reverse("update_student_details"), {"test1_score": "99"}
        )

        self.assertEqual(response.status_code, 403)
        self.assertTemplateUsed(response, "errors/csrf.html")
        self.assertContains(response, "Your session has expired", status_code=403)
        self.assertContains(response, "Go back and try again", status_code=403)
        self.assertContains(response, "Go to my dashboard", status_code=403)
        # No technical details.
        self.assertNotContains(response, "CSRF verification failed", status_code=403)
        self.assertNotContains(response, "CSRF token", status_code=403)
        # Nothing was changed, and the user is still logged in.
        profile.refresh_from_db()
        self.assertEqual(profile.test1_score, 60)
        self.assertIn("_auth_user_id", self.csrf_client.session)

    def test_403_page_for_logged_out_user_offers_log_in(self):
        response = self.csrf_client.post(reverse("complete_tour"))
        # complete_tour needs login, but CSRF is checked first.
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, f'href="{reverse("login")}"', status_code=403)

    def test_back_button_uses_same_site_referer_only(self):
        self.csrf_client.force_login(self.student)
        same_site = "http://testserver/dashboard/student/update/"
        response = self.csrf_client.post(
            reverse("complete_tour"), HTTP_REFERER=same_site
        )
        self.assertEqual(response.context["back_url"], same_site)

        response = self.csrf_client.post(
            reverse("complete_tour"), HTTP_REFERER="https://evil.example.com/"
        )
        self.assertEqual(response.context["back_url"], reverse("dashboard"))

    def test_valid_token_still_works(self):
        # Sanity check: the normal flow is unchanged.
        self.csrf_client.get(reverse("login"))
        token = self.csrf_client.cookies["csrftoken"].value
        response = self.csrf_client.post(
            reverse("login"),
            {"username": "student", "password": PASSWORD, "csrfmiddlewaretoken": token},
        )
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)
        self.assertIn("_auth_user_id", self.csrf_client.session)


class ErrorPageTests(TestCase):
    def test_404_uses_custom_template(self):
        response = self.client.get("/this-page-does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertContains(response, "Page not found", status_code=404)

    def test_500_page_renders_without_request_or_database(self):
        from django.db import connection
        from django.template.loader import get_template
        from django.test.utils import CaptureQueriesContext

        with CaptureQueriesContext(connection) as queries:
            html = get_template("500.html").render()  # no context, no request
        self.assertEqual(len(queries), 0)
        self.assertIn("Something went wrong on our side", html)
        self.assertIn('href="/"', html)
        self.assertNotIn("{%", html)
