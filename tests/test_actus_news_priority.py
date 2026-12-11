import unittest
import tempfile
from pathlib import Path
from actus_9e_art.illustrations import resolve_all
class NewsPriorityTests(unittest.TestCase):
    def test_missing_visuals_never_change_news(self):
        items=[{'url':str(i)} for i in range(5)]
        with tempfile.TemporaryDirectory() as tmp:
            paths,proofs=resolve_all(items,Path(tmp),resolved={},allow_text_only=True)
            self.assertEqual(len(proofs),5)
            self.assertTrue(all(x['etat']=='SANS_VISUEL' for x in proofs))
            self.assertIsNone(paths['cover'])
            self.assertTrue(all(paths[x['url']] is None for x in items))
