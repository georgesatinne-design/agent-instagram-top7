import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class CoordinationTests(unittest.TestCase):
    def test_only_central_workflow_has_buffer_credentials(self):
        paths=list((ROOT/'.github/workflows').glob('*.yml'))
        owners=[p.name for p in paths if 'secrets.BUFFER_API_KEY' in p.read_text() and p.name!='production_repair_probe.yml']
        self.assertEqual(owners,['illyadera_publication_centrale.yml'])
        src=(ROOT/'.github/workflows/illyadera_publication_centrale.yml').read_text()
        self.assertIn('group: illyadera-buffer-operations',src)
        self.assertIn('cancel-in-progress: false',src)
        self.assertIn("vars.ILLYADERA_CENTRAL_PUBLICATION == '1'",src)
        self.assertIn('ILLYADERA_CENTRAL_SESSION:',src)
        self.assertEqual(src.count('actions/cache/restore@v4'),1)
        self.assertEqual(src.count('actions/cache/save@v4'),1)
    def test_legacy_workflows_have_no_scheduler_or_secrets(self):
        for name in ('hebdomadaire','manga_top7_collecte','comics_top7_auto','actus_9e_art','anecdotes_bd_auto','stories_illyadera','reels_illyadera','audit_buffer_lecture_seule','marketing_illyadera','exemple_anecdote_9_decembre','renouvellement_anecdotes'):
            src=(ROOT/'.github/workflows'/f'{name}.yml').read_text()
            self.assertNotIn('schedule:',src)
            self.assertNotIn('secrets.',src)
            self.assertNotIn(' --send',src)
    def test_central_adapters_preserve_journal(self):
        for kind in ('bd','manga','comics','actus','anecdotes','story','audit','marketing'):
            src=(ROOT/'.github/actions'/('illyadera-'+kind)/'action.yml').read_text()
            self.assertIn('python -m journal_publication',src)
            self.assertNotIn('secrets.',src)
            self.assertNotIn('git push origin HEAD:main',src)
