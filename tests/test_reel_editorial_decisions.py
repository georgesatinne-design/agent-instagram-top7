import copy
import json
import unittest
from pathlib import Path
from reel_editorial_decisions import compile_manifest, attention_report, select_subject
from reel_manual import policy
from reel_documentary import validate_direction, draw
from reel_semantic_render import assets_for

ROOT=Path(__file__).resolve().parents[1]
def fixture():
    return json.loads((ROOT/'reel_storyboards/fenouillard_dossier.json').read_text(encoding='utf8'))

class EditorialDecisionsTests(unittest.TestCase):
    def test_real_second_subject(self):
        d=fixture()
        m=compile_manifest(d)
        validate_direction(m)
        self.assertEqual(m['hook']['subject'],'Famille Fenouillard')
        self.assertGreaterEqual(len(m['editorial']['hooks']),5)
        self.assertEqual(sum(h['selected'] for h in m['editorial']['hooks']),1)
        self.assertEqual(m['beats'][-1]['role'],'payoff')
        self.assertFalse(m['generated']['publication_allowed'])
        _,images=assets_for(m)
        for b in m['beats']:
            shot={**b,'start':0,'end':3,'captions':[{'start':0,'text':'Une archive originale.'}]}
            self.assertEqual(draw(shot,0,images,m['hook']).size,(1080,1920))

    def test_no_unverified_claim_or_media(self):
        d=fixture()
        d['claims'][1]['proof']=['inconnue']
        with self.assertRaises(ValueError):compile_manifest(d)
        d=fixture()
        for a in d['assets']:a['claim_ids']=[]
        with self.assertRaises(ValueError):compile_manifest(d)

    def test_priority_does_not_invent_hooks(self):
        d=fixture();d['editorial']['priority']=True
        with self.assertRaises(ValueError):compile_manifest(d)

    def test_subject_selection_exclusions(self):
        d=fixture(); other=copy.deepcopy(d);other['fact_id']='unverified';other['editorial']['certainty']='unknown'
        self.assertEqual(select_subject([other,d])['selected'],d['fact_id'])
        self.assertIsNone(select_subject([d],[d['fact_id']])['selected'])

    def test_psychology_and_time_not_metrics(self):
        m=compile_manifest(fixture())
        r=attention_report(m)
        self.assertEqual(r['time_basis'],'cible')
        self.assertFalse(r['retention_measured'])
        self.assertEqual(set(r['plans'][0]['rhythms']),{'visual','sound','narrative','information','emotion'})
        self.assertIn('récompense',r['plans'][-2]['mission']+' '+r['plans'][-1]['mission'])
        shots=[];t=0
        for b in m['beats']:
            shots.append({**b,'start':t,'end':t+3});t+=3
        self.assertEqual(attention_report(m,shots)['time_basis'],'mesure ASR')
        self.assertFalse(attention_report(m,shots)['retention_measured'])

    def test_original_pilot_remains_supported(self):
        m=json.loads((ROOT/'reel_storyboards/krazykat_cheminee.json').read_text())
        self.assertEqual(len(attention_report(m)['plans']),len(m['beats']))
