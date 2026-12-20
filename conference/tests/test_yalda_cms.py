import json
import tempfile
from importlib import import_module
from io import BytesIO
from types import SimpleNamespace

from django.apps import apps
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from PIL import Image

from audit.models import AuditLog
from content.models import ProgramBlock, YaldaSection, YaldaWinner
from tests.helpers import PASSWORD, make_staff_admin, make_user, seed


def picture():
    buf = BytesIO()
    Image.new('RGB', (16, 12), 'navy').save(buf, 'PNG')
    return SimpleUploadedFile('banner.png', buf.getvalue(), 'image/png')


from tests.helpers import without_interactive_challenge

@without_interactive_challenge
class YaldaCmsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.creator = make_staff_admin('editor-y', 'creator_admin', 'creator_admins')
        cls.manager = make_staff_admin('manager-y', 'student_admin', 'student_admins')
        cls.event = ProgramBlock.objects.get(slot='yalda')
        cls.section = YaldaSection.objects.get(key='golden')

    def test_public_page_without_editor_setup(self):
        page = self.client.get('/quantum-yalda/')
        self.assertContains(page, 'جشنواره علمی یلدای کوانتومی')
        self.assertContains(page, 'در بلندترین شب سال')
        for device in ('desktop', 'mobile'):
            self.assertContains(page, f'/assets/img/yalda_{device}.jpeg')
        html = page.content.decode()
        ids = ['hero-overlay-banner', 'golden-photon-section', 'yalda-photon-section',
               'optical-chess-section', 'innovation-challenge-section']
        positions = [html.index(f'id="{name}"') for name in ids]
        self.assertEqual(positions, sorted(positions))
        self.assertContains(page, 'data-rank=', count=12)
        self.assertContains(page, 'href="/quantum-yalda/opto-mouse-maze/" target="_blank"')
        for key in ('golden', 'yalda'):
            self.assertContains(page, f'href="/quantum-yalda/{key}/gallery/"')
            for field in ('author', 'org', 'title', 'desc', 'file'):
                self.assertContains(page, f'id="{key}-{field}-input"')
        self.assertContains(page, '<fieldset disabled', count=2)
        self.assertFalse(ProgramBlock.objects.exclude(slot='yalda').filter(is_published=True).exists())

    def test_upgrade_keeps_editor_drafts_and_withdrawals_private(self):
        migration = import_module('content.migrations.0004_yalda_landing')
        # Recreate the migration's frozen 0003 seed; the current chess copy
        # was deliberately changed by migration 0015.
        for key, eyebrow, title, description in migration.DEFAULT_SECTIONS:
            YaldaSection.objects.filter(key=key).update(
                eyebrow=eyebrow, title=title, description=description
            )
        self.section.refresh_from_db()
        block = ProgramBlock.objects.filter(slot='yalda')
        block.update(is_published=False, title='پیش‌نویس خصوصی', subtitle='', body='')
        migration.enable_untouched_landing(apps, SimpleNamespace(connection=connection))
        self.assertNotContains(self.client.get('/quantum-yalda/'), 'پیش‌نویس خصوصی')
        self.assertFalse(block.get().is_published)
        block.update(title='')
        original = self.section.description
        self.section.description = 'هنوز آماده نیست'
        self.section.save()
        migration.enable_untouched_landing(apps, SimpleNamespace(connection=connection))
        self.assertFalse(block.get().is_published)
        self.section.description = original
        self.section.save()
        LogEntry.objects.create(user=self.creator, content_type=ContentType.objects.get_for_model(ProgramBlock),
                                object_id=str(self.event.pk), object_repr=str(self.event), action_flag=CHANGE)
        migration.enable_untouched_landing(apps, SimpleNamespace(connection=connection))
        self.assertFalse(block.get().is_published)
        self.assertEqual(self.client.get('/quantum-yalda/golden/gallery/').status_code, 404)

        # Restoring the default section copy was an edit, even after the editor is gone.
        audit = AuditLog.objects.create(user=self.creator, area=AuditLog.Area.CREATOR,
                                        event=AuditLog.Event.ADMIN_CHANGE, object_repr=str(self.section))
        self.creator.delete()
        self.assertFalse(LogEntry.objects.exists())
        self.assertTrue(AuditLog.objects.filter(pk=audit.pk, user=None).exists())
        migration.enable_untouched_landing(apps, SimpleNamespace(connection=connection))
        self.assertFalse(block.get().is_published)
        audit.delete()
        migration.enable_untouched_landing(apps, SimpleNamespace(connection=connection))
        self.assertTrue(block.get().is_published)

    def test_roles_and_sections(self):
        self.assertEqual(list(YaldaSection.objects.values_list('key', flat=True)),
                         ['golden', 'yalda', 'chess', 'innovation'])
        self.client.force_login(self.creator)
        url = '/creator/admin/content/yaldasection/'
        self.assertContains(self.client.get(url), self.section.title)
        self.assertEqual(self.client.get(url + 'add/').status_code, 403)
        self.assertFalse(self.creator.has_perm('content.change_yaldavote'))
        self.assertFalse(self.creator.has_perm('content.view_yaldasignup'))
        self.assertTrue(self.manager.has_perm('content.view_yaldasignup'))
        self.assertFalse(self.manager.has_perm('content.change_yaldasection'))
        self.assertEqual(self.client.get(f'{url}{self.section.pk}/change/').status_code, 200)

    def test_login_returns_to_shared_work(self):
        make_user('viewer', 'student')
        work = '/quantum-yalda/golden/gallery/65ef80c3-c341-4321-9581-7df644204bbb/'
        for target, expected in [(work, work), ('/quantum-yalda/../creator/', '/student/')]:
            self.client.logout()
            response = self.client.post('/student/login/', {
                'username': 'viewer', 'password': PASSWORD, 'next': target,
            })
            self.assertEqual(response.url, expected)

    def test_media_follows_publication(self):
        with tempfile.TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            self.event.is_published = True
            self.event.yalda_mobile = picture()
            self.event.save()
            self.section.poster = picture()
            self.section.background = picture()
            self.section.save()
            winner = YaldaWinner.objects.create(section=self.section, rank=1, name='برگزیدهٔ تست', background=picture())
            entry = self.section.entries.create(user=make_user('author', 'student'), title='Private', image=picture())
            urls = [self.section.poster.url, self.section.background.url, winner.background.url, entry.image.url]
            for path in [*urls, self.event.yalda_mobile.url]:
                self.assertEqual(self.client.get(path).status_code, 200)
            page = self.client.get('/quantum-yalda/')
            self.assertContains(page, self.section.title)
            self.assertContains(page, self.event.yalda_mobile.url)
            self.assertContains(page, self.section.poster.url)
            self.assertContains(page, self.section.background.url)
            self.assertContains(page, winner.name)

            def withdraw_before_winners(execute, sql, params, many, context):
                if sql.startswith('SELECT') and YaldaWinner._meta.db_table in sql:
                    ProgramBlock.objects.filter(pk=self.event.pk).update(is_published=False)
                    YaldaWinner.objects.filter(pk=winner.pk).update(name='نتیجهٔ خصوصی')
                return execute(sql, params, many, context)

            with connection.execute_wrapper(withdraw_before_winners):
                changed = self.client.get('/quantum-yalda/')
            self.assertFalse(ProgramBlock.objects.get(pk=self.event.pk).is_published)
            self.assertNotContains(changed, 'نتیجهٔ خصوصی')
            winner.save(update_fields=['name'])
            self.event.save(update_fields=['is_published'])
            self.section.is_published = False
            self.section.save()
            for path in urls:
                self.assertEqual(self.client.get(path).status_code, 404)
            self.assertNotContains(self.client.get('/quantum-yalda/'), winner.name)
            self.event.is_published = False
            self.event.save()
            self.assertEqual(self.client.get(self.event.yalda_mobile.url).status_code, 404)

            event = ProgramBlock.objects.filter(pk=self.event.pk)
            section = YaldaSection.objects.filter(pk=self.section.pk)

            def withdraw_before_section_read(execute, sql, params, many, context):
                # After any standalone event check, but before reading the section (including joins).
                if sql.startswith('SELECT') and YaldaSection._meta.db_table in sql:
                    event.update(is_published=False)
                    section.update(is_published=True)
                return execute(sql, params, many, context)

            for path in ('/quantum-yalda/gallery/', '/quantum-yalda/golden/gallery/', *urls):
                with self.subTest(path=path):
                    section.update(is_published=False)
                    event.update(is_published=True)
                    with connection.execute_wrapper(withdraw_before_section_read):
                        response = self.client.get(path)
                    # Depending on which view raises the 404, ATOMIC_REQUESTS
                    # may roll the injected update back; response privacy is
                    # the invariant, not the transaction's final state.
                    self.assertEqual(response.status_code, 404)

            # An independently committed withdrawal still blocks every URL.
            section.update(is_published=True)
            event.update(is_published=False)
            for path in ('/quantum-yalda/gallery/', '/quantum-yalda/golden/gallery/', *urls):
                self.assertEqual(self.client.get(path).status_code, 404)
            self.assertFalse(self.manager.has_perm('content.change_yaldaentry'))
            self.assertFalse(self.manager.is_superuser)

            entry.is_visible = False
            entry.save(update_fields=['is_visible'])
            self.assertFalse(type(entry).objects.get(pk=entry.pk).is_visible)
            event.update(is_published=False)
            self.client.force_login(self.creator)
            self.assertEqual(self.client.get(entry.image.url).status_code, 404)
            event.update(is_published=True)
            self.assertEqual(self.client.get(entry.image.url).status_code, 200)
            self.client.force_login(self.manager)
            denied = self.client.get(entry.image.url)
            self.assertFalse(type(entry).objects.get(pk=entry.pk).is_visible)
            self.assertEqual(denied.wsgi_request.user.pk, self.manager.pk)
            self.assertFalse(denied.wsgi_request.user.has_perm('content.change_yaldaentry'))
            self.assertEqual(denied.resolver_match.url_name, 'yalda_image')
            self.assertEqual(denied.status_code, 404)

    def test_locked_sections_blur_and_block_server_posts(self):
        from content.models import YaldaEntry, YaldaSignup, YaldaVote
        from tests.helpers import make_student

        student = make_student('locked-student')
        golden = YaldaSection.objects.get(key='golden')
        golden.is_locked = True
        golden.lock_message = 'مهلت مسابقه تمام شده است'
        golden.save()

        chess = YaldaSection.objects.get(key='chess')
        chess.is_locked = True
        chess.lock_message = 'ثبت‌نام شطرنج بسته شد'
        chess.save()

        self.client.force_login(student)
        page = self.client.get('/quantum-yalda/')
        self.assertContains(page, 'section-locked-blur')
        self.assertContains(page, 'section-locked-overlay')
        self.assertContains(page, 'مهلت مسابقه تمام شده است')
        self.assertNotContains(page, 'action="/quantum-yalda/golden/upload/"')

        # Direct crafted POST to upload must return 403 and create no entry.
        resp_upload = self.client.post('/quantum-yalda/golden/upload/', {'title': 'hack'})
        self.assertEqual(resp_upload.status_code, 403)
        self.assertEqual(YaldaEntry.objects.filter(section=golden, user=student).count(), 0)

        # Locked Opto-Mouse Maze GET hides form, direct POST returns 403 and creates no signup.
        chess_page = self.client.get('/quantum-yalda/opto-mouse-maze/')
        self.assertContains(chess_page, 'ثبت‌نام شطرنج بسته شد')
        self.assertNotContains(chess_page, 'action="/quantum-yalda/opto-mouse-maze/"')
        resp_chess = self.client.post('/quantum-yalda/opto-mouse-maze/', {})
        self.assertEqual(resp_chess.status_code, 403)
        self.assertEqual(YaldaSignup.objects.filter(user=student).count(), 0)

        # Existing visible entry cannot be voted on when section is locked.
        entry = YaldaEntry.objects.create(section=golden, user=student, title='existing')
        resp_vote = self.client.post(f'/quantum-yalda/golden/{entry.pk}/vote/')
        self.assertEqual(resp_vote.status_code, 403)
        self.assertEqual(YaldaVote.objects.filter(entry=entry).count(), 0)

        # ProgramBlock day1 lock renders blur overlay on home page.
        day1 = ProgramBlock.objects.get(slot='day1')
        day1.is_published = True
        day1.is_locked = True
        day1.lock_message = 'برنامه روز اول غیرفعال شد'
        day1.save()
        home = self.client.get('/')
        self.assertContains(home, 'section-locked-blur')
        self.assertContains(home, 'برنامه روز اول غیرفعال شد')

    def test_opto_maze_page_and_score_leaderboard_api(self):
        from content.models import OptoMazeScore
        from tests.helpers import make_student

        student = make_student('maze-player')
        legacy_redir = self.client.get('/quantum-yalda/chess/')
        self.assertRedirects(legacy_redir, '/quantum-yalda/opto-mouse-maze/', fetch_redirect_response=False)
        page = self.client.get('/quantum-yalda/opto-mouse-maze/')
        self.assertContains(page, 'opto-maze-root')
        self.assertContains(page, '/assets/img/game_mous.png')
        self.assertContains(page, '/assets/img/game_operator_stylized.png')
        self.assertContains(page, 'id="opto-live-cam"')
        self.assertContains(page, '/assets/js/vendor/three.min.js')
        self.assertContains(page, 'id="opto-mouse-state"')
        self.assertContains(page, 'id="hud-heat-meter"')
        self.assertIn('csrftoken', page.cookies)

        # Unauthenticated score submission is rejected.
        anon_resp = self.client.post(
            '/quantum-yalda/opto-mouse-maze/score/',
            data='{"level":1,"time_ms":5000,"pulses":8,"deaths":0}',
            content_type='application/json',
        )
        self.assertEqual(anon_resp.status_code, 302)

        from unittest.mock import patch

        self.client.force_login(student)
        with patch('content.yalda.time.time', return_value=1000.0):
            start_resp = self.client.post(
                '/quantum-yalda/opto-mouse-maze/start/',
                data='{"level":1}',
                content_type='application/json',
            )
            self.assertEqual(start_resp.status_code, 200)
            run_token = start_resp.json()['run_token']

        with patch('content.yalda.time.time', return_value=1005.0):
            pts = [
                (1.5, 1.5), (1.5, 2.5), (1.5, 3.5), (2.5, 3.5), (3.5, 3.5),
                (4.5, 3.5), (5.5, 3.5), (5.5, 4.5), (5.5, 5.5), (6.5, 5.5),
                (7.5, 5.5), (8.5, 5.5), (9.5, 5.5), (10.5, 5.5), (11.5, 5.5),
                (12.5, 5.5), (13.5, 5.5), (14.5, 5.5), (14.5, 6.5), (14.5, 7.5), (14.5, 8.5),
            ]
            l1_frames = [
                {'t': round(5.0 * i / (len(pts) - 1), 2), 'x': pt[0], 'y': pt[1], 'a': 0.0}
                for i, pt in enumerate(pts)
            ]
            ok_resp = self.client.post(
                '/quantum-yalda/opto-mouse-maze/score/',
                data=json.dumps({
                    'level': 1,
                    'run_token': run_token,
                    'time_ms': 5000,
                    'pulses': 8,
                    'laser_hits': 0,
                    'detector_burns': 0,
                    'overheats': 0,
                    'elements_used': 0,
                    'replay_data': {'frames': l1_frames, 'optics': [{'t': 0, 'placed': []}]},
                }),
                content_type='application/json',
            )
        self.assertEqual(ok_resp.status_code, 200)
        payload = ok_resp.json()
        self.assertTrue(payload['ok'])
        self.assertTrue(payload['is_official'])
        self.assertGreater(payload['total_score'], 1000)
        self.assertEqual(len(payload['top3']), 1)
        self.assertIn('1', payload['per_level'])
        self.assertEqual(OptoMazeScore.objects.get(user=student).max_level, 1)
        self.assertEqual(payload['level_scores'].get('1'), payload['level_score'])

        board_resp = self.client.get('/quantum-yalda/opto-mouse-maze/leaderboard/')
        self.assertEqual(board_resp.status_code, 200)
        self.assertEqual(board_resp.json()['top3'][0]['total_score'], payload['total_score'])

        # Locked section rejects score API on server with 403.
        chess = YaldaSection.objects.get(key='chess')
        chess.is_locked = True
        chess.save()
        locked_resp = self.client.post(
            '/quantum-yalda/opto-mouse-maze/score/',
            data='{"level":2,"time_ms":6000,"pulses":10,"deaths":0}',
            content_type='application/json',
        )
        self.assertEqual(locked_resp.status_code, 403)
