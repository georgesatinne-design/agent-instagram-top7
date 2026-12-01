import json,unittest
from pathlib import Path
from PIL import Image
from reel_directed_demo import validate,target_shots
from reel_multitrack import make_timeline,draw,frame_key,camera_region
from reel_film_grammar import label,PAPER
from reel_semantic_render import assets_for
ROOT=Path(__file__).resolve().parents[1]
class CameraTests(unittest.TestCase):
    def test_accented_hook_actual_frames(self):
        m=validate(json.loads((ROOT/'reel_storyboards/verbeek_curiosite.json').read_text()))
        shots,_=target_shots(m);timeline=make_timeline(m,shots)
        _,ims=assets_for(m)
        for t in (0,.5,1.099,1.101,2,2.5):
            self.assertEqual(draw(m,timeline,t,ims['christmas1904']).size,(1080,1920))
        c=next(x for x in timeline['video'] if x.get('camera_from'))
        self.assertNotEqual(camera_region(m,c,c['start']),camera_region(m,c,c['start']+c['camera_seconds']))
        self.assertNotEqual(frame_key(timeline,c['start']),frame_key(timeline,c['start']+.1))
    def test_accent_safe_shift(self):
        im=Image.new('RGB',(1080,1920),PAPER)
        label(im,'OÙ EST LE CHIOT ?',295,48,max_lines=1)
        label(im,'Écoutez bien.',1240,58,caption=True)
