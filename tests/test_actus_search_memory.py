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
