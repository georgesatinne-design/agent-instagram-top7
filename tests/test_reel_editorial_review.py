import copy,json,tempfile,unittest
from pathlib import Path
from reel_editorial_decisions import compile_manifest
from reel_editorial_review import review_manifest,hook_contact_sheet
from reel_documentary import draw,preflight
from reel_semantic_render import assets_for
ROOT=Path(__file__).resolve().parents[1]
def fixture():
    return json.loads((ROOT/'reel_storyboards/fenouillard_dossier.json').read_text())
class ReviewTests(unittest.TestCase):
    def test_dependencies_and_real_candidate_images(self):
        m=compile_manifest(fixture())
        self.assertEqual(m['claim_contract']['opening_claim'],'first')
        self.assertEqual(review_manifest(m)['blocking'],[])
        _,images=assets_for(m)
        with tempfile.TemporaryDirectory() as td:
            out=Path(td);preflight(m,images,out)
            rows=hook_contact_sheet(m,images,out,draw)
            self.assertGreaterEqual(sum(r['status']=='COMPOSE' for r in rows),5)
            self.assertTrue((out/'hook_contact_sheet.jpg').is_file())
    def test_no_reorder_of_prerequisites(self):
        m=compile_manifest(fixture())
        m['beats'][1],m['beats'][-2]=m['beats'][-2],m['beats'][1]
        self.assertTrue(review_manifest(m)['blocking'])
    def test_no_visual_proof_substitution(self):
        m=compile_manifest(fixture())
        m['beats'][0]['asset_function']='context'
        self.assertTrue(review_manifest(m)['blocking'])
    def test_impossible_dependency_refused(self):
        d=fixture();d['claims'][0]['requires']=['unknown']
        with self.assertRaises(ValueError):compile_manifest(d)
