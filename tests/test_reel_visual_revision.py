import json,tempfile,unittest
from pathlib import Path
from PIL import Image
from reel_visual_reading import locate,apply_reading
from reel_visual_revision import revise
from reel_documentary import draw
from reel_editorial_decisions import compile_manifest
from reel_semantic_render import assets_for
ROOT=Path(__file__).resolve().parents[1]
def fixture():return json.loads((ROOT/'reel_storyboards/fenouillard_dossier.json').read_text())
class VisualRevisionTests(unittest.TestCase):
    def test_exact_unambiguous_text(self):
        im=Image.new('RGB',(1000,800))
        row={'text':'Cornouillet','conf':'90','left':'200','top':'700','width':'120','height':'20'}
        r=locate(im,'Cornouillet',[row]);self.assertIsNotNone(r)
        self.assertIsNone(locate(im,'Fenouillard',[row]))
        self.assertIsNone(locate(im,'Cornouillet',[row,row]))
        self.assertIsNone(locate(im,'Cornouillet',[{**row,'conf':'50'}]))
    def test_real_compositions_with_captions(self):
        m=compile_manifest(fixture());_,images=assets_for(m)
        shots=[{**b,'start':0,'end':3,'captions':[{'start':0,'text':'Une archive originale.'}]} for b in m['beats']]
        _,report=revise(shots,images,m['hook'],draw)
        self.assertEqual(report['unresolved'],[])
    def test_repair_uses_real_measurements(self):
        shot={'visual':{'asset':'a'},'captions':[]}
        def mock(s,t,images,hook,audit):
            audit.update(panels=[],text=[],masks=[])
            if s['layout_variant']=='standard':audit['text']=[{'box':[100,300,200,350],'text':'a'},{'box':[150,300,250,350],'text':'b'}]
        final,r=revise([shot],{}, {},mock)
        self.assertEqual(final[0]['layout_variant'],'compact')
        self.assertFalse(r['unresolved'])
    def test_missing_ocr_does_not_invent_crop(self):
        m=compile_manifest(fixture());_,images=assets_for(m)
        report=apply_reading(m,images,recognizer=lambda image:[])
        self.assertEqual(len(report['regions']),2)
        self.assertTrue(all(x['state']=='NON_LOCALISE' for x in report['regions']))
