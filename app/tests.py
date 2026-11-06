"""Tests for manual courses and the staff enrollment UI.

The risky parts are the two places manual courses meet older code that assumed
every course came from Canvas: the importer (which wipes rosters) and the login
check (which only recognised Canvas-style year-long names).
"""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from aitutor.utils.enrollment import tutor_languages
from app.canvas import users as canvas_users
from app.models import Course, FeatureFlag, Student

YEAR = "26/27"


def canvas_course(**kw):
    defaults = dict(course_id=17942, section_id=25543, name="2(A) - CS I - Canora - S1",
                    type="CS1", year=YEAR, semester=1, period=2)
    defaults.update(kw)
    return Course.objects.create(**defaults)


def manual_course(**kw):
    defaults = dict(name="FTC 12345", type="team", year=YEAR, is_manual=True)
    defaults.update(kw)
    return Course.objects.create(**defaults)


def student(pk, fname="Ada", lname="Lovelace", **kw):
    return Student.objects.create(id=pk, fname=fname, lname=lname,
                                  email=f"{fname.lower()}{pk}@lhprep.org", **kw)


class CanvasImportTests(TestCase):
    """Re-importing from Canvas must never touch a hand-built roster."""

    @patch("app.canvas.users.get_canvas")
    def test_import_course_skips_manual_course(self, get_canvas):
        course = manual_course()
        course.students.add(student(1))

        canvas_users.import_course(course)

        get_canvas.assert_not_called()
        self.assertEqual(course.students.count(), 1)

    @patch("app.canvas.users.import_course")
    def test_reimport_all_only_visits_canvas_courses(self, import_course):
        canvas = canvas_course()
        manual_course()

        canvas_users.re_import_all_courses()

        import_course.assert_called_once_with(canvas)


@override_settings(CURRENT_ACADEMIC_YEAR=YEAR, CURRENT_SEMESTER=1)
class ActiveStudentTests(TestCase):
    """Login requires an active course. A team-only student must count."""

    def test_year_long_manual_course_counts_as_active(self):
        s = student(1)
        manual_course().students.add(s)
        self.assertTrue(s.is_active(enforce_semester=True))
        self.assertIn("FTC 12345", s.all_courses_str())

    def test_last_years_manual_course_does_not(self):
        s = student(1)
        manual_course(year="25/26").students.add(s)
        self.assertFalse(s.is_active(enforce_semester=True))

    def test_other_semester_still_excluded(self):
        s = student(1)
        canvas_course(semester=2).students.add(s)
        self.assertFalse(s.is_active(enforce_semester=True))

    def test_canvas_yr_course_still_counts(self):
        # Canvas year-long sections were recognised by name before; keep that.
        s = student(1)
        canvas_course(semester=2, name="12(A) - CSA AP - Canora - YR").students.add(s)
        self.assertTrue(s.is_active(enforce_semester=True))

    def test_manual_team_course_unlocks_ftc_tutor(self):
        FeatureFlag.objects.update_or_create(id="tutor_available_team", defaults={"enabled": True})
        s = student(1)
        manual_course().students.add(s)
        self.assertEqual(tutor_languages(s), ["ftc"])


