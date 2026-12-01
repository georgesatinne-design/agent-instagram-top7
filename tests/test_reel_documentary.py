import json,unittest,copy
from pathlib import Path
from reel_documentary import validate_direction,draw
from reel_semantic_render import assets_for
class DocumentaryTests(unittest.TestCase):
    def setUp(self):
        self.m=json.loads((Path(__file__).resolve().parents[1]/'reel_storyboards/krazykat_cheminee.json').read_text())
    def test_story_and_evidence(self):
        validate_direction(self.m)
        self.assertGreaterEqual(len({s['visual']['mode'] for s in self.m['beats']}),6)
    def test_unrelated_asset(self):
        self.m['beats'][0]['visual']['asset']='page1920'
        with self.assertRaises(ValueError):validate_direction(self.m)
    def test_all_visual_states(self):
        _,ims=assets_for(self.m)
        for s in self.m['beats']:
            shot={**s,'start':0,'end':3,'captions':[{'start':0,'text':'Une vraie case de bande dessinée.'}],'action_at':1}
            for t in (0,1.1,2.9):
                self.assertEqual(draw(shot,t,ims,self.m['hook']).size,(1080,1920))
