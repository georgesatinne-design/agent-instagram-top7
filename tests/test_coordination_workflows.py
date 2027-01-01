import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class CoordinationTests(unittest.TestCase):
    def test_shared_serialization_and_cache(self):
        for name in ('hebdomadaire','anecdotes_bd_auto','stories_illyadera','reels_illyadera','audit_buffer_lecture_seule','actus_9e_art'):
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
        self.assertEqual({p.stem for p in shared},{
            'actus_9e_art','anecdotes_bd_auto','audit_buffer_lecture_seule','comics_top7_auto',
            'exemple_anecdote_9_decembre','hebdomadaire','manga_top7_collecte',
            'reels_illyadera','renouvellement_anecdotes','stories_illyadera'})
        retired=(ROOT/'.github/workflows/anecdotes_bd_phototheque.yml').read_text()
        self.assertIn('if: false',retired)
        self.assertNotIn('contents: write',retired)
        for p in shared:
            with self.subTest(workflow=p.name):
                self.assertIn('queue: max',p.read_text())
                self.assertIn('cancel-in-progress: false',p.read_text())
