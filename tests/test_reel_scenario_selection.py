import json,unittest,copy
from pathlib import Path
from reel_scenario_selection import choose_scenario
from reel_editorial_decisions import compile_manifest
from reel_editorial_review import review_manifest
ROOT=Path(__file__).resolve().parents[1]
def fixture():
    return json.loads((ROOT/'reel_storyboards/fenouillard_dossier.json').read_text())
class ScenarioTests(unittest.TestCase):
    def test_multiple_complete_real_scripts(self):
        m,r=choose_scenario(fixture())
        self.assertGreaterEqual(r['admissible_count'],3)
        self.assertTrue(any(x.get('compact') for x in r['candidates']))
        self.assertEqual(m['beats'][-1]['role'],'payoff')
        self.assertFalse(r['publication_allowed'])
        self.assertEqual(review_manifest(m)['blocking'],[])
    def test_question_requires_explicit_answer(self):
        d=fixture();d['claims'][0]['questions'][0].pop('answer_claim')
        with self.assertRaises(ValueError):compile_manifest(d,hook_id='H02')
    def test_no_unapproved_rewrite(self):
        m,_=choose_scenario(fixture());m['beats'][-1]['text']='En 1901, le héros change.'
        self.assertIn('FORMULATION_NON_ANNOTEE',[x['code'] for x in review_manifest(m)['blocking']])
    def test_proof_cannot_disappear(self):
        m,_=choose_scenario(fixture());m['beats'][-1]['proof']=['BNF']
        self.assertIn('PREUVE_MODIFIEE',[x['code'] for x in review_manifest(m)['blocking']])
    def test_short_version_preserves_claims(self):
        d=fixture();m=compile_manifest(d,hook_id='H01',compact=True)
        self.assertEqual({b['claim_id'] for b in m['beats']},{c['id'] for c in d['claims']})
        self.assertEqual(m['beats'][-1]['text'],d['claims'][-1]['short_text'])
