import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

from anecdotes_auto import run,stock_images,controle_workflow
from anecdotes_auto.catalogue import bank,read,write,fingerprint
from anecdotes_auto.stock_reutilisable import fresh_record
from buffer_budget import BufferCooldown

NOW=dt.datetime(2026,12,8,8,tzinfo=dt.timezone.utc)

class ReserveCooldownTests(unittest.TestCase):
    def test_cooldown_does_not_assign_slots_or_mutate_registry(self):
        with tempfile.TemporaryDirectory() as td:
            state=Path(td);reg=state/'programmes.json';report=state/'reports'
            before={'2026-12-09':{'etat':'PROGRAMME','fact_id':'test'}}
            write(reg,before);write(report/'PLAN_BUFFER.json',[{'stale':True}])
            buffer=Mock();buffer.list_scheduled.side_effect=BufferCooldown('fixture')
            with patch.object(run,'REGISTRY',reg),patch.object(run,'REPORT',report),patch.object(stock_images,'preparer_stock',return_value={'prets_en_stock':2,'stock_cible':10}) as reserve:
                result=run.prepare('fixture/repo',now=NOW,buffer=buffer,collect=False)
                reserve.assert_called_once_with(limit=4,now=NOW)
                self.assertEqual(result['etat'],'DIFFERE_QUOTA_BUFFER')
                self.assertEqual(read(reg),before)
                self.assertEqual(read(report/'PLAN_BUFFER.json'),[])
                self.assertEqual(controle_workflow.inspect_reports(report),([],[],0))
                self.assertIn('différée',controle_workflow.render_summary([],[],0,deferred=True))
                with self.assertRaises(RuntimeError):run.send(now=NOW,buffer=buffer)
            buffer.list_scheduled.assert_called_once()
            buffer.call.assert_not_called();buffer.create.assert_not_called();buffer.delete_own.assert_not_called()

    def test_cooldown_reports_dont_hide_an_error(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            write(p/'ETAT.json',{'statut':'DIFFERE_QUOTA_BUFFER','evaluation_reprises':'NON_EFFECTUEE','remplacements_non_effectues':0,'erreurs':[]})
            write(p/'REPRISES_A_FAIRE.json',[])
            write(p/'RESULTATS_BUFFER.json',{'etat':'DIFFERE_QUOTA_BUFFER','programmes':[{'id':'unexpected'}],'erreurs':[]})
            self.assertTrue(controle_workflow.inspect_reports(p)[0])

    def test_expired_ready_stock_is_not_counted_even_without_attempts(self):
        fact=next(f for f in bank() if run.editorial_eligible(f))
        with tempfile.TemporaryDirectory() as td:
            state=Path(td);path=state/'stock.json'
            write(path,{fact['id']:{'statut':'PRET','date_controle':(NOW-dt.timedelta(days=40)).isoformat()}})
            with patch.object(stock_images,'STOCK',path),patch.object(stock_images,'STATE',state),patch.object(stock_images,'bank',return_value=[fact]),patch.object(stock_images,'limiter_cache_images',return_value=0):
                result=stock_images.preparer_stock(limit=0,now=NOW)
            self.assertEqual(result['prets_en_stock'],0)
            self.assertEqual(result['deficit'],10)
            self.assertEqual(read(path)[fact['id']]['statut'],'A_REVALIDER')

    def test_duplicate_and_already_reserved_facts_do_not_inflate_stock(self):
        fact=next(f for f in bank() if run.editorial_eligible(f))
        alias=dict(fact,id='alias-fixture')
        with tempfile.TemporaryDirectory() as td:
            state=Path(td);path=state/'stock.json'
            with patch.object(stock_images,'STOCK',path),patch.object(stock_images,'STATE',state),patch.object(stock_images,'bank',return_value=[fact,alias]),patch.object(stock_images,'editorial_eligible',return_value=True),patch.object(stock_images,'limiter_cache_images',return_value=0):
                self.assertEqual(stock_images.preparer_stock(limit=0,now=NOW)['nombre_en_banque'],1)
                write(state/'programmes.json',{'2026-12-09':{'etat':'LIBERATION_A_VERIFIER','fact_id':fact['id'],'empreinte_fait':fingerprint(fact)}})
                self.assertEqual(stock_images.preparer_stock(limit=0,now=NOW)['nombre_en_banque'],0)

    def test_future_and_naive_dates_not_fresh(self):
        for date in ((NOW+dt.timedelta(days=1)).isoformat(),'2026-12-07T08:00:00','invalid'):
            self.assertFalse(fresh_record({'date_controle':date},NOW))

    def test_workflow_only_sends_after_real_preparation(self):
        path=Path(__file__).resolve().parents[1]/'.github/workflows/anecdotes_bd_auto.yml'
        self.assertIn("if: steps.preparation.outputs.publication_ready == 'true'",path.read_text())
