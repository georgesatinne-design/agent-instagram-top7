import tempfile,unittest
from pathlib import Path
from PIL import Image,ImageDraw
from reel_documentary_compiler import build,write
from reel_documentary_stage import Stage
from reel_factory_media import ROOT,archives,regions
from reel_editorial_batch_v11 import inventory
class CompilerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows={x['id']:x for x in inventory(ROOT)}
    def test_bad_model_cannot_remove_real_rotation(self):
        row=self.rows['verbeek-bd-a-retourner'];reg=regions(row,ROOT)
        with tempfile.TemporaryDirectory() as d:
            story=write(row,reg,Path(d),lambda *a,**k:{'scenes':[{'shot':'invented'}]})
        self.assertTrue(story['writing_issues'])
        self.assertEqual(story['mode'],'reversible')
        self.assertEqual(sum(v['kind']=='rotate' for v in story['shots'].values()),2)
        timeline=[{**s,'start':i*4.,'end':(i+1)*4.,'action_at':i*4.+.1,'captions':[{'start':i*4.,'text':'Le dessin original'}]} for i,s in enumerate(story['scenes'])]
        film=Stage(story,timeline,archives(row,ROOT),reg)
        self.assertEqual(len(film.audit()['actions']),2)
        self.assertNotEqual(film.frame(4.1,False).tobytes(),film.frame(4.85,False).tobytes())
    def test_real_panels_distinct_and_no_model_required(self):
        row=self.rows['krazykat-brique-amour'];reg=regions(row,ROOT);story=build(row,reg)
        self.assertEqual(story['mode'],'panel_reading')
        panels=[x['region'] for x in story['shots'].values() if x['kind']=='panel']
        self.assertGreaterEqual(len(panels),3);self.assertEqual(len(panels),len(set(panels)))
        with tempfile.TemporaryDirectory() as d:
            def failed(*a,**k):raise TimeoutError('local writer unavailable')
            result=write(row,reg,Path(d),failed)
        self.assertTrue(result['writing_issues']);self.assertEqual(story['shots'],result['shots'])
    def test_popular_documentary_not_dependent_on_labels(self):
        row=self.rows['saphir-theatre-takarazuka'];story=build(row,regions(row,ROOT))
        self.assertEqual(story['mode'],'documentary')
        self.assertTrue(any(x['kind']=='chronology' for x in story['shots'].values()))
        self.assertFalse(any(x['kind']=='rotate' for x in story['shots'].values()))
        with tempfile.TemporaryDirectory() as d:
            result=write(row,{},Path(d),lambda *a,**k:{'lines':['invented 2099','',None]})
        self.assertTrue(result['writing_issues']);self.assertNotIn('2099',result['narration'])
    def test_model_only_controls_prose(self):
        row=self.rows['verbeek-bd-a-retourner'];reg=regions(row,ROOT);story=build(row,reg)
        with tempfile.TemporaryDirectory() as d:
            lines=[s['voice'] for s in story['scenes'] if not s['fixed']]
            v=write(row,reg,Path(d),lambda *a,**k:{'lines':lines,'shots':{}})
        self.assertEqual(v['shots'],story['shots']);self.assertEqual(v['scenes'],story['scenes'])
