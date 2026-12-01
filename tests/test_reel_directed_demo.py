import json,unittest,copy
from pathlib import Path
from PIL import Image
from reel_directed_demo import validate,crop,rotate_fixed,draw,target_shots
from reel_semantic_render import assets_for
ROOT=Path(__file__).resolve().parents[1]
def fixture():return json.loads((ROOT/'reel_storyboards/verbeek_demonstration.json').read_text())
class DirectedDemoTests(unittest.TestCase):
    def test_real_archive_and_rotation(self):
        m=validate(fixture());_,ims=assets_for(m);im=ims['christmas1904'];shots,_=target_shots(m)
        s=shots[0];a=draw(m,s,s['action_at'],im);b=draw(m,s,s['action_at']+.33,im);c=draw(m,s,s['action_at']+.66,im)
        self.assertNotEqual(a.tobytes(),b.tobytes());self.assertNotEqual(a.tobytes(),c.tobytes())
        self.assertEqual(a.size,(1080,1920))
    def test_reject_failed_angle(self):
        m=fixture();m['fact_id']='fenouillard-feuilleton'
        with self.assertRaises(ValueError):validate(m)
    def test_no_decorative_rotation_without_anchor(self):
        m=fixture();m['beats'][0]['action_word']='inexistant'
        with self.assertRaises(ValueError):validate(m)
    def test_static_slide_not_admissible(self):
        m=fixture();m['beats'][0]['motion']='still'
        with self.assertRaises(ValueError):validate(m)
