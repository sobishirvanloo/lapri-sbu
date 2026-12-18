"""Image editing is available at every participant photo upload entry point."""
from types import SimpleNamespace
from django.template.loader import render_to_string
from django.test import TestCase
from tests.helpers import make_student


class ImageEditorIntegrationTests(TestCase):
    def test_profile_image_input_is_editable_before_upload(self):
        self.client.force_login(make_student('editor_profile'))
        response = self.client.get('/profile/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-image-editor="square"')
        self.assertContains(response, 'data-image-max-bytes="2097152"')
        self.assertContains(response, 'image_editor.js')
        self.assertContains(response, 'image_editor.css')

    def test_yalda_photo_input_is_editable_before_upload(self):
        field = SimpleNamespace(kind='file', input_id='image-field', input_name='image', required=True, label='عکس', placeholder='', help_text='')
        section = SimpleNamespace(key='golden', input_version=1, rendered_fields=[field], has_custom_fields=False)
        markup = render_to_string('content/yalda_inputs.html', {'section': section})
        self.assertIn('data-image-editor="free"', markup)
        self.assertIn('data-image-max-bytes="4194304"', markup)
        self.client.force_login(make_student('editor_yalda'))
        page = self.client.get('/quantum-yalda/')
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'image_editor.js')
        self.assertContains(page, 'image_editor.css')
