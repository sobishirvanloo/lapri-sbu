"""Exercise the shell scripts in disposable directories, without Docker or a live site."""
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]

# Only record command arguments from the isolated, synthetic configuration.
DOCKER = '''#!/bin/bash
printf '%s\\n' "$*" >> calls
case "$*" in
  'compose ps -q db') printf 'testdb\\n';;
  'compose ps --services --status running') printf 'conference\\ncaddy\\ndb\\n';;
  'compose port '*) exit 1;;
  'compose exec -T db bash '*)
    read -r sql
    case "$sql" in
      *SCHEMATA*) printf 'main\\tutf8mb4\\nconf\\tutf8mb4\\n';;
      *) case "$*" in
        *CONF_DB_USER*) printf 'conf\\n';;
        *MYSQL_USER*) printf 'main\\n';;
        *) printf 'main\\nconf\\n';;
      esac;;
    esac;;
  'compose exec -T db sh '*mysqldump*) printf 'USE main;\\nUSE conf;\\n';;
  'compose exec -T caddy caddy reload '*) exit "${RELOAD_EXIT:-0}";;
  'inspect '*) printf 'healthy\\n';;
  'volume ls '*) printf 'sbu_lapri_db_data\\nsbu_lapri_caddy_data\\nsbu_lapri_media_data\\n';;
  'run '*'/data:ro'*'tar czf '*)
    for arg in "$@"; do
      case "$arg" in *:/backup) dest="${arg%:/backup}";; esac
    done
    case "$*" in *caddy_data*) file=caddy_data;; *) file=media_data;; esac
    tar czf "$dest/$file.tar.gz" -T /dev/null;;
  'run '*'/data:ro'*)
    if [[ "$*" == *"${OCCUPIED:-db_data}"* ]]; then printf 'data\\n'; fi
    exit "${PROBE_EXIT:-0}";;
esac
'''


class OperationsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=SCRIPTS.parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ('scripts', 'sites', '.venv'):
            (self.root / name).mkdir()
        for script in SCRIPTS.glob('*.sh'):
            shutil.copy2(script, self.root / 'scripts')
        (self.root / '.env').write_text('DOMAIN=example.test\nDB_NAME=main\nCONF_DB_NAME=conf\nDB_USER=x\nCONF_DB_USER=y\n')
        (self.root / '.gitignore').write_text('.env\n')
        (self.root / 'docker').write_text(DOCKER)
        (self.root / 'docker').chmod(0o700)
        (self.root / 'calls').touch()
        self.env = {
            'PATH': f'{self.root}:/usr/bin:/bin',
            'SKIP_HTTPS': '1',
            'GIT_CEILING_DIRECTORIES': str(SCRIPTS.parent),
            'DOCKER_HOST': f'unix://{self.root}/no-real-docker.sock',
        }

    def test_homepage_check_accepts_custom_title_and_waits_for_app(self):
        curl = self.root / 'curl'
        curl.write_text('''#!/bin/bash
case "${!#}" in
  http://example.test/) printf '308';;
  https://example.test/) printf '<!DOCTYPE html><title>home</title>';;
  https://conference.example.test/)
    if [[ ! -f ready ]]; then touch ready; exit 22; fi
    printf '<!DOCTYPE html><title>ویرایش شده</title><a href="/reviewer/login/">ورود داوران</a>';;
  */admin/) printf '404';;
  *) printf '200';;
esac
''')
        curl.chmod(0o700)
        sleep = self.root / 'sleep'
        sleep.write_text('#!/bin/bash\nexit 0\n')
        sleep.chmod(0o700)
        result = self.script('check', SKIP_HTTPS='0')
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_init_env_does_not_publish_a_partial_configuration_on_failure(self):
        (self.root / '.env').unlink()
        (self.root / '.env.example').write_text('DB_PASSWORD=__GENERATE__\n')
        generator = self.root / 'openssl'
        generator.write_text('#!/bin/bash\nexit 1\n')
        generator.chmod(0o700)
        self.assertNotEqual(self.script('init-env').returncode, 0)
        self.assertFalse((self.root / '.env').exists())

    def test_init_env_generates_private_config_once(self):
        config = self.root / '.env'
        config.unlink()
        keys = ['DB_PASSWORD', 'DB_ROOT_PASSWORD', 'CONF_DB_PASSWORD', 'CONF_SECRET_KEY']
        (self.root / '.env.example').write_text(''.join(f'{key}=__GENERATE__\n' for key in keys))
        self.assertEqual(self.script('init-env').returncode, 0)
        self.assertEqual(config.stat().st_mode & 0o777, 0o600)
        self.assertNotEqual(self.script('init-env').returncode, 0)

    def script(self, name, *args, **env):
        return subprocess.run(
            ['bash', f'scripts/{name}.sh', *args], cwd=self.root,
            capture_output=True, text=True, timeout=12, check=False, env={**self.env, **env},
        )

    def calls(self):
        return (self.root / 'calls').read_text()

    def archive(self):
        target = self.root / 'copy'
        target.mkdir()
        (target / 'databases.sql').write_text('USE main;\nUSE conf;\n')
        with tarfile.open(target / 'caddy_data.tar.gz', 'w:gz'):
            pass
        return target

    def test_check_does_not_restore_by_default(self):
        result = self.script('check')
        self.assertNotIn('volume rm', self.calls())
        self.assertNotIn('mysqldump', self.calls())
        self.assertIn('compose port conference 8000', self.calls())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_check_preserves_preexisting_site(self):
        existing = self.root / 'sites/test.caddy'
        existing.write_text('original')
        self.script('check', RUN_RESTORE_TEST='0', RUN_SITE_TEST='1')
        self.assertTrue(existing.is_file())
        self.assertEqual(existing.read_text(), 'original')
        self.assertEqual(list(existing.parent.iterdir()), [existing])
        self.assertIn('caddy reload', self.calls())

    def test_conference_tests_are_isolated(self):
        result = self.script('check')
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn('DJANGO_DB_ENGINE=sqlite', self.calls())
        self.assertIn('manage.py test tests', self.calls())

    def test_bad_restore_switch_does_not_enable_destructive_check(self):
        self.script('check', RUN_RESTORE_TEST='false')
        self.assertNotIn('volume rm', self.calls())
        self.assertNotIn('mysqldump', self.calls())

    def test_incomplete_backup_is_not_restored(self):
        (self.archive() / '.incomplete').touch()
        self.assertNotEqual(self.script('restore', 'copy', '--force').returncode, 0)
        self.assertNotIn('compose down', self.calls())

    def test_invalid_subdomain_and_ports_are_rejected(self):
        for name, port in [('api', '0'), ('api2', '65536'), ('a' * 64, '8080')]:
            with self.subTest(name=name, port=port):
                self.assertNotEqual(self.script('add-subdomain', name, 'conference', port).returncode, 0)
        self.assertEqual(self.calls(), '')

    def test_add_subdomain_uses_configured_issuer(self):
        self.assertEqual(self.script('add-subdomain', 'api', 'conference', '8000').returncode, 0)
        config = (self.root / 'sites/api.caddy').read_text()
        self.assertIn('issuer {$TLS_ISSUER:acme}', config)
        self.assertIn('reverse_proxy conference:8000', config)

    def test_failed_reload_does_not_leave_a_broken_site(self):
        result = self.script('add-subdomain', 'api', 'conference', '8000', RELOAD_EXIT='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / 'sites/api.caddy').exists())

    def test_restore_rejects_broken_archive_before_any_changes(self):
        target = self.archive()
        (target / 'media_data.tar.gz').write_bytes(b'broken')
        self.assertNotEqual(self.script('restore', 'copy', '--force').returncode, 0)
        self.assertNotIn('compose down', self.calls())
        self.assertNotIn('volume rm', self.calls())

    def test_empty_sql_is_not_a_backup(self):
        (self.archive() / 'databases.sql').write_text('')
        self.assertNotEqual(self.script('restore', 'copy', '--force').returncode, 0)
        self.assertNotIn('volume rm', self.calls())

    def test_failed_volume_probe_stops_restore(self):
        self.archive()
        self.assertNotEqual(self.script('restore', 'copy', PROBE_EXIT='1', OCCUPIED='none').returncode, 0)
        self.assertNotIn('compose up', self.calls())

    def test_occupied_certificates_are_not_overwritten(self):
        self.archive()
        self.assertNotEqual(self.script('restore', 'copy', OCCUPIED='caddy_data').returncode, 0)
        self.assertNotIn('compose up', self.calls())

    def test_backup_is_private_and_does_not_include_virtualenv(self):
        (self.root / '.venv/temp').touch()
        result = self.script('backup')
        self.assertEqual(result.returncode, 0, result.stderr)
        backup, = (self.root / 'backup').iterdir()
        self.assertEqual(backup.stat().st_mode & 0o077, 0)
        with tarfile.open(backup / 'project.tar.gz') as archive:
            self.assertNotIn('./.venv/temp', archive.getnames())
        self.assertEqual(self.script('restore', str(backup), '--force').returncode, 0)
        (backup / 'databases.sql').write_text('truncated')
        self.assertNotEqual(self.script('restore', str(backup), '--force').returncode, 0)

    def test_restore_refuses_an_existing_database(self):
        self.archive()
        self.assertNotEqual(self.script('restore', 'copy').returncode, 0)
        self.assertNotIn('volume rm', self.calls())
