import json,unittest
from pathlib import Path
from reel_curiosity_contract import review
from reel_directed_demo import validate,target_shots
from reel_multitrack import make_timeline
ROOT=Path(__file__).resolve().parents[1]
def fixture():return json.loads((ROOT/'reel_storyboards/verbeek_curiosite.json').read_text())
class CuriosityTests(unittest.TestCase):
    def test_real_story_and_timeline(self):
        m=validate(fixture());self.assertEqual(review(m)['resolved'],['illusion','page'])
        shots,_=target_shots(m);self.assertGreater(len(make_timeline(m,shots)['video']),len(shots))
    def test_promise_not_delivered(self):
        m=fixture();m['beats'][2]['curiosity']['closes']=[]
        with self.assertRaises(ValueError):review(m)
    def test_no_engagement_bait(self):
        m=fixture();m['beats'][2]['text']='Attendez la fin.'
        with self.assertRaises(ValueError):review(m)
