import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from pilotage_illyadera import documentary_health

class DocumentaryHealthTests(unittest.TestCase):
    def test_reports(self):
        now=dt.datetime(2026,11,29,18,tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            state=root/'anecdotes_state'
            state.mkdir()
            self.assertEqual(documentary_health(root,now)['phototheque']['etat'],'INCONNU')
            path=state/'stock_photos_rapport.json'
            for age,ready,expected in [(2,3,'RESERVE_INSUFFISANTE'),(2,10,'OBJECTIF_ATTEINT'),(41,10,'RAPPORT_ANCIEN')]:
                path.write_text(json.dumps({'date':(now-dt.timedelta(hours=age)).isoformat(),'prets_en_stock':ready,'stock_cible':10}))
                self.assertEqual(documentary_health(root,now)['phototheque']['etat'],expected)
            (state/'collecte_rapport.json').write_text(json.dumps({'controle_date_utc':now.isoformat(),'decouverte_directe':{'nouveaux':0},'decouverte_structuree':{'nouveaux':0,'statut':'INDEX_INDISPONIBLE'}}))
            self.assertEqual(documentary_health(root,now)['decouverte']['index'],'INDEX_INDISPONIBLE')
            path.write_text('invalid json')
            self.assertEqual(documentary_health(root,now)['phototheque']['etat'],'INCONNU')

class CoordinationHealthTests(unittest.TestCase):
    def test_waiting_and_running_are_distinct(self):
        from pilotage_illyadera import inspect_runs, coordination_health
        now=dt.datetime(2026,11,30,1,tzinfo=dt.timezone.utc)
        runs=[{'id':1,'status':'completed','conclusion':'success','created_at':'2026-11-30T00:00:00Z'},
              {'id':2,'status':'queued','created_at':'2026-11-30T00:40:00Z'},
              {'id':3,'status':'in_progress','created_at':'2026-11-30T00:10:00Z'}]
        result=inspect_runs(runs,36,now)
        self.assertEqual(result['en_cours'],2)
        self.assertEqual(result['file_attente'],1)
        self.assertEqual(result['attente_active_max_s'],1200)
        report=coordination_health({'stories_illyadera.yml':result})
        self.assertEqual(report['alertes'],[{'workflow':'stories_illyadera.yml','motif':'ATTENTE_PROLONGEE','secondes':1200}])

    def test_visibility_and_manual_workflows(self):
        from pilotage_illyadera import coordination_health
        result=coordination_health({'stories_illyadera.yml':{'etat':'ACCES_NON_CONFIRME'},
                                    'validation.yml':{'etat':'A_CONTROLER'}})
        self.assertEqual(result['alertes'],[{'workflow':'stories_illyadera.yml','motif':'VISIBILITE_INSUFFISANTE'}])
        self.assertEqual(coordination_health({})['etat'],'INCONNU')

    def test_healthy_agent(self):
        from pilotage_illyadera import coordination_health
        self.assertEqual(coordination_health({'stories_illyadera.yml':{'etat':'OK','attente_active_max_s':40}})['etat'],'AUCUNE_ALERTE_VISIBLE')

class RankingHealthTests(unittest.TestCase):
    def test_missing_receipts_and_normal_state(self):
        from unittest.mock import patch
        from pilotage_illyadera import ranking_health
        now=dt.datetime(2026,11,30,tzinfo=dt.timezone.utc)
        with patch('continuite_editoriale.check_slots',return_value={'alertes':[{'format':'MANGA','etat':'CRENEAU_SANS_RECU'}],'limite':'Reçus uniquement'}):
            self.assertEqual(ranking_health('.',now)['etat'],'CONTROLE_REQUIS')
        with patch('continuite_editoriale.check_slots',return_value={'alertes':[],'limite':'Reçus uniquement'}):
            self.assertEqual(ranking_health('.',now)['etat'],'AUCUNE_ALERTE_VISIBLE')
        with patch('continuite_editoriale.check_slots',side_effect=OSError):
            self.assertEqual(ranking_health('.',now)['etat'],'CONTROLE_NON_CONFIRME')

class InvalidRunTests(unittest.TestCase):
    def test_invalid_records_do_not_hide_valid_runs(self):
        from pilotage_illyadera import inspect_runs, coordination_health
        now=dt.datetime(2026,12,12,tzinfo=dt.timezone.utc)
        runs=[None, {}, {'id':2,'created_at':'invalid'}, {'id':3,'created_at':now.isoformat(),'status':'completed','conclusion':'success'}]
        result=inspect_runs(runs,36,now)
        self.assertEqual(result['enregistrements_invalides'],3)
        self.assertEqual(result['run_id'],3)
        self.assertIn('DONNEES_EXECUTION_INVALIDES',[a['motif'] for a in coordination_health({'stories_illyadera.yml':result})['alertes']])
