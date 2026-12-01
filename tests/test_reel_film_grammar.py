import json,unittest
from pathlib import Path
from reel_directed_demo import validate,target_shots
from reel_film_grammar import draw,state,validate_delivery
from reel_semantic_render import assets_for
ROOT=Path(__file__).resolve().parents[1]
def fixture():return json.loads((ROOT/'reel_storyboards/verbeek_demonstration.json').read_text())
class FilmGrammarTests(unittest.TestCase):
    def test_real_archives_and_time_states(self):
        m=validate(fixture());_,images=assets_for(m);im=images['christmas1904'];shots,_=target_shots(m)
        s=shots[0]
        self.assertNotEqual(draw(m,s,s['action_at'],im).tobytes(),draw(m,s,s['action_at']+.66,im).tobytes())
        s=shots[1];t=s['events'][0]['at']
        self.assertNotEqual(state(s,t),state(s,t+.48))
        self.assertNotEqual(draw(m,s,t,im).tobytes(),draw(m,s,t+.48,im).tobytes())
        for s in shots:
            frame=draw(m,{**s,'captions':[{'start':s['start'],'text':'Regardez ce dessin.'}]},s['start'],im)
            self.assertEqual(frame.size,(1080,1920))
    def test_no_silent_or_missing_caption_delivery(self):
        with self.assertRaises(ValueError):validate_delivery('absent.mp4',[{'captions':[],'text':'test','end':1}])
    def test_no_unmotivated_scene(self):
        m=fixture();m['beats'][0]['film']['purpose']=''
        with self.assertRaises(ValueError):validate(m)
