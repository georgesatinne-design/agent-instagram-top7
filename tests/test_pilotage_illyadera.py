import datetime as dt
import unittest
from unittest.mock import patch,Mock
import requests
from pilotage_illyadera import inspect_runs,health,EXPECTED,MANUAL

class PilotageTests(unittest.TestCase):
    def test_derniers_resultats_et_retard(self):
        now=dt.datetime(2026,11,29,tzinfo=dt.timezone.utc)
        runs=[{'id':1,'status':'completed','conclusion':'success','created_at':'2026-11-26T00:00:00Z'},
              {'id':2,'status':'completed','conclusion':'failure','created_at':'2026-11-28T00:00:00Z'},
              {'id':3,'status':'in_progress','created_at':'2026-11-28T23:00:00Z'}]
        result=inspect_runs(runs,36,now)
        self.assertEqual(result['etat'],'A_CONTROLER')
        self.assertEqual(result['dernier_succes_id'],1)
        self.assertTrue(result['succes_en_retard'])
        self.assertEqual(result['echecs_recents'],1)
        self.assertEqual(result['en_cours'],1)
        self.assertEqual(inspect_runs(runs,12,now)['etat'],'RETARD_A_CONTROLER')
        self.assertEqual(inspect_runs([],12,now)['etat'],'AUCUNE_EXECUTION_TERMINEE_VISIBLE')
    def test_erreur_isolee_et_requetes_par_workflow(self):
        def response(url,**kwargs):
            if '/illyadera_publication_centrale.yml/' in url:raise requests.Timeout()
            r=Mock();r.json.return_value={'workflow_runs':[]};return r
        with patch.dict('os.environ',{'GITHUB_REPOSITORY':'owner/repo','GH_TOKEN':'fake'}):
            with patch('pilotage_illyadera.requests.get',side_effect=response) as get:
                result=health()
        self.assertEqual(result['etat'],'LECTURE_PARTIELLE')
        self.assertEqual(result['workflows']['illyadera_publication_centrale.yml']['etat'],'ACCES_NON_CONFIRME')
        self.assertEqual(result['workflows']['anecdotes_bd_phototheque.yml']['etat'],'AUCUNE_EXECUTION_TERMINEE_VISIBLE')
        self.assertEqual(get.call_count,len(EXPECTED)+len(MANUAL))
