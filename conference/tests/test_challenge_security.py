from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase

from accounts.security import check_limit


class ChallengeSecurityTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_login_challenge_is_required_and_rendered_on_all_portals(self):
        for path in ('/student/login/', '/professor/login/', '/reviewer/admin/login/', '/creator/login/', '/support/login/', '/student/admin/login/'):
            client = Client()
            page = client.get(path)
            self.assertContains(page, 'name="challenge_answer"')
            denied = client.post(path, {'username': 'nobody', 'password': 'wrong'})
            self.assertEqual(denied.status_code, 400)

    def test_login_ip_rate_limit_shared_across_sessions(self):
        for index in range(12):
            client = Client()
            client.get('/student/login/')
            answer = client.session['security_challenge_answer']
            result = client.post('/student/login/', {'username': f'person{index}', 'password': 'bad', 'challenge_answer': str(answer)})
        self.assertEqual(result.status_code, 429)

    def test_challenge_one_use_and_persian_digits(self):
        client = Client()
        client.get('/student/login/')
        answer = client.session['security_challenge_answer']
        persian = str(answer).translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹'))
        data = {'username': 'nobody', 'password': 'bad', 'challenge_answer': persian}
        self.assertEqual(client.post('/student/login/', data).status_code, 200)
        self.assertEqual(client.post('/student/login/', data).status_code, 400)

    def test_registration_and_ticket_require_challenge(self):
        from accounts.models import RegistrationPolicy
        policy = RegistrationPolicy.current()
        policy.student = True
        policy.save(update_fields=['student'])
        self.assertContains(self.client.get('/register/?role=student'), 'name="challenge_answer"')
        denied_signup = self.client.post('/register/?role=student', {'role': 'student'})
        self.assertEqual(denied_signup.status_code, 400)
        user = get_user_model().objects.create_user(username='ticketperson', password='abcde')
        self.client.force_login(user)
        self.assertContains(self.client.get('/contact/'), 'name="challenge_answer"')
        self.assertEqual(self.client.post('/contact/', {'category': 'technical', 'subject': 'سلام', 'message': 'کمک'}).status_code, 400)

    def test_valid_ticket_challenge_creates_ticket(self):
        from support.models import Ticket
        user = get_user_model().objects.create_user(username='ticketchallenge', role='student', password='Q8!aB')
        self.client.force_login(user)
        self.client.get('/contact/')
        answer = self.client.session['security_challenge_answer']
        response = self.client.post('/contact/', {'category': 'executive',
            'subject': 'کمک', 'message': 'متن درخواست', 'challenge_answer': answer})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Ticket.objects.filter(user=user).count(), 1)

    def test_valid_login_challenge_allows_successful_login(self):
        user = get_user_model().objects.create_user(username='captchauser', role='student', password='Q8!aB')
        self.client.get('/student/login/')
        answer = self.client.session['security_challenge_answer']
        response = self.client.post('/student/login/', {'username': user.username,
            'password': 'Q8!aB', 'challenge_answer': answer})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/student/')

    def test_signup_accepts_correct_challenge_and_five_character_password(self):
        from accounts.models import RegistrationPolicy
        policy = RegistrationPolicy.current()
        policy.student = True
        policy.save(update_fields=['student'])
        self.client.get('/register/?role=student')
        answer = self.client.session['security_challenge_answer']
        response = self.client.post('/register/?role=student', {
            'role': 'student', 'username': 'captchatest', 'first_name': 'رضا',
            'last_name': 'آزمایشی', 'phone': '09128889990',
            'password1': 'Q8!aB', 'password2': 'Q8!aB',
            'challenge_answer': answer,
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/student/')
        self.assertTrue(get_user_model().objects.get(username='captchatest').check_password('Q8!aB'))

    def test_five_character_password_is_allowed_but_four_is_rejected(self):
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError
        validate_password('Q8!aB')
        with self.assertRaises(ValidationError):
            validate_password('Q8!a')

    def test_database_backed_limit_is_shared_across_clients(self):
        for _ in range(10):
            self.assertFalse(check_limit('signup', '127.0.0.77', 10, 900))
        self.assertTrue(check_limit('signup', '127.0.0.77', 10, 900))