@override_settings(CURRENT_ACADEMIC_YEAR=YEAR, CURRENT_SEMESTER=1)
class EnrollmentViewTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user("teach", password="pw", is_staff=True)
        self.client.force_login(self.staff)
        self.ada = student(1, "Ada", "Lovelace")
        self.grace = student(2, "Grace", "Hopper")
        self.team = manual_course()
        self.cs1 = canvas_course()

    def test_requires_staff(self):
        self.client.logout()
        User.objects.create_user("kid", password="pw")
        self.client.login(username="kid", password="pw")
        for url in (reverse("enrollment_index"),
                    reverse("enrollment_course", args=[self.team.pk]),
                    reverse("enrollment_student", args=[self.ada.pk])):
            self.assertEqual(self.client.get(url).status_code, 302, url)

        self.client.post(reverse("enrollment_enroll"), {"course": self.team.pk, "student": self.ada.pk})
        self.assertFalse(self.team.students.exists())

    def test_index_splits_manual_and_canvas(self):
        resp = self.client.get(reverse("enrollment_index"))
        self.assertEqual(resp.context["manual_courses"], [self.team])
        self.assertEqual(resp.context["canvas_courses"], [self.cs1])

    def test_index_student_search(self):
        resp = self.client.get(reverse("enrollment_index"), {"q": "grace hop"})
        self.assertEqual(list(resp.context["results"]), [self.grace])

        resp = self.client.get(reverse("enrollment_index"), {"q": "1"})
        self.assertIn(self.ada, resp.context["results"])

    def test_create_manual_course(self):
        resp = self.client.post(reverse("enrollment_course_new"), {
            "name": "Chess Club", "type": "other", "year": YEAR, "semester": "", "period": "",
        })
        course = Course.objects.get(name="Chess Club")
        self.assertRedirects(resp, reverse("enrollment_course", args=[course.pk]))
        self.assertTrue(course.is_manual)
        self.assertIsNone(course.course_id)
        self.assertIsNone(course.semester)

    def test_create_rejects_bad_semester(self):
        resp = self.client.post(reverse("enrollment_course_new"), {
            "name": "Bad", "type": "other", "year": YEAR, "semester": "3",
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Course.objects.filter(name="Bad").exists())

    def test_batch_enroll_from_course_page(self):
        next_url = reverse("enrollment_course", args=[self.team.pk]) + "?q=a"
        resp = self.client.post(reverse("enrollment_enroll"), {
            "course": self.team.pk, "student": [self.ada.pk, self.grace.pk], "next": next_url,
        })
        self.assertRedirects(resp, next_url)
        self.assertEqual(set(self.team.students.all()), {self.ada, self.grace})

    def test_enroll_from_student_page_works_for_canvas_course_too(self):
        self.client.post(reverse("enrollment_enroll"), {"course": self.cs1.pk, "student": self.ada.pk})
        self.assertIn(self.ada, self.cs1.students.all())

    def test_unenroll(self):
        self.team.students.add(self.ada, self.grace)
        self.client.post(reverse("enrollment_unenroll"), {"course": self.team.pk, "student": self.ada.pk})
        self.assertEqual(list(self.team.students.all()), [self.grace])

    def test_offsite_next_is_ignored(self):
        resp = self.client.post(reverse("enrollment_enroll"), {
            "course": self.team.pk, "student": self.ada.pk, "next": "https://evil.example/",
        })
        self.assertRedirects(resp, reverse("enrollment_course", args=[self.team.pk]))

    def test_mutations_require_post(self):
        self.assertEqual(self.client.get(reverse("enrollment_enroll")).status_code, 405)
        self.assertEqual(self.client.get(reverse("enrollment_unenroll")).status_code, 405)

    def test_course_search_hides_already_enrolled(self):
        self.team.students.add(self.ada)
        resp = self.client.get(reverse("enrollment_course", args=[self.team.pk]), {"q": "lovelace"})
        self.assertEqual(list(resp.context["results"]), [])
        self.assertContains(resp, "Ada Lovelace")  # still shown, in the roster

    def test_canvas_course_page_warns_and_is_not_editable(self):
        resp = self.client.get(reverse("enrollment_course", args=[self.cs1.pk]))
        self.assertContains(resp, "synced from Canvas")
        self.assertIsNone(resp.context["form"])

        self.assertEqual(self.client.post(reverse("enrollment_course_edit", args=[self.cs1.pk]),
                                          {"name": "x", "type": "other", "year": YEAR}).status_code, 404)
        self.assertEqual(self.client.post(reverse("enrollment_course_delete", args=[self.cs1.pk])).status_code, 404)
        self.assertTrue(Course.objects.filter(pk=self.cs1.pk).exists())

    def test_edit_and_delete_manual_course(self):
        self.team.students.add(self.ada)
        self.client.post(reverse("enrollment_course_edit", args=[self.team.pk]), {
            "name": "FTC 12345 Varsity", "type": "team", "year": YEAR, "semester": "", "period": "",
        })
        self.team.refresh_from_db()
        self.assertEqual(self.team.name, "FTC 12345 Varsity")

        resp = self.client.post(reverse("enrollment_course_delete", args=[self.team.pk]))
        self.assertRedirects(resp, reverse("enrollment_index"))
        self.assertFalse(Course.objects.filter(pk=self.team.pk).exists())
        self.assertTrue(Student.objects.filter(pk=self.ada.pk).exists())

    def test_student_page(self):
        self.team.students.add(self.ada)
        old = manual_course(name="Old Team", year="25/26")
        old.students.add(self.ada)

        resp = self.client.get(reverse("enrollment_student", args=[self.ada.pk]))
        self.assertEqual(resp.status_code, 200)
        rows = {r["course"]: r["current"] for r in resp.context["enrollments"]}
        self.assertEqual(rows, {self.team: True, old: False})
        # Only this year's courses they aren't already in are offered.
        self.assertEqual(resp.context["addable_manual"], [])
        self.assertEqual(resp.context["addable_canvas"], [self.cs1])
