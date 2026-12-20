"""Published document pages render in a full-viewport viewer with a safe download."""
import tempfile
from io import BytesIO
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User
from content.models import Page
from tests.helpers import make_staff_admin, seed


PDF_DATA = b'%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n'


class PageDocumentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.creator = make_staff_admin('document-editor', User.Roles.CREATOR_ADMIN, 'creator_admins')
        cls.student_manager = make_staff_admin('document-student', User.Roles.STUDENT_ADMIN, 'student_admins')

    def test_creator_uploads_pdf_page_to_more_menu_with_inline_view_and_download(self):
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            self.client.force_login(self.creator)
            add_url = reverse('creator_admin:content_page_add')
            self.assertContains(self.client.get(add_url), 'name="document"')
            response = self.client.post(add_url, {
                'slug': 'documents', 'title': 'اسناد همایش', 'nav_label': 'فایل‌های همایش',
                'body': '<p>متن جایگزین</p>', 'document': SimpleUploadedFile('guide.pdf', PDF_DATA, content_type='application/pdf'),
                'order': 1, 'show_in_nav': 'on', 'is_published': 'on', '_save': '1',
            })
            self.assertEqual(response.status_code, 302)
            page = Page.objects.get(slug='documents')
            self.client.logout()
            home = self.client.get('/')
            self.assertIn(page, home.context['nav_pages'])
            self.assertNotIn(page, home.context['people_pages'])
            self.assertContains(home, 'target="_blank" rel="noopener" href="/p/documents/">فایل‌های همایش</a>')
            viewer = self.client.get(page.get_absolute_url())
            self.assertContains(viewer, 'id="pdf-reader-app"')
            self.assertContains(viewer, '/assets/js/vendor/pdfjs/pdf.min.js')
            self.assertContains(viewer, '/assets/js/pdf_reader.js')
            self.assertContains(viewer, 'class="document-frame"')
            self.assertContains(viewer, 'height:100dvh')
            self.assertContains(viewer, 'src="/p/documents/file/"')
            self.assertContains(viewer, 'href="/p/documents/download/"')
            self.assertNotContains(viewer, 'متن جایگزین')
            inline = self.client.get(reverse('content:page_file', args=[page.slug]))
            self.assertEqual(inline.status_code, 200)
            self.assertEqual(inline['Content-Type'], 'application/pdf')
            self.assertEqual(inline['X-Frame-Options'], 'SAMEORIGIN')
            self.assertTrue(inline['Content-Disposition'].startswith('inline;'))
            self.assertEqual(b''.join(inline.streaming_content), PDF_DATA)
            download = self.client.get(reverse('content:page_download', args=[page.slug]))
            self.assertTrue(download['Content-Disposition'].startswith('attachment;'))
            self.assertEqual(b''.join(download.streaming_content), PDF_DATA)
            self.assertEqual(self.client.get(page.document.url).status_code, 404)

    def test_unpublish_or_remove_file_revokes_all_document_routes(self):
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            page = Page.objects.create(slug='private-guide', title='راهنمای خصوصی',
                                       document=SimpleUploadedFile('guide.pdf', PDF_DATA))
            viewer = page.get_absolute_url()
            file_url = reverse('content:page_file', args=[page.slug])
            download_url = reverse('content:page_download', args=[page.slug])
            page.is_published = False
            page.save()
            for url in (viewer, file_url, download_url, page.document.url):
                self.assertEqual(self.client.get(url).status_code, 404)
            self.assertNotContains(self.client.get('/'), 'راهنمای خصوصی')
            page.is_published = True
            page.document = ''
            page.save()
            self.assertEqual(self.client.get(viewer).status_code, 200)
            self.assertEqual(self.client.get(file_url).status_code, 404)
            self.assertEqual(self.client.get(download_url).status_code, 404)

    def test_pdf_and_safe_images_only_not_html_or_spoofed_files(self):
        self.client.force_login(self.creator)
        url = reverse('creator_admin:content_page_add')
        for filename, content in (('attack.html', b'<script>alert(1)</script>'),
                                  ('spoof.pdf', b'<html>not a pdf</html>'),
                                  ('fake.png', b'not an image')):
            with self.subTest(filename=filename):
                response = self.client.post(url, {
                    'slug': 'unsafe', 'title': 'ناامن', 'document': SimpleUploadedFile(filename, content),
                    'is_published': 'on', '_save': '1',
                })
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'errorlist')
                self.assertFalse(Page.objects.filter(slug='unsafe').exists())
        buf = BytesIO()
        Image.new('RGB', (16, 16)).save(buf, 'PNG')
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            page = Page.objects.create(slug='poster-file', title='پوستر',
                                       document=SimpleUploadedFile('poster.png', buf.getvalue()))
            inline = self.client.get(reverse('content:page_file', args=[page.slug]))
            self.assertEqual(inline['Content-Type'], 'image/png')
            img_viewer = self.client.get(page.get_absolute_url())
            self.assertEqual(img_viewer.status_code, 200)
            self.assertNotContains(img_viewer, 'id="pdf-reader-app"')
            self.assertNotContains(img_viewer, 'pdf.min.js')

    def test_nav_visibility_is_independent_of_published_document(self):
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            page = Page.objects.create(slug='committee', title='فایل کمیته',
                                       show_in_nav=True, document=SimpleUploadedFile('committee.pdf', PDF_DATA))
            home = self.client.get('/')
            self.assertIn(page, home.context['nav_pages'])
            self.assertNotIn(page, home.context['people_pages'])
            page.show_in_nav = False
            page.save()
            self.assertNotContains(self.client.get('/'), 'href="/p/committee/"')
            self.assertEqual(self.client.get(page.get_absolute_url()).status_code, 200)

    def test_caddy_does_not_override_sameorigin_for_inline_documents(self):
        """The reverse proxy must not turn a viewable PDF into a blocked iframe."""
        caddyfile = (Path(__file__).resolve().parents[2] / 'Caddyfile').read_text()
        self.assertIn('?X-Frame-Options "DENY"', caddyfile)
        self.assertNotIn('\n\t\tX-Frame-Options "DENY"', caddyfile)
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            page = Page.objects.create(slug='proxy-check', title='فایل',
                                       document=SimpleUploadedFile('check.pdf', PDF_DATA))
            self.assertEqual(self.client.get(reverse('content:page_file', args=[page.slug]))['X-Frame-Options'],
                             'SAMEORIGIN')
            self.assertEqual(self.client.get(page.get_absolute_url())['X-Frame-Options'], 'DENY')

    def test_participant_manager_cannot_upload_page_document(self):
        self.client.force_login(self.student_manager)
        self.assertNotEqual(self.client.get(reverse('creator_admin:content_page_add')).status_code, 200)
