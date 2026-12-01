import json,unittest
from pathlib import Path
from reel_directed_demo import validate,target_shots
from reel_multitrack import make_timeline,draw,audit,frame_key
from reel_semantic_render import assets_for
ROOT=Path(__file__).resolve().parents[1]
class MultitrackTests(unittest.TestCase):
    def test_timeline_and_camera(self):
        m=validate(json.loads((ROOT/'reel_storyboards/verbeek_demonstration.json').read_text()))
        shots,_=target_shots(m);timeline=make_timeline(m,shots)
        self.assertGreater(audit(timeline,shots)['clips'],len(shots))
        self.assertEqual(len([s for s in timeline['video'] if s['mode']=='turn']),2)
        _,ims=assets_for(m)
        for c in timeline['video']:
            frame=draw(m,timeline,(c['start']+c['end'])/2,ims['christmas1904'])
            self.assertEqual(frame.size,(1080,1920))
        c=next(x for x in timeline['video'] if x['mode']=='turn')
        self.assertNotEqual(frame_key(timeline,c['start']),frame_key(timeline,(c['start']+c['end'])/2))
