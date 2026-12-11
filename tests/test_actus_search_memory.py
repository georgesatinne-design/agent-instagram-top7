import tempfile,unittest
from pathlib import Path
from actus_9e_art.recherche_memoire import get,put
class MemoryTests(unittest.TestCase):
    def test_failure_and_success(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'memory.json'
            self.assertIsNone(get('web','x',path=path))
            put('web','x',False,[],path=path)
            self.assertFalse(get('web','x',path=path)['ok'])
            put('web','x',True,[['https://example.com','X']],path=path)
            self.assertTrue(get('web','x',path=path)['ok'])

    def test_corrupted_rows_do_not_block_new_searches(self):
        from actus_9e_art.recherche_memoire import ROOT,read
        self.assertEqual(ROOT.parent,Path(__file__).resolve().parents[1]/'actus_state')
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'memory.json'
            path.write_text('{"bad":null,"image:x":{"date":42},"web:x":[]}')
            put('web','x',False,[],path=path)
            self.assertEqual(len(read(path)),1)
            self.assertFalse(get('web','x',path=path)['ok'])
