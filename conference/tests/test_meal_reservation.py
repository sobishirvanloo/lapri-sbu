"""Meal-cost estimator in the two role-protected portals."""
from django.test import TestCase
from django.urls import reverse

from tests.helpers import make_user, seed


class MealEstimatorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.student = make_user('meal_student', 'student')
        cls.professor = make_user('meal_prof', 'professor')
        cls.reviewer = make_user('meal_reviewer', 'reviewer')

    def test_profile_header_links_to_meal_page_for_each_eligible_role(self):
        for member, url in ((self.student, reverse('services:lunch')),
                            (self.professor, reverse('professor:lunch')),
                            (self.reviewer, reverse('professor:lunch'))):
            with self.subTest(role=member.role):
                self.client.force_login(member)
                page = self.client.get(reverse('accounts:profile'))
                self.assertContains(page, f'<a class="nav-link" href="{url}">رزرو غذا</a>', html=True)
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_more_menu_links_to_correct_meal_page_for_guest_and_members(self):
        for member, url in ((None, reverse('services:lunch')),
                            (self.student, reverse('services:lunch')),
                            (self.professor, reverse('professor:lunch')),
                            (self.reviewer, reverse('professor:lunch'))):
            with self.subTest(member=member):
                if member is None:
                    self.client.logout()
                else:
                    self.client.force_login(member)
                home = self.client.get(reverse('content:home'))
                self.assertContains(home, f'<a href="{url}">رزرو غذا</a>', html=True)

    def test_meal_link_is_not_shown_to_roles_without_a_meal_page(self):
        from accounts.models import User
        from tests.helpers import make_staff_admin
        creator = make_staff_admin('meal_creator', User.Roles.CREATOR_ADMIN, 'creator_admins')
        self.client.force_login(creator)
        self.assertNotContains(self.client.get(reverse('accounts:profile')), '>رزرو غذا</a>')
        self.assertNotContains(self.client.get(reverse('content:home')), '>رزرو غذا</a>')
        self.client.logout()
        guest_link = self.client.get(reverse('services:lunch'))
        self.assertEqual(guest_link.status_code, 302)
        self.assertIn('/student/login/', guest_link['Location'])

    def test_student_can_choose_each_category_and_see_payment_instructions(self):
        self.client.force_login(self.student)
        page = self.client.get(reverse('services:lunch'))
        self.assertContains(page, 'ناهار ۳۰ آذر')
        self.assertContains(page, 'شام ۳۰ آذر (یلدا)')
        self.assertContains(page, 'ناهار ۱ دی')
        for key, price in [('lunch_30_student', 100000), ('lunch_30_guest', 300000),
                           ('dinner_30_student', 50000), ('dinner_30_guest', 200000),
                           ('lunch_1_student', 100000), ('lunch_1_guest', 300000)]:
            self.assertContains(page, f'data-meal-price="{price}"')
            self.assertContains(page, f'id="{key}"')
        self.assertContains(page, 'https://payment.sbu.ac.ir/')
        self.assertContains(page, 'پژوهشکده لیزر و پلاسما')
        self.assertContains(page, 'ثبت نام تغذیه')
        self.assertContains(page, 'مشخصات درست')
        self.assertContains(page, 'meal_estimator.js')

    def test_professor_and_reviewer_use_same_calculator(self):
        for user in (self.professor, self.reviewer):
            self.client.force_login(user)
            page = self.client.get(reverse('professor:lunch'))
            self.assertContains(page, 'id="meal-estimator"')
            self.assertContains(page, 'https://payment.sbu.ac.ir/')
            self.assertContains(page, 'href="/professor/"')

    def test_role_isolation_for_estimator(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse('professor:lunch')).status_code, 403)
        self.client.force_login(self.professor)
        self.assertEqual(self.client.get(reverse('services:lunch')).status_code, 403)

    def test_professor_dashboard_uses_student_cards_style_and_service_links(self):
        self.client.force_login(self.professor)
        page = self.client.get(reverse('professor:dashboard'))
        self.assertContains(page, 'class="cards"')
        self.assertContains(page, 'href="/professor/lunch/"')
        self.assertContains(page, 'href="/professor/dorm/"')
        self.assertNotContains(page, 'رزرو فعال نیست')
