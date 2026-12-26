"""Run with openpyxl installed, e.g. uv run --with openpyxl==3.1.5 python -m unittest discover -s tests."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

try:
    from openpyxl import Workbook, load_workbook
except ImportError:
    Workbook = None

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/juicer-harvest-youtube/scripts/history.py'
KEY = '-Abcde_1234'
SHORT = 'https://www.youtube.com/shorts/' + KEY
WATCH = 'https://www.youtube.com/watch?v=' + KEY
ADMIN = 'https://juicer-admin.internal.lingogochi.com'
DRAFT = ADMIN + '/harvesting/abc-123'
VIDEO = ADMIN + '/video/def-456'
META = ['--title', '=1+2', '--channel', 'https://www.youtube.com/@пример']


@unittest.skipUnless(Workbook, 'Install openpyxl to run Excel integration tests')
class HistoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / 'youtube-harvest-history.xlsx'

    def cli(self, *args, url=SHORT, ok=True):
        result = subprocess.run([sys.executable, str(SCRIPT), '--root', str(self.root),
                                 *args, '--', url], capture_output=True, text=True)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0)

    def test_lookup_resume_and_publish(self):
        info = self.cli(url=SHORT + '?si=abc')
        self.assertEqual(info['watch'], WATCH)
        self.assertIsNone(info['history'])
        for name in ('downloads', 'results'):
            self.assertTrue((self.root / name).is_dir())
        self.cli('--status', 'processing', *META, url=WATCH + '&t=4')
        self.cli('--status', 'draft', '--draft', DRAFT)
        self.cli('--status', 'error', '--note', 'retry')
        retry = self.cli(url='https://youtu.be/' + KEY)
        self.assertFalse(retry['skip'])
        self.assertEqual(retry['history']['Draft URL'], DRAFT)
        self.cli('--status', 'imported')
        self.cli('--status', 'publishing', '--themes', 'series')
        self.cli('--status', 'error', ok=False)
        self.cli('--status', 'published', ok=False)
        self.cli('--status', 'published', '--published', VIDEO)
        self.assertTrue(self.cli(url=KEY)['skip'])
        self.cli('--status', 'processing', ok=False)
        sheet = load_workbook(self.file).active
        self.assertEqual(sheet.max_row, 2)
        self.assertEqual(sheet['A2'].data_type, 's')
        self.assertEqual(sheet['A2'].value, '=1+2')
        self.assertEqual(sheet['B2'].hyperlink.target, SHORT)
        self.assertEqual(sheet['H2'].hyperlink.target, VIDEO)
        self.assertEqual(sheet['C2'].value, META[3])

    def test_themes_survive_retry_and_publish(self):
        self.cli('--status', 'draft', '--draft', DRAFT, *META)
        self.cli('--status', 'imported', '--themes', 'series, comedy, live streaming')
        self.cli('--status', 'error', '--note', 'retry')
        self.assertEqual(self.cli()['history']['Themes'], 'series, comedy, live streaming')
        self.cli('--status', 'imported')
        self.cli('--status', 'publishing', '--themes', 'series, comedy, live streaming')
        final = 'series, comedy, live streaming, technology'
        self.cli('--status', 'published', '--published', VIDEO, '--themes', final)
        self.assertEqual(load_workbook(self.file).active['K2'].value, final)

    def test_upgrade_legacy_history_on_write(self):
        self.cli('--status', 'published', '--published', VIDEO, *META)
        book = load_workbook(self.file)
        book.active['E1'] = 'CEFR'
        book.active['E2'] = 'A2'
        book.active.delete_cols(11)
        book.save(self.file)
        before = self.file.read_bytes()
        self.assertTrue(self.cli()['skip'])
        self.assertEqual(self.file.read_bytes(), before)
        other = 'abcdef12345'
        self.cli('--status', 'processing', *META, '--themes', '=1+2', url=other)
        sheet = load_workbook(self.file).active
        self.assertEqual(sheet['K1'].value, 'Themes')
        self.assertIsNone(sheet['K2'].value)
        self.assertEqual(sheet['L2'].value, 'A2')
        self.assertEqual(sheet['H2'].hyperlink.target, VIDEO)
        self.assertEqual(sheet['K3'].data_type, 's')
        self.assertTrue(self.cli()['skip'])

    def test_required_genre_before_publish(self):
        self.cli('--status', 'draft', '--draft', DRAFT, *META)
        self.cli('--status', 'imported', '--themes', 'series, comedy')
        before = self.file.read_bytes()
        self.cli('--status', 'publishing', ok=False)
        for themes in ('', 'comedy, TV series', 'series, sports', 'tvshow'):
            self.cli('--status', 'publishing', '--themes', themes, ok=False)
        self.assertEqual(self.file.read_bytes(), before)
        for genre in ('standup', 'series', 'tvShow', 'movie', 'song', 'news',
                      'youtubeBlogger', 'sports', 'makeUpVideos'):
            with self.subTest(genre=genre):
                saved = genre + ', comedy'
                row = self.cli('--status', 'publishing', '--themes', saved)
                self.assertEqual(row['history']['Themes'], saved)
                self.cli('--status', 'imported', '--reconciled')

    def test_lost_publish_response(self):
        self.cli('--status', 'draft', '--draft', DRAFT, *META)
        self.cli('--status', 'publishing', ok=False)
        self.cli('--status', 'imported')
        self.cli('--status', 'publishing', '--themes', 'series')
        self.assertEqual(self.cli(url=WATCH)['action'], 'reconcile')
        self.cli('--status', 'processing', ok=False)
        self.cli('--status', 'imported', '--reconciled')
        self.assertEqual(self.cli()['action'], 'resume')
        self.cli('--status', 'publishing', '--themes', 'series')
        self.cli('--status', 'published', '--published', VIDEO)
        self.assertEqual(self.cli()['action'], 'skip')

    def test_unsuitable_skip_and_invalid_urls(self):
        self.cli('--status', 'unsuitable', *META)
        self.assertTrue(self.cli()['skip'])
        self.cli(url='https://example.com/shorts/' + KEY, ok=False)
        self.cli(url='https://youtube.com/shorts/invalid', ok=False)

    def test_phrase_count_without_level(self):
        self.cli('--status', 'draft', '--draft', DRAFT, *META)
        self.cli('--status', 'imported', '--phrase-count', '0', ok=False)
        self.cli('--status', 'imported', '--phrase-count', '8')
        self.cli('--status', 'publishing', '--themes', 'series')
        self.assertEqual(self.cli()['history']['Phrases'], 8)

    def test_foreign_workbook_untouched(self):
        book = Workbook()
        book.active.append(['personal'])
        book.save(self.file)
        original = self.file.read_bytes()
        self.cli('--status', 'processing', *META, ok=False)
        self.assertEqual(self.file.read_bytes(), original)
