import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class CoordinationTests(unittest.TestCase):
    def test_shared_serialization_and_cache(self):
        for name in ('hebdomadaire','anecdotes_bd_auto','stories_illyadera','audit_buffer_lecture_seule','actus_9e_art'):
            with self.subTest(name=name):
                src=(ROOT/'.github/workflows'/f'{name}.yml').read_text()
                self.assertIn('group: illyadera-buffer-operations',src)
                self.assertIn('cancel-in-progress: false',src)
                self.assertIn('cache-dependency-path: requirements.txt',src)
                self.assertIn('python -m journal_publication',src)
                self.assertNotIn('git push origin HEAD:main',src)

    def test_queue_extended_on_all_shared_workflows(self):
        paths=list((ROOT/'.github/workflows').glob('*.yml'))
        shared=[p for p in paths if 'group: illyadera-buffer-operations' in p.read_text()]
        self.assertEqual(len(shared),10)
        for p in shared:
            with self.subTest(workflow=p.name):
                self.assertIn('queue: max',p.read_text())
                self.assertIn('cancel-in-progress: false',p.read_text())

    def test_reels_lab_is_read_only(self):
        src=(ROOT/'.github/workflows/reels_illyadera.yml').read_text()
        self.assertIn('illyadera/reels-manuel-integral-20261201',src)
        self.assertIn('contents: read',src)
        self.assertNotIn('BUFFER_API_KEY',src)
        self.assertNotIn('group: illyadera-buffer-operations',src)
