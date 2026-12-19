from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.messages import get_messages
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.template.loader import render_to_string
from django.test import Client, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import User
from content import yalda
from content.models import ProgramBlock, YaldaSection
from content.yalda_models import YaldaEntry, YaldaField, YaldaSignup
from tests.test_yalda_actions import url
from tests.test_yalda_cms import picture


class YaldaFieldTests(TestCase):
    def setUp(self):
        self.golden = YaldaSection.objects.get(key='golden')
        self.chess = YaldaSection.objects.get(key='chess')

    def test_seeded_controls(self):
        photos = ['author', 'organization', 'title', 'description', 'image']
        chess = ['name', 'university', 'contact', 'level']
        for key, expected in [('golden', photos), ('yalda', photos), ('chess', chess), ('innovation', [])]:
            rows = YaldaField.objects.filter(section__key=key, enabled=True)
            self.assertEqual(list(rows.values_list('key', flat=True)), expected)
            self.assertEqual(list(rows.filter(required=True).values_list('key', flat=True)),
                             ['title', 'image'] if key in ('golden', 'yalda') else expected)

    def test_core_cannot_be_deleted_reassigned_or_made_unsafe(self):
        fields = YaldaField.objects.filter(section=self.golden)
        for key, attr, value in [('title', 'enabled', False), ('image', 'required', False),
                                 ('author', 'required', True), ('organization', 'section', self.chess),
                                 ('description', 'key', 'contact'), ('organization', 'kind', 'number')]:
            field = fields.get(key=key)
            setattr(field, attr, value)
            with self.subTest(key=key, attr=attr), self.assertRaises(ValidationError):
                field.save()
        with self.assertRaises(ValidationError), transaction.atomic():
            fields.delete()
        self.assertEqual(fields.count(), 5)

    def test_custom_keys_are_generated_once_and_choices_are_checked(self):
        for kwargs in [{'key': 'title'}, {'key': 'user'}, {'kind': 'file'}, {'kind': 'html'},
                       {'kind': 'select'}, {'kind': 'select', 'choices': 'A\n A '},
                       {'kind': 'select', 'choices': 'A\n\nB'}, {'choices': 'unexpected'}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValidationError):
                YaldaField.objects.create(section=self.golden, label='Test', **kwargs)
        with self.assertRaises(ValidationError):
            YaldaField.objects.create(section=YaldaSection.objects.get(key='innovation'), label='Test')
        item = YaldaField.objects.create(section=self.golden, label='Test', kind='select', choices=' A\r\nB ')
        key = item.key
        self.assertTrue(key.startswith('extra_'))
        item.label = 'Revised'
        item.save()
        self.assertEqual(item.key, key)
        item.key = 'organization'
        with self.assertRaises(ValidationError):
            item.save()
        item.refresh_from_db()
        item.delete()
        self.assertNotEqual(YaldaField.objects.create(section=self.golden, label='Revised').key, key)


class AnswerTests(TestCase):
    def test_private_snapshot_summary_is_plain_text_not_model_repr(self):
        for model in (YaldaEntry, YaldaSignup):
            self.assertTrue(hasattr(model, 'answers'))
            self.assertFalse(model._meta.get_field('answers').editable)
            obj = model(answers={'extra_example': {'kind': 'text', 'label': 'Original', 'value': '<secret>'}})
            self.assertEqual(obj.answer_summary, 'Original: <secret>')
            self.assertFalse(hasattr(obj.answer_summary, '__html__'))
            self.assertNotIn('secret', str(obj))


