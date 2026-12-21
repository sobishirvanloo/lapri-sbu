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

    def test_content_manager_can_change_add_and_remove_meals_in_both_portals(self):
        from accounts.models import User
        from content.models import MealOption
        from tests.helpers import make_staff_admin

        manager = make_staff_admin('meal_menu_manager', User.Roles.CREATOR_ADMIN, 'creator_admins')
        self.client.force_login(manager)
        menu = reverse('creator_admin:content_mealoption_changelist')
        self.assertContains(self.client.get(reverse('creator_admin:index')), menu)
        self.assertContains(self.client.get(menu), 'ناهار ۳۰ آذر')
        meal = MealOption.objects.get(title='ناهار ۳۰ آذر')
        change = reverse('creator_admin:content_mealoption_change', args=[meal.pk])
        add = reverse('creator_admin:content_mealoption_add')
        option = {'title': meal.title, 'student_price': 125000, 'guest_price': 320000,
                  'sort_order': meal.sort_order, 'is_active': 'on'}
        self.assertRedirects(self.client.post(change, option), menu)
        self.assertRedirects(self.client.post(add, {**option, 'title': 'صبحانهٔ نمونه',
                                                   'student_price': 45000, 'guest_price': 75000,
                                                   'sort_order': 5}), menu)
        added = MealOption.objects.get(title='صبحانهٔ نمونه')
        removed = MealOption.objects.get(title='ناهار ۱ دی')
        delete = reverse('creator_admin:content_mealoption_delete', args=[removed.pk])
        self.assertRedirects(self.client.post(delete, {'post': 'yes'}), menu)
        hidden = MealOption.objects.get(title='شام ۳۰ آذر (یلدا)')
        self.assertRedirects(self.client.post(reverse('creator_admin:content_mealoption_change', args=[hidden.pk]), {
            **option, 'title': hidden.title, 'is_active': '',
        }), menu)
        for user, route in ((self.student, 'services:lunch'), (self.professor, 'professor:lunch')):
            self.client.force_login(user)
            page = self.client.get(reverse(route))
            self.assertContains(page, 'data-meal-price="125000"')
            self.assertContains(page, 'data-meal-price="320000"')
            self.assertContains(page, '۱۲۵٬۰۰۰ تومان')
            self.assertContains(page, 'data-meal-price="45000"')
            self.assertContains(page, 'data-meal-price="75000"')
            self.assertLess(page.content.index(added.title.encode()), page.content.index(meal.title.encode()))
            self.assertNotContains(page, removed.title)
            self.assertNotContains(page, hidden.title)
            self.assertContains(page, 'https://payment.sbu.ac.ir/')

    def test_meal_menu_mutations_reject_unauthorized_roles(self):
        from accounts.models import User
        from content.models import MealOption
        from tests.helpers import make_staff_admin

        meal = MealOption.objects.first()
        panel = 'creator_admin:content_mealoption_'
        participants_admin = make_staff_admin('meal_participants_admin', User.Roles.STUDENT_ADMIN, 'student_admins')
        moderator = make_staff_admin('meal_photo_moderator', User.Roles.PHOTO_MODERATOR, 'photo_moderators')
        for user in (self.student, self.professor, participants_admin, moderator):
            self.client.force_login(user)
            for name, args, payload in (('add', [], {}), ('change', [meal.pk], {}),
                                        ('delete', [meal.pk], {'post': 'yes'})):
                with self.subTest(role=user.role, action=name):
                    response = self.client.post(reverse(panel + name, args=args), payload)
                    self.assertIn(response.status_code, (302, 403))
        self.assertTrue(MealOption.objects.filter(pk=meal.pk, student_price=meal.student_price).exists())
        self.assertEqual(MealOption.objects.count(), 3)

    def test_invalid_price_is_not_saved(self):
        from accounts.models import User
        from content.models import MealOption
        from tests.helpers import make_staff_admin

        manager = make_staff_admin('meal_price_manager', User.Roles.CREATOR_ADMIN, 'creator_admins')
        self.client.force_login(manager)
        response = self.client.post(reverse('creator_admin:content_mealoption_add'), {
            'title': 'وعدهٔ آزمایشی', 'student_price': '-1', 'guest_price': '1000.5',
            'sort_order': '100', 'is_active': 'on',
        })
        self.assertEqual(response.status_code, 200)
        self.assertCountEqual(response.context['adminform'].form.errors, ['student_price', 'guest_price'])
        self.assertFalse(MealOption.objects.filter(title='وعدهٔ آزمایشی').exists())

    def test_empty_menu_does_not_offer_payment(self):
        from content.models import MealOption

        MealOption.objects.update(is_active=False)
        self.client.force_login(self.student)
        page = self.client.get(reverse('services:lunch'))
        self.assertContains(page, 'هیچ وعدهٔ غذایی')
        self.assertNotContains(page, 'data-meal-price')
        self.assertNotContains(page, 'https://payment.sbu.ac.ir/')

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
