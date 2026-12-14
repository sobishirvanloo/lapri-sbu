from importlib import import_module
from types import SimpleNamespace

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase

from accounts.models import User
from accounts.registration import SignupForm


class PhoneAliasTests(TestCase):
    def test_backfill_preserves_overlapping_legacy_logins(self):
        names = ['۰۹۱۲-۰۰۰-۰۰۰۱', '+٩٨ (٩١٢) ٠٠٠ ٠٠٠١', '0098-9120000001']
        dotted = '۰۹۱۲.۰۰۰.۰۰۰۲'
        User.objects.bulk_create([User(username=name) for name in [*names, dotted]])
        migration = import_module('accounts.migrations.0008_user_phone')
        migration.backfill_username_phones(apps, SimpleNamespace(connection=connection))
        self.assertEqual(User.objects.get(username=dotted).username_phone, '09120000002')
        self.assertIn('phone', SignupForm([User.Roles.STUDENT], {'phone': '09120000002'}).errors)
        for name in names:
            user = User.objects.get(username=name)
            self.assertIsNone(user.phone)
            self.assertEqual(user.username_phone, '09120000001')
            user.save()
        form = SignupForm([User.Roles.STUDENT], {'phone': '09120000001'})
        self.assertIn('phone', form.errors)

    def test_username_changes_and_phone_claims_check_both_directions(self):
        user = User.objects.create(username='۰۹۱۲-۰۰۰-۰۰۰۱')
        with self.assertRaises(ValidationError):
            User.objects.create(username='other', phone='09120000001')
        with self.assertRaises(ValidationError):
            User.objects.create(username='+989120000001')
        user.username = '12345'
        user.save(update_fields=['username'])
        User.objects.create(username='other', phone='09120000001')
        user.username = '٠٩١٢-٠٠٠-٠٠٠١'
        with self.assertRaises(ValidationError) as error:
            user.full_clean()
        self.assertIn('username', error.exception.message_dict)
        with self.assertRaises(ValidationError):
            user.save(update_fields=['username'])