import tempfile,unittest
from pathlib import Path
from reel_execution_audit import audit
class ExecutionAuditTests(unittest.TestCase):
    def test_empty_root_and_partial(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);a=audit(root)
            self.assertEqual(len(a['annexe_A2']),11)
            self.assertEqual(len(a['annexe_A3']),13)
            self.assertTrue(all(x['state']=='NON_PRODUIT' for x in a['annexe_A2']))
            (root/'plan').mkdir();(root/'plan/manifest.json').write_text('{}')
            a=audit(root)
            self.assertEqual(a['annexe_A2'][0]['state'],'PIECES_PRESENTES_A_REVOIR')
            self.assertEqual(a['annexe_A2'][1]['state'],'PARTIEL')
            self.assertFalse(a['publication_allowed'])
