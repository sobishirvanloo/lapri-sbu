"""Search and promote existing accounts without resetting their identity or password."""
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from audit.models import AuditLog
from tests.helpers import make_staff_admin, make_user, seed


class AssignExistingUsersTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.root = User.objects.create_superuser('assign-root', 'root@example.test', 'StrongPass!123')
        cls.student_admin = make_staff_admin('assign-staff', User.Roles.STUDENT_ADMIN, 'student_admins')
        cls.person = make_user('existing-member', User.Roles.STUDENT, first_name='نیلوفر',
                               last_name='مرادی', email='nilou@example.test')

    def test_non_superadmin_cannot_search_or_promote_anyone(self):
        for actor in (self.student_admin, self.person):
            self.client.force_login(actor)
            for namespace in ('reviewer_admin', 'student_admin', 'creator_admin'):
                url = reverse(f'{namespace}:assign_existing')
                self.assertNotEqual(self.client.get(url, {'q': 'existing-member'}).status_code, 200)
                response = self.client.post(url, {'user_id': str(self.person.pk),
                    'source_role': 'student', 'role': 'creator_admin', 'confirm': 'on'})
                self.assertTrue(response.status_code == 403 or
                                (response.status_code == 302 and 'login' in response['Location']))
            if actor.is_staff:
                response = self.client.get(reverse('student_admin:support_agents'),
                                           {'q': 'existing-member'})
                self.assertNotContains(response, 'existing-member')
                response = self.client.post(reverse('student_admin:support_agents'), {
                    'action': 'assign_existing', 'user_id': str(self.person.pk),
                    'source_role': 'student', 'confirm': 'on'})
                self.assertEqual(response.status_code, 403)
        self.person.refresh_from_db()
        self.assertEqual(self.person.role, User.Roles.STUDENT)

    def test_cannot_convert_superuser_or_stale_or_unconfirmed_role(self):
        self.client.force_login(self.root)
        url = reverse('student_admin:assign_existing')
        for payload in (
            {'user_id': str(self.root.pk), 'source_role': 'superadmin', 'role': 'student_admin', 'confirm': 'on'},
            {'user_id': str(self.person.pk), 'source_role': 'professor', 'role': 'student_admin', 'confirm': 'on'},
            {'user_id': str(self.person.pk), 'source_role': 'student', 'role': 'student_admin'},
            {'user_id': str(self.person.pk), 'source_role': 'student', 'role': 'superadmin', 'confirm': 'on'},
        ):
            with self.subTest(payload=payload):
                self.assertIn(self.client.post(url, payload).status_code, (400, 404))
        self.root.refresh_from_db()
        self.person.refresh_from_db()
        self.assertTrue(self.root.is_superuser)
        self.assertFalse(self.person.is_staff)

    def test_search_matches_phone_but_does_not_show_other_people(self):
        self.person.phone = '09121234567'
        self.person.save(update_fields=['phone'])
        another = make_user('unrelated-user', User.Roles.STUDENT)
        self.client.force_login(self.root)
        response = self.client.get(reverse('creator_admin:assign_existing'), {'q': '09121234567'})
        self.assertContains(response, 'existing-member')
        self.assertNotContains(response, another.username)

    def test_support_page_can_search_and_convert_existing_member_for_superadmin(self):
        self.client.force_login(self.root)
        url = reverse('student_admin:support_agents')
        self.assertContains(self.client.get(url, {'q': 'نیلوفر'}), 'existing-member')
        response = self.client.post(url, {'action': 'assign_existing', 'user_id': str(self.person.pk),
                                          'source_role': 'student', 'confirm': 'on'})
        self.assertRedirects(response, url, fetch_redirect_response=False)
        self.person.refresh_from_db()
        self.assertEqual(self.person.role, User.Roles.SUPPORT_AGENT)
        self.assertFalse(self.person.is_staff)
        self.assertTrue(self.person.groups.filter(name='support_agents').exists())
        self.client.force_login(self.person)
        self.assertEqual(self.client.get(reverse('support:panel')).status_code, 200)

    def test_group_bootstrap_backfills_preexisting_support_agents(self):
        from django.core.management import call_command
        legacy = make_user('legacy-agent', User.Roles.SUPPORT_AGENT)
        legacy.groups.clear()
        call_command('setup_groups', verbosity=0)
        self.assertTrue(legacy.groups.filter(name='support_agents').exists())

    def test_superadmin_menu_links_to_search_in_each_admin_section(self):
        self.client.force_login(self.root)
        for namespace in ('reviewer_admin', 'student_admin', 'creator_admin'):
            with self.subTest(namespace=namespace):
                page = self.client.get(reverse(f'{namespace}:index'))
                self.assertContains(page, reverse(f'{namespace}:assign_existing'))

    def test_cli_support_agent_gets_role_group_without_admin_staff_privilege(self):
        from django.core.management import call_command
        call_command('create_admin', username='cli-support-agent', role='support_agent',
                     password='StrongPass!123', verbosity=0)
        agent = User.objects.get(username='cli-support-agent')
        self.assertFalse(agent.is_staff)
        self.assertTrue(agent.groups.filter(name='support_agents').exists())

    def test_student_admin_assignment_preserves_inactive_state_and_profile(self):
        self.person.is_active = False
        self.person.save(update_fields=['is_active'])
        self.client.force_login(self.root)
        response = self.client.post(reverse('student_admin:assign_existing'), {
            'user_id': str(self.person.pk), 'source_role': 'student',
            'role': 'student_admin', 'confirm': 'on'})
        self.assertEqual(response.status_code, 302)
        self.person.refresh_from_db()
        self.assertEqual(self.person.role, User.Roles.STUDENT_ADMIN)
        self.assertTrue(self.person.groups.filter(name='student_admins').exists())
        self.assertEqual(self.person.first_name, 'نیلوفر')
        self.assertFalse(self.person.is_active)

    def test_native_admin_role_sync_drops_support_group_when_role_changes(self):
        from accounts.admin import BaseSiteUserAdmin
        agent = make_user('native-switch-agent', User.Roles.SUPPORT_AGENT)
        agent.groups.add(Group.objects.get(name='support_agents'))
        agent.role = User.Roles.STUDENT_ADMIN
        agent.save(update_fields=['role'])
        BaseSiteUserAdmin._sync_role_groups(None, agent)
        self.assertFalse(agent.groups.filter(name='support_agents').exists())
        self.assertTrue(agent.groups.filter(name='student_admins').exists())

    def test_reassigning_support_agent_removes_old_group_and_enables_creator_site(self):
        self.client.force_login(self.root)
        agent = make_user('switch-agent', User.Roles.SUPPORT_AGENT)
        agent.groups.add(Group.objects.get(name='support_agents'))
        url = reverse('creator_admin:assign_existing')
        response = self.client.post(url, {'user_id': str(agent.pk), 'role': 'creator_admin',
                                          'source_role': 'support_agent', 'confirm': 'on'})
        self.assertEqual(response.status_code, 302)
        agent.refresh_from_db()
        self.assertEqual(agent.role, User.Roles.CREATOR_ADMIN)
        self.assertTrue(agent.groups.filter(name='creator_admins').exists())
        self.assertFalse(agent.groups.filter(name='support_agents').exists())
        self.client.force_login(agent)
        self.assertEqual(self.client.get(reverse('creator_admin:index')).status_code, 200)
        self.assertEqual(self.client.get(reverse('support:panel')).status_code, 403)

    def test_superadmin_searches_and_assigns_existing_member_to_review_admin(self):
        self.client.force_login(self.root)
        url = reverse('reviewer_admin:assign_existing')
        result = self.client.get(url, {'q': 'nilou@example.test'})
        self.assertContains(result, 'existing-member')
        self.assertNotContains(self.client.get(url), 'existing-member')
        old_password = self.person.password
        response = self.client.post(url, {'user_id': str(self.person.pk), 'role': 'reviewer_admin',
                                          'source_role': 'student', 'confirm': 'on'})
        self.assertRedirects(response, url, fetch_redirect_response=False)
        self.person.refresh_from_db()
        self.assertEqual(self.person.role, User.Roles.REVIEWER_ADMIN)
        self.assertTrue(self.person.is_staff)
        self.assertFalse(self.person.is_superuser)
        self.assertEqual(self.person.password, old_password)
        self.assertTrue(self.person.groups.filter(name='reviewer_admins').exists())
        self.assertEqual(self.client.get('/reviewer/admin/').status_code, 200)  # root still logged in
        self.client.force_login(self.person)
        self.assertEqual(self.client.get('/reviewer/admin/').status_code, 200)
        self.assertTrue(AuditLog.objects.filter(event=AuditLog.Event.ADMIN_CHANGE,
                                                details__target_id=self.person.pk).exists())
