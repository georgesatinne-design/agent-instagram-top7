import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from buffer_budget import BufferCooldown
from reconciliation_auto import run,save_json
from marketing_decisions import priorities

NOW=dt.datetime(2026,12,8,8,tzinfo=dt.timezone.utc)
class OfflineAuditTests(unittest.TestCase):
    def test_quota_preserves_receipts_and_explicitly_defers(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            registry=root/'anecdotes_state'/'programmes.json'
            intent=root/'anecdotes_state'/'intentions_tops.json'
            path=root/'marketing_state'/'coherence_buffer.json'
            save_json(registry,{'old':{'etat':'PROGRAMME'}})
            save_json(intent,{'old':{'etat':'CREATION_EN_COURS'}})
            save_json(path,{'date_utc':'2026-12-07T10:00:00+00:00','coherence':{'etat':'AUCUN_ECART_SUR_RECUS_CONTROLES'}})
            b=Mock();b.list_scheduled.side_effect=BufferCooldown('fixture')
            with patch('reconciliation_auto.reconcile_tops') as tops,patch('reconciliation_auto.reconcile_anecdotes') as anecdotes:
                result=run(root=root,buffer=b,now=NOW)
                self.assertEqual(result['etat'],'DIFFERE_QUOTA_BUFFER')
                self.assertEqual(result['derniere_lecture_confirmee_utc'],'2026-12-07T10:00:00+00:00')
                self.assertEqual(result['coherence']['etat'],'LECTURE_NON_EFFECTUEE')
                self.assertNotIn('plafond_depasse',result)
                self.assertIsNone(result['diffusion']['alertes'])
                self.assertEqual(json.loads(registry.read_text()),{'old':{'etat':'PROGRAMME'}})
                self.assertEqual(json.loads(intent.read_text()),{'old':{'etat':'CREATION_EN_COURS'}})
                tops.assert_not_called();anecdotes.assert_not_called()
                again=run(root=root,buffer=b,now=NOW+dt.timedelta(hours=1))
                self.assertEqual(again['derniere_lecture_confirmee_utc'],result['derniere_lecture_confirmee_utc'])
            b.call.assert_not_called();b.delete_own.assert_not_called()
    def test_other_read_errors_not_disguised_as_cooldown(self):
        with tempfile.TemporaryDirectory() as td:
            b=Mock();b.list_scheduled.side_effect=RuntimeError('unexpected')
            with self.assertRaises(RuntimeError):run(root=td,buffer=b,now=NOW)
    def test_marketing_does_not_treat_deferred_report_as_fresh(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'report.json'
            save_json(path,{'etat':'DIFFERE_QUOTA_BUFFER','date_utc':NOW.isoformat(),'coherence':{'etat':'LECTURE_NON_EFFECTUEE'}})
            result=priorities({'status':'ACCES_METRIQUES_NON_CONFIRME'},path,NOW)
            self.assertFalse(result['audit_buffer_frais'])
            self.assertIn('ATTENDRE_FIN_QUOTA_BUFFER_SANS_RELANCE',result['actions'])
            self.assertNotIn('RECONCILIER_AVANT_TOUTE_NOUVELLE_MUTATION',result['actions'])
            self.assertNotIn('RETABLIR_MESURES_MARKETING',result['actions'])
