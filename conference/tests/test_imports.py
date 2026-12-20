"""The documented stdin import flow must be atomic and preserve user identities."""
import secrets
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from accounts.models import User
from reviews.models import Assignment, Paper, Review
from tests.helpers import assign, make_paper, make_reviewer, make_student


from tests.helpers import without_interactive_challenge

@without_interactive_challenge
class ImportTests(TestCase):
    def test_individual_initial_passwords_work_without_email_and_are_not_overwritten(self):
        for role in ('professor', 'reviewer', 'student'):
            with self.subTest(role=role):
                password = secrets.token_urlsafe(24)
                username = f'new-{role}'
                self.run_csv(f'import_{role}s', f'username,initial_password\n{username},{password}\n')
                person = User.objects.get(username=username)
                self.assertEqual(person.role, role)
                self.assertNotEqual(person.password, password)
                self.assertTrue(person.check_password(password))
                self.client.logout()
                response = self.client.post(f'/{"professor" if role == "reviewer" else role}/login/', {'username': username, 'password': password})
                self.assertRedirects(response, f'/{"professor" if role == "reviewer" else role}/')
                self.run_csv(f'import_{role}s', f'username,initial_password\n{username},{secrets.token_urlsafe(24)}\n')
                person.refresh_from_db()
                self.assertTrue(person.check_password(password))

    def test_import_never_grants_or_revokes_review_access(self):
        reviewer = make_reviewer('dual')
        with self.assertRaises(CommandError):
            self.run_csv('import_professors', 'username\ndual\n')
        self.run_csv('import_professors', 'username\nprof\n')
        with self.assertRaises(CommandError):
            self.run_csv('import_reviewers', 'username\nprof\n')
        reviewer.refresh_from_db()
        self.assertTrue(reviewer.is_reviewer)
        self.assertEqual(User.objects.get(username='prof').role, 'professor')
        self.assertEqual(User.objects.count(), 2)

    def test_invalid_supplied_password_rolls_back_file_without_printing_secret(self):
        weak = secrets.token_hex(2)
        with self.assertRaises(CommandError) as error:
            self.run_csv('import_students', f'username,initial_password\na,{secrets.token_urlsafe(24)}\nb,{weak}\n')
        self.assertNotIn(weak, str(error.exception))
        self.assertFalse(User.objects.exists())

    def run_csv(self, command, text):
        stream = StringIO(text)
        with patch("sys.stdin", stream):
            call_command(command, "-", stdout=StringIO())
        return stream

    def test_utf8_bom_stdin_and_repeat_import(self):
        cases = (
            ("import_students", "username,email\ns,s@example.com\n"),
            ("import_reviewers", "username,email\nr,r@example.com\n"),
            ("import_papers", "code,title,presenter_name,corresponding_author,field,kind\nT,Title,P,A,F,شفاهی\n"),
            ("import_assignments", "paper_code,reviewer_username\nT,r\n"),
        )
        for command, data in cases:
            for _ in range(2):
                self.assertFalse(self.run_csv(command, "\ufeff" + data).closed)
        self.assertEqual(User.objects.count(), 2)
        self.assertFalse(User.objects.get(username="r").has_usable_password())
        self.assertEqual(Paper.objects.count(), 1)
        self.assertEqual(Assignment.objects.count(), 1)

    def test_cross_role_collision_rejects_whole_file(self):
        student = make_student("reserved")
        with self.assertRaises(CommandError):
            self.run_csv("import_reviewers", "username\nnew_user\nreserved\n")
        student.refresh_from_db()
        self.assertEqual(student.role, "student")
        self.assertFalse(User.objects.filter(username="new_user").exists())

    def test_malformed_rows_are_rejected_before_partial_changes(self):
        for row in ("second,s@example.com,extra", "second"):
            with self.subTest(row=row), self.assertRaises(CommandError):
                self.run_csv("import_students", f"username,email\nfirst,f@example.com\n{row}\n")
        self.assertFalse(User.objects.exists())

    def test_admin_account_is_not_replaced_by_student_import(self):
        admin = User.objects.create_superuser(username="admin", email="old@example.com")
        with self.assertRaises(CommandError):
            self.run_csv("import_students", "username,email\nadmin,other@example.com\n")
        admin.refresh_from_db()
        self.assertEqual(admin.email, "old@example.com")
        self.assertEqual(admin.role, "superadmin")

    def test_invalid_assignments_roll_back_all_rows(self):
        make_paper("P")
        make_reviewer("r")
        with self.assertRaises(CommandError):
            self.run_csv("import_assignments", "paper_code,reviewer_username\nP,r\nP,missing\n")
        self.assertFalse(Assignment.objects.exists())

    def test_import_cannot_reclassify_graded_paper(self):
        paper = make_paper("P")
        Review.objects.create(assignment=assign(make_reviewer(), paper))
        with self.assertRaises(CommandError):
            self.run_csv("import_papers", "code,title,presenter_name,corresponding_author,field,kind\nP,T,P,A,F,poster\n")
        paper.refresh_from_db()
        self.assertEqual(paper.kind, "oral")

    def test_empty_title_is_rejected_and_import_is_atomic(self):
        with self.assertRaises(CommandError):
            self.run_csv("import_papers", "code,title,presenter_name,corresponding_author,field,kind\nA,T,P,A,F,poster\nB,,P,A,F,oral\n")
        self.assertFalse(Paper.objects.exists())
