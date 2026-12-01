import json,tempfile,unittest
from pathlib import Path
from PIL import Image
from reel_documentary import draw,preflight
from reel_editorial_decisions import compile_manifest
from reel_semantic_render import assets_for
from reel_visual_geometry import panel_record,project,summarize
ROOT=Path(__file__).resolve().parents[1]
class GeometryTests(unittest.TestCase):
    def test_project_and_detect_mask(self):
        p=panel_record('A',(100,100),(100,400,400,400))
        p['annotation']=[.25,.25,.75,.75]
        self.assertEqual(project(p,p['annotation']),[200,500,400,700])
        r=summarize({'panels':[p],'text':[],'masks':[{'kind':'subtitle','box':[200,550,400,650]}]})
        self.assertEqual(r['panels'][0]['focal_basis'],'annotation fournie')
        self.assertIn('MASQUAGE_POTENTIEL',[w['code'] for w in r['warnings']])
    def test_unannotated_is_not_recognized(self):
        p=panel_record('A',(100,200),(100,400,200,400))
        r=summarize({'panels':[p],'text':[],'masks':[]})
        self.assertEqual(r['panels'][0]['focal_basis'],'document entier, détail non localisé')
        self.assertTrue(r['human_review_required'])
    def test_real_archives_and_actual_bounds(self):
        d=json.loads((ROOT/'reel_storyboards/fenouillard_dossier.json').read_text())
        m=compile_manifest(d);_,images=assets_for(m)
        a={};draw({**m['beats'][0],'captions':[{'start':0,'text':'Une archive originale.'}]},0,images,m['hook'],audit=a)
        r=summarize(a)
        self.assertEqual(r['panels'][0]['safe_fraction'],1)
        self.assertNotIn('MASQUAGE_POTENTIEL',[w['code'] for w in r['warnings']])
        with tempfile.TemporaryDirectory() as td:
            preflight(m,images,Path(td))
            data=json.loads((Path(td)/'visual_geometry_target.json').read_text())
            self.assertEqual(len(data['plans']),len(m['beats']))
            self.assertEqual(len(data['plans'][-1]['panels']),2)