class PublicInputsTests(TestCase):
    def setUp(self):
        self.enterContext(override_settings(MEDIA_ROOT=self.enterContext(TemporaryDirectory())))
        ProgramBlock.objects.filter(slot='yalda').update(is_published=True)
        YaldaSection.objects.update(is_published=True, submissions_open=True)
        self.golden = YaldaSection.objects.get(key='golden')
        self.chess = YaldaSection.objects.get(key='chess')
        self.user = User.objects.create_user('viewer', first_name='Player')
        self.client.force_login(self.user)

    def upload(self, **data):
        return self.client.post(url('upload', 'golden'), {'image': picture(), 'title': 'Light', **data})

    def test_hidden_and_unknown_inputs_are_not_bound(self):
        self.golden.form_fields.filter(key__in=['organization', 'author']).update(enabled=False)
        self.golden.form_fields.filter(key='description').update(required=True)
        hidden = self.golden.form_fields.create(label='Old', required=True, enabled=False)
        other = self.chess.form_fields.create(label='Other')
        self.upload()
        self.assertFalse(YaldaEntry.objects.exists())
        self.upload(description='Public', organization='private', answers='forged', user='other', author='other',
                    **{hidden.key: 'private', other.key: 'private'})
        entry = YaldaEntry.objects.get()
        self.assertEqual((entry.organization, entry.answers, entry.display_name), ('', {}, 'Player'))
        self.assertNotContains(Client().get(url('gallery')), 'private')

    def test_photo_snapshot_remains_private_and_keeps_original_label(self):
        field = self.golden.form_fields.create(label='Original', required=True)
        response = self.upload()
        self.assertFalse(YaldaEntry.objects.exists())
        self.assertIn('Original', str(list(get_messages(response.wsgi_request))))
        self.upload(**{field.key: 'private note'})
        field.label = 'Edited'
        field.enabled = False
        field.save()
        field.delete()
        entry = YaldaEntry.objects.get()
        self.assertEqual(entry.answers[field.key], {'label': 'Original', 'kind': 'text', 'value': 'private note'})
        entry.moderation_status = YaldaEntry.Moderation.APPROVED
        entry.save(update_fields=['moderation_status'])
        for client in (self.client, Client()):
            for path in (url('gallery'), url('work', 'golden', entry.pk), reverse('content:yalda')):
                self.assertNotContains(client.get(path), 'private note')

    def test_chess_optional_hidden_and_default_validation(self):
        fields = self.chess.form_fields
        fields.filter(key='contact').update(required=False)
        fields.filter(key__in=['name', 'university', 'level']).update(enabled=False)
        self.client.post(url('chess'), {'contact': 'not an email'})
        self.assertFalse(YaldaSignup.objects.exists())
        self.client.post(url('chess'), {'name': 'No', 'level': 'advanced', 'university': 'No'})
        signup = YaldaSignup.objects.get()
        self.assertEqual((signup.contact, signup.name, signup.university, signup.level), ('', '', '', ''))
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Player')

    def test_strict_custom_validation_no_private_values_in_feedback_or_repeat_signup(self):
        fields = self.chess.form_fields
        notes = fields.create(label='Notes', kind='multiline', required=True)
        count = fields.create(label='Count', kind='number', required=True)
        group = fields.create(label='Group', kind='select', choices='A\nB', required=True)
        check = fields.create(label='Confirm', kind='checkbox', required=True)
        data = {'name': 'A', 'university': 'B', 'contact': 'a@example.org', 'level': 'beginner',
                notes.key: 'private\ntext', count.key: '3.5', group.key: 'A', check.key: 'on'}
        for key, value in [(notes.key, '  '), (count.key, 'NaN'), (group.key, 'private'), (check.key, 'false'),
                           (check.key, ''), ('level', 'private'), (notes.key, 'a' * 5000)]:
            with self.subTest(key=key):
                response = self.client.post(url('chess'), {**data, key: value}, follow=True)
                self.assertFalse(YaldaSignup.objects.exists())
                self.assertNotContains(response, 'private')
        self.client.post(url('chess'), data)
        self.client.post(url('chess'), {**data, group.key: 'B'})
        signup = YaldaSignup.objects.get()
        self.assertEqual({k: a['value'] for k, a in signup.answers.items()},
                         {notes.key: 'private\ntext', count.key: '3.5', group.key: 'A', check.key: True})
        self.assertNotContains(self.client.get(url('chess')), 'private')

    def test_changed_schema_while_processing_image_is_rechecked(self):
        lock = yalda._lock_with_actor

        def changed(user, section, *, allow_superuser=False):
            section.form_fields.create(label='New question', required=True)
            return lock(user, section, allow_superuser=allow_superuser)

        with patch.object(yalda, '_lock_with_actor', changed):
            response = self.upload()
        self.assertFalse(YaldaEntry.objects.exists())
        self.assertIn('تغییر', str(list(get_messages(response.wsgi_request))))

    def test_ordered_inputs_markup_stale_version_and_query_bound(self):
        field = self.golden.form_fields.create(label='New <x>', placeholder='sample', help_text='Hint', order=1)
        self.golden.form_fields.filter(key='description').update(enabled=False)
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(reverse('content:yalda'))
        self.assertEqual(sum('content_yaldafield' in q['sql'] for q in queries), 1)
        section = next(s for s in response.context['sections'] if s.key == 'golden')
        html = render_to_string('content/yalda_inputs.html', {'section': section, 'can_participate': True},
                                request=response.wsgi_request)
        self.assertLess(html.index('New &lt;x&gt;'), html.index('golden-author-input'))
        for expected in ['value="Player"', 'readonly', 'placeholder="sample"', 'Hint', 'رمز عبور', 'محرمانه',
                         'مدیریت شرکت‌کنندگان', 'golden-upload-preview', 'golden-upload-placeholder',
                         'golden-file-input', 'golden-title-input', 'golden-org-input', section.input_version]:
            self.assertIn(expected, html)
        self.assertNotIn('golden-desc-input', html)
        field.label = 'Replacement question'
        field.save()
        response = self.upload(input_version=section.input_version, **{field.key: 'previous answer'})
        self.assertFalse(YaldaEntry.objects.exists())
        self.assertIn('تغییر', str(list(get_messages(response.wsgi_request))))
