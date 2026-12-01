import copy
import json
import tempfile
import unittest
from pathlib import Path
from reel_editorial_decisions import compile_manifest
from reel_documentary import validate_direction,preflight
from reel_semantic_render import assets_for
from reel_motion_qc import classify_holds
from reel_preview_export import validate_streams
from reel_candidate_inventory import inventory
from anecdotes_auto.catalogue import bank,STATE

ROOT=Path(__file__).resolve().parents[1]
def fixture():
    return json.loads((ROOT/'reel_storyboards/fenouillard_dossier.json').read_text())
class PreviewTests(unittest.TestCase):
    def test_comparison_and_cover_preflight(self):
        m=compile_manifest(fixture())
        validate_direction(m)
        self.assertEqual(m['beats'][-1]['visual']['mode'],'comparison')
        self.assertEqual(len(m['beats'][-1]['visual']['comparison']['assets']),2)
        _,ims=assets_for(m)
        with tempfile.TemporaryDirectory() as td:
            preflight(m,ims,Path(td))
            self.assertTrue((Path(td)/'cover.jpg').is_file())
            self.assertFalse(json.loads((Path(td)/'preview_status.json').read_text())['voice_measured'])
        m['beats'][-1]['visual']['comparison']['assets']=['album1895','album1895']
        with self.assertRaises(ValueError):validate_direction(m)

    def test_observation_not_automatic_failure(self):
        shots=[{'start':0,'end':6,'observation_reason':'Lire les deux dates'}]
        self.assertEqual(classify_holds([],6,shots)[0]['state'],'REVUE_OBSERVATION')
        shots[0].pop('observation_reason')
        self.assertEqual(classify_holds([],6,shots)[0]['state'],'NON_JUSTIFIE')

    def test_master_contract(self):
        v={'codec_type':'video','width':1080,'height':1920,'codec_name':'h264','pix_fmt':'yuv420p','profile':'High','color_space':'bt709','color_primaries':'bt709','color_transfer':'bt709','avg_frame_rate':'30/1'}
        a={'codec_type':'audio','codec_name':'aac','sample_rate':'48000','channels':2}
        data={'streams':[v,a]}
        self.assertFalse(validate_streams(data)['publication_allowed'])
        a['channels']=1
        with self.assertRaises(ValueError):validate_streams(data)

    def test_reserved_subject_is_not_selected(self):
        f=next(x for x in bank() if x['id']=='fenouillard-feuilleton')
        result=inventory([f],{}, {'date':{'etat':'PROGRAMME','fact_id':f['id']}}, STATE,restore_fn=lambda *x: self.fail('Ne pas restaurer un sujet réservé'))
        self.assertEqual(result['candidates'][0]['status'],'DEJA_RESERVE_OU_HISTORIQUE')
        self.assertFalse(result['publication_allowed'])

    def test_fake_ready_not_restored(self):
        f=next(x for x in bank() if x['id']=='fenouillard-feuilleton')
        result=inventory([f],{f['id']:{'statut':'PRET'}},{},STATE,restore_fn=lambda *x:None)
        self.assertEqual(result['candidates'][0]['status'],'STOCK_NON_RESTAURE')
