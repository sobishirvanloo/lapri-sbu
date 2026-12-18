"""Content admins can reset one player's maze progress without touching accounts."""
import json
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import User
from audit.models import AuditLog
from content.models import ProgramBlock, YaldaSection
from content.yalda_models import OptoMazeAttempt, OptoMazeRunSession, OptoMazeScore, YaldaSignup
from tests.helpers import seed


class OptoResetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        ProgramBlock.objects.filter(slot='yalda').update(is_published=True)
        YaldaSection.objects.filter(key='chess').update(is_published=True, is_locked=False)
        cls.creator = User.objects.create_user('reset_creator', role=User.Roles.CREATOR_ADMIN, is_staff=True)
        cls.creator.groups.add(Group.objects.get(name='creator_admins'))
        cls.owner = User.objects.create_user('reset_player', first_name='بازیکن')
        cls.other = User.objects.create_user('keep_player')

    def setUp(self):
        self.url = reverse('creator_admin:opto_maze_reset')

    def _attempt(self, user, number, official, level=1):
        return OptoMazeAttempt.objects.create(
            user=user, level=level, attempt_number=number,
            is_official=official, run_jti=f'run-{user.pk}-{level}-{number}',
            score=310, badges=['flawless'], replay_data={'frames': [{'x': 1}]},
        )

    def test_reset_clears_only_chosen_players_maze_state_and_reopens_official_attempts(self):
        self._attempt(self.owner, 1, True)
        self._attempt(self.owner, 2, True)
        self._attempt(self.owner, 3, False)
        self._attempt(self.other, 1, True)
        OptoMazeScore.objects.create(user=self.owner, total_score=310, max_level=1,
                                     total_errors=4, best_time_ms=5000,
                                     level_scores={'1': 310}, badges=['flawless'])
        OptoMazeScore.objects.create(user=self.other, total_score=310, max_level=1,
                                     level_scores={'1': 310})
        YaldaSignup.objects.create(user=self.owner, name='ثبت نام', university='آزمایشگاه')
        self.client.force_login(self.owner)
        with patch('content.yalda.time.time', return_value=1000.0):
            start = self.client.post(reverse('content:yalda_chess_start'),
                                     data=json.dumps({'level': 1}), content_type='application/json')
        self.assertEqual(start.status_code, 200)
        self.assertTrue(start.json()['is_practice'])
        stale_token = start.json()['run_token']
        self.client.force_login(self.creator)
        page = self.client.get(self.url, {'q': 'reset_player'})
        self.assertContains(page, 'reset_player')
        self.assertContains(page, '۳')
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, {'user_id': str(self.owner.pk), 'confirm': '1'})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(OptoMazeScore.objects.filter(user=self.owner).exists())
        self.assertFalse(OptoMazeAttempt.objects.filter(user=self.owner).exists())
        self.assertFalse(OptoMazeRunSession.objects.filter(user=self.owner).exists())
        self.assertTrue(YaldaSignup.objects.filter(user=self.owner).exists())
        self.assertTrue(User.objects.filter(pk=self.owner.pk).exists())
        self.assertEqual(OptoMazeAttempt.objects.filter(user=self.other).count(), 1)
        self.assertTrue(OptoMazeScore.objects.filter(user=self.other).exists())
        self.assertTrue(AuditLog.objects.filter(user=self.creator, object_repr__icontains='هزارتو').exists())
        self.client.force_login(self.owner)
        game_page = self.client.get(reverse('content:yalda_chess'))
        self.assertEqual(game_page.context['maze_progress']['total_score'], 0)
        self.assertEqual(game_page.context['maze_progress']['max_unlocked'], 1)
        self.assertEqual(game_page.context['maze_progress']['attempts'], {})
        self.assertEqual(game_page.context['maze_progress']['badges'], [])
        with patch('content.yalda.time.time', return_value=1020.0):
            fresh = self.client.post(reverse('content:yalda_chess_start'),
                                     data=json.dumps({'level': 1}), content_type='application/json')
        self.assertEqual(fresh.status_code, 200)
        self.assertEqual(fresh.json()['official_used'], 0)
        self.assertFalse(fresh.json()['is_practice'])
        with patch('content.yalda.time.time', return_value=1020.0):
            stale = self.client.post(reverse('content:yalda_chess_pause'),
                                     data=json.dumps({'run_token': stale_token, 'action': 'pause'}),
                                     content_type='application/json')
        self.assertEqual(stale.status_code, 400)
        self.assertEqual(stale.json()['error'], 'invalid_run_session')

    def test_reset_requires_creator_permission_post_and_explicit_confirmation(self):
        OptoMazeScore.objects.create(user=self.owner, total_score=210, max_level=1,
                                     level_scores={'1': 210})
        self.client.force_login(self.other)
        self.assertNotEqual(self.client.get(self.url).status_code, 200)
        unauthorized = self.client.post(self.url, {'user_id': str(self.owner.pk), 'confirm': '1'})
        self.assertNotEqual(unauthorized.status_code, 200)
        self.assertTrue(OptoMazeScore.objects.filter(user=self.owner).exists())
        self.client.force_login(self.creator)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.client.post(self.url, {'user_id': str(self.owner.pk)}).status_code, 400)
        self.assertEqual(self.client.get(self.url, {'user_id': str(self.owner.pk)}).status_code, 200)
        self.assertTrue(OptoMazeScore.objects.filter(user=self.owner).exists())
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.creator)
        self.assertEqual(csrf_client.post(self.url, {'user_id': str(self.owner.pk), 'confirm': '1'}).status_code, 403)
        self.assertTrue(OptoMazeScore.objects.filter(user=self.owner).exists())
