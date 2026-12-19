from django.test import TestCase

from accounts.models import User
from tests.helpers import assign, make_paper, make_staff_admin, make_user, seed


from tests.helpers import without_interactive_challenge

@without_interactive_challenge
class PortalThemeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()

    def test_public_forms_and_user_workspaces(self):
        for path in ('/register/', '/student/login/', '/professor/login/', '/reviewer/login/',
                     '/creator/login/', '/student/password/reset/'):
            self.assertContains(self.client.get(path), 'portal.css', msg_prefix=path)
        for role in ('student', 'professor', 'reviewer'):
            actor = make_user(role, role)
            self.client.force_login(actor)
            for suffix in ('', 'password/change/'):
                self.assertContains(self.client.get(f'/{role}/{suffix}'), 'portal.css')
            if role == 'reviewer':
                item = assign(actor, make_paper())
                self.assertContains(self.client.get(f'/reviewer/oral/{item.pk}/'), 'portal.css')
                self.assertContains(self.client.get('/professor/'), 'portal.css')

    def test_admin_login_uses_conference_entry(self):
        for area in ('student', 'reviewer', 'creator'):
            path = f'/{area}/admin/login/'
            destination = f'/{area}/admin/'
            response = self.client.get(path, {'next': destination})
            self.assertTemplateUsed(response, 'auth/entry.html')
            self.assertContains(response, 'portal.css')
            self.assertContains(response, 'name="csrfmiddlewaretoken"')
            self.assertContains(response, f'name="next" value="{destination}"')
            self.assertNotContains(response, '/register/')
            self.assertNotContains(response, 'href=""')
            self.assertContains(self.client.post(path, {}), 'field-error')

    def test_management_keeps_existing_styles(self):
        root = User.objects.create_superuser(username='root')
        for area in ('student', 'reviewer', 'creator'):
            self.client.logout()

            manager = make_staff_admin(area, f'{area}_admin', f'{area}_admins')
            for actor in (manager, root):
                self.client.force_login(actor)
                self.assertContains(self.client.get('/student/login/'), 'portal.css')
                for suffix in ('', 'admin/'):
                    self.assertNotContains(self.client.get(f'/{area}/{suffix}'), 'portal.css')
