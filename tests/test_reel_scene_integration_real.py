"""Regression on real archived model output, real source images and geometry.
No mocked archive or hand-made video delivered as an agent result."""
import tempfile,unittest
from pathlib import Path
from reel_cinema_agent import ROOT,archives,regions
from reel_editorial_batch_v11 import inventory
from reel_scene_dramaturgy import contracts,qualify,compile_screenplay
from reel_scene_renderer import Film
class ActualSourceIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows={x['id']:x for x in inventory(ROOT)}
    def test_exact_rejected_model_output_can_compile(self):
        row=self.rows['verbeek-bd-a-retourner'];reg=regions(row,ROOT)
        with tempfile.TemporaryDirectory() as d:
            c,_=qualify(row,reg,Path(d))
        # Verbatim from spoken_scene.attempt_1.json, run 47101229543.
        raw={'before':'Regarde la case avec un vieux monsieur tenant un panier.','action':'Tourne-la de 180 degrés.','after':'Tu verras un chiot. La même image raconte une histoire différente.'}
        story=compile_screenplay(raw,row,c,reg)
        timed=[{'start':i*4.,'end':(i+1)*4.,'captions':[]} for i in range(len(story['beats']))]
        i=story['action_index'];at=timed[i]['start']+.2
        film=Film(story,c,archives(row,ROOT),reg,timed,[0.,4.,at,timed[i+1]['start'],timed[-1]['start']])
        self.assertEqual(film.geometry(at+.8)['angle'],180)
        self.assertNotEqual(film.frame(at-.1,False).tobytes(),film.frame(at+.8,False).tobytes())
        self.assertTrue(film.audit()['actual_pixel_operation'])
    def test_real_panel_contract_is_bounded_and_distinct(self):
        row=self.rows['krazykat-brique-amour'];reg=regions(row,ROOT)
        with tempfile.TemporaryDirectory() as d:c,_=qualify(row,reg,Path(d))
        self.assertEqual(c['kind'],'panel_sequence')
        self.assertGreaterEqual(len(c['steps']),3)
        self.assertLessEqual(len(c['steps']),8)
        self.assertEqual(len({x['region'] for x in c['steps']}),len(c['steps']))
        self.assertIn(c['asset'],archives(row,ROOT))
        timed=[{'start':i*4.,'end':(i+1)*4.,'captions':[]} for i in range(len(c['steps']))]
        film=Film({'genre':'COMICS','headline':''},c,archives(row,ROOT),reg,timed,[0.,4.,4.,timed[-2]['start'],timed[-1]['start']])
        self.assertEqual(film.audit()['panel_count'],len(c['steps']))
