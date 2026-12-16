"""Exercise scripts/install.sh with a stubbed Docker, without a real stack."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]

DOCKER = r'''#!/bin/bash
printf '%s\n' "$*" >> calls
case "$*" in
  'compose version') exit 0;;
  'info') exit 0;;
  'volume inspect '*) exit "${VOLUME_EXISTS:-1}";;
  'compose config -q') exit "${CONFIG_EXIT:-0}";;
  'compose up -d --build'|'compose up -d') exit "${UP_EXIT:-0}";;
  'compose exec -T conference python -c '*) exit 0;;
  'compose exec -T conference python manage.py create_admin '*)
    cat > admin_stdin
    exit "${ADMIN_EXIT:-0}";;
  'compose logs '*) printf 'log line\n'; exit 0;;
  'compose ps'*) exit 0;;
esac
exit 0
'''

ENV_EXAMPLE = '''DOMAIN=sbu-lapri.ir
ACME_CA=https://acme-v02.api.letsencrypt.org/directory
ACME_EMAIL=
TLS_ISSUER=acme
DB_NAME=mysite
DB_USER=mysite
DB_PASSWORD=__GENERATE__
DB_ROOT_PASSWORD=__GENERATE__
CONF_DB_NAME=conference
CONF_DB_USER=conference
CONF_DB_PASSWORD=__GENERATE__
CONF_SECRET_KEY=__GENERATE__
CONF_DEBUG=0
CONF_SMTP_HOST=
'''


class InstallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=SCRIPTS.parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ('scripts', 'sites', '.venv'):
            (self.root / name).mkdir()
        shutil.copy2(SCRIPTS / 'install.sh', self.root / 'scripts')
        (self.root / '.env.example').write_text(ENV_EXAMPLE)
        (self.root / '.gitignore').write_text('.env\n')
        for tool, body in (
            ('docker', DOCKER),
            ('ss', '#!/bin/bash\nexit 1\n'),
            ('netstat', '#!/bin/bash\nexit 1\n'),
            ('sleep', '#!/bin/bash\nexit 0\n'),
            ('curl', '#!/bin/bash\nexit 1\n'),
            ('getent', '#!/bin/bash\nprintf \'203.0.113.7  STREAM example.test\\n\'\n'),
        ):
            path = self.root / tool
            path.write_text(body)
            path.chmod(0o700)
        (self.root / 'calls').touch()
        self.env = {
            'PATH': f'{self.root}:/usr/bin:/bin',
            'DOCKER_HOST': f'unix://{self.root}/no-real-docker.sock',
        }

    def run_install(self, *args, stdin='', timeout=60, **env):
        return subprocess.run(
            ['bash', 'scripts/install.sh', *args], cwd=self.root, input=stdin,
            capture_output=True, text=True, timeout=timeout, check=False,
            env={**self.env, **env},
        )

    def calls(self):
        return (self.root / 'calls').read_text()

    def test_fresh_install_writes_private_env_and_creates_superadmin(self):
        result = self.run_install(
            '--yes', '--domain', 'https://Example.test/', '--admin-user', 'root',
            '--admin-email', 'root@example.test', '--password-stdin',
            stdin='S3cure-Installer-Pass\n', VOLUME_EXISTS='1', UP_EXIT='0',
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        config = (self.root / '.env').read_text()
        self.assertIn('DOMAIN=example.test\n', config)
        self.assertIn('CONF_DB_NAME=conference\n', config)
        self.assertIn('CONF_DB_USER=conference\n', config)
        self.assertNotIn('__GENERATE__', config)
        self.assertEqual((self.root / '.env').stat().st_mode & 0o777, 0o600)
        calls = self.calls()
        self.assertIn('compose up -d --build', calls)
        self.assertIn('create_admin --username root --role superadmin '
                      '--email root@example.test --password-stdin', calls)
        # The password travels on stdin, never in argv.
        self.assertNotIn('S3cure-Installer-Pass', calls)
        self.assertEqual((self.root / 'admin_stdin').read_text(), 'S3cure-Installer-Pass\n')
        self.assertEqual(list(self.root.glob('.env.tmp.*')), [])

    def test_refuses_when_env_exists(self):
        (self.root / '.env').write_text('DOMAIN=old.test\n')
        result = self.run_install('--yes', '--domain', 'new.test', '--admin-user', 'root',
                                  '--password-stdin', stdin='S3cure-Installer-Pass\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.root / '.env').read_text(), 'DOMAIN=old.test\n')
        self.assertNotIn('compose up', self.calls())

    def test_refuses_when_volumes_exist(self):
        result = self.run_install('--yes', '--domain', 'new.test', '--admin-user', 'root',
                                  '--password-stdin', stdin='S3cure-Installer-Pass\n',
                                  VOLUME_EXISTS='0')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / '.env').exists())
        self.assertIn('sbu_lapri_db_data', result.stderr)
        self.assertNotIn('compose up', self.calls())

    def test_rejects_invalid_domain_before_writing_env(self):
        result = self.run_install('--yes', '--domain', 'not a domain', '--admin-user', 'root',
                                  '--password-stdin', stdin='S3cure-Installer-Pass\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / '.env').exists())
        self.assertNotIn('compose up', self.calls())

    def test_interactive_prompts_build_the_same_configuration(self):
        answers = '\n'.join([
            'conference.example.test', '', '1', '', 'conference', 'conference', '',
            'root', 'root@example.test', 'S3cure-Installer-Pass', 'S3cure-Installer-Pass', '',
            'y',
        ]) + '\n'
        result = self.run_install(stdin=answers)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        config = (self.root / '.env').read_text()
        self.assertIn('DOMAIN=conference.example.test\n', config)
        self.assertIn('TLS_ISSUER=acme\n', config)
        self.assertIn('ACME_EMAIL=\n', config)
        self.assertIn('create_admin --username root --role superadmin', self.calls())

    def test_manual_database_password_is_accepted(self):
        answers = '\n'.join([
            'example.test', '', '1', '', 'confdb', 'confuser', 'Manual-Db-Pass.12345',
            'root', '', 'S3cure-Installer-Pass', 'S3cure-Installer-Pass', '', 'y',
        ]) + '\n'
        result = self.run_install(stdin=answers)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        config = (self.root / '.env').read_text()
        self.assertIn('CONF_DB_NAME=confdb\n', config)
        self.assertIn('CONF_DB_USER=confuser\n', config)
        self.assertIn('CONF_DB_PASSWORD=Manual-Db-Pass.12345\n', config)

    def test_interactive_smtp_configuration_is_written(self):
        answers = '\n'.join([
            'example.test', '', '1', '', 'conference', 'conference', '',
            'root', '', 'S3cure-Installer-Pass', 'S3cure-Installer-Pass',
            'y', 'smtp.example.test', '465', 'mailer', 'smtp-secret', 'noreply@example.test',
            'y', 'y',
        ]) + '\n'
        result = self.run_install(stdin=answers)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        config = (self.root / '.env').read_text()
        self.assertIn('CONF_SMTP_HOST=smtp.example.test\n', config)
        self.assertIn('CONF_SMTP_PORT=465\n', config)
        self.assertIn('CONF_SMTP_USER=mailer\n', config)
        self.assertIn('CONF_SMTP_PASSWORD=smtp-secret\n', config)
        self.assertIn('CONF_SMTP_USE_SSL=1\n', config)
        self.assertIn('CONF_SMTP_USE_TLS=0\n', config)
        self.assertIn('CONF_DEFAULT_FROM_EMAIL=noreply@example.test\n', config)

    def test_interactive_eof_fails_instead_of_looping(self):
        result = self.run_install(stdin='example.test\n', timeout=15)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('ورودی پایان یافت', result.stderr + result.stdout)
        self.assertFalse((self.root / '.env').exists())

    def test_rejects_reserved_main_database_name(self):
        result = self.run_install('--yes', '--domain', 'example.test', '--admin-user', 'root',
                                  '--password-stdin', '--db-name', 'mysite',
                                  stdin='S3cure-Installer-Pass\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / '.env').exists())

    def test_invalid_compose_config_removes_env_for_retry(self):
        result = self.run_install('--yes', '--domain', 'example.test', '--admin-user', 'root',
                                  '--password-stdin', stdin='S3cure-Installer-Pass\n',
                                  CONFIG_EXIT='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / '.env').exists())
        self.assertEqual(list(self.root.glob('.env.tmp.*')), [])

    def test_failed_bring_up_keeps_env_for_retry(self):
        result = self.run_install('--yes', '--domain', 'example.test', '--admin-user', 'root',
                                  '--password-stdin', stdin='S3cure-Installer-Pass\n',
                                  UP_EXIT='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue((self.root / '.env').exists())
        self.assertIn('docker compose up -d --build', result.stderr)


if __name__ == '__main__':
    unittest.main()
