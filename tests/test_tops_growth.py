import json
import tempfile
import unittest
from pathlib import Path
from tops_run_summary import summarize
from marketing_croissance import plan_growth
from anecdotes_auto.storytelling import story

class TopsGrowthTests(unittest.TestCase):
    def test_ready_is_not_sent(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);folder=root/'MANGA_2026-11-22';folder.mkdir()
            (folder/'ETAT.json').write_text(json.dumps({'edition':folder.name,'pret_buffer':True}))
            self.assertEqual(summarize(root)[0]['etat'],'PRET_SANS_CONFIRMATION')
            (folder/'MANGA').mkdir()
            (folder/'MANGA'/'RECU_BUFFER.json').write_text(json.dumps({'edition':folder.name,'statut':'POST_PROGRAMME','id_buffer':'x'}))
            self.assertEqual(summarize(root)[0]['etat'],'RECU_CONFIRME')
    def test_no_report(self):
        with tempfile.TemporaryDirectory() as td:self.assertEqual(summarize(td)[0]['etat'],'AUCUN_RAPPORT_DE_COLLECTE')
    def test_experiment_concordance(self):
        trial={'choix':'A','etat':'SIGNAL_EXPLORATOIRE'}
        self.assertIsNone(plan_growth({'experience_anecdotes':trial})['experience_cta']['variante_candidate'])
        self.assertEqual(plan_growth({'experience_anecdotes':trial,'experience_anecdotes_maturite_14_28j':trial})['experience_cta']['variante_candidate'],'A')
    def test_narrative_preserves_facts(self):
        fact={'id':'test-unique','hook':'Un titre','fait':'Un fait','contexte':'Un contexte','detail':'Un détail','theme':'PATRIMOINE'}
        result=story(fact)
        self.assertEqual(result['revelation'],fact['fait'])
        self.assertEqual(result['detail'],fact['detail'])
        self.assertIn('passé',result['transition'])
