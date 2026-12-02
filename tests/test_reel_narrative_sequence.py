import unittest,json
from copy import deepcopy
from reel_creative_v2 import ROOT
from reel_narrative_sequence import reference_plan,check_text
from reel_narrative_memory import validate_arc
class SequenceTests(unittest.TestCase):
    def setUp(self):
        self.b=next(b for b in json.loads((ROOT/'reel_reference/creative_briefs_v2.json').read_text())['briefs'] if b['fact_id']=='krazykat-brique-amour')
        self.a=json.loads((ROOT/'reel_reference/narrative_arc_krazykat.json').read_text())
    def test_reference_and_resolution(self):
        plan,m=reference_plan(self.b,self.a)
        self.assertEqual(len(plan['beats']),7)
        self.assertFalse(m[-1]['after']['pending'])
        self.assertNotIn('twist',m[4]['after']['known'])
        self.assertIn('twist',m[5]['after']['known'])
    def test_reject_spoiler(self):
        a=deepcopy(self.a);a['units'][0]['claims'].append('twist')
        with self.assertRaises(ValueError):validate_arc(self.b,a['units'],a['reserved'])
    def test_unanswered_question(self):
        a=deepcopy(self.a);a['units'][5]['closes']=[]
        with self.assertRaises(ValueError):validate_arc(self.b,a['units'],a['reserved'])
    def test_repeat(self):
        with self.assertRaises(ValueError):check_text('Cette souris achète une cheminée.',['Cette souris achète une cheminée.'])
    def test_reject_visual_spoiler(self):
        a=deepcopy(self.a);a['units'][0]['shots'][0]['region']='last'
        with self.assertRaises(ValueError):reference_plan(self.b,a)
