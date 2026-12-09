import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from anecdotes_auto.stock_images import limiter_cache_images,stock_snapshot
from anecdotes_auto.catalogue import bank,write
from anecdotes_auto.run import editorial_eligible

NOW=dt.datetime(2026,12,8,8,tzinfo=dt.timezone.utc)

class StockInventoryTests(unittest.TestCase):
    def test_purge_protects_ready_files_and_removes_unreferenced(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            protected=root/'ready.jpg';other=root/'other.jpg'
            for p in (protected,other):
                p.write_bytes(b'fixture');p.with_suffix('.json').write_text('{}')
            self.assertEqual(limiter_cache_images(root,max_photos=1,protected=[protected]),1)
            self.assertTrue(protected.exists())
            self.assertTrue(protected.with_suffix('.json').exists())
            self.assertFalse(other.exists())
            self.assertFalse(other.with_suffix('.json').exists())
    def test_protected_files_never_deleted_even_when_over_limit(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'ready.jpg';p.write_bytes(b'fixture')
            self.assertEqual(limiter_cache_images(td,max_photos=0,protected=[p]),0)
            self.assertTrue(p.exists())
    def test_snapshot_does_not_count_invalid_ready_claim_or_write_state(self):
        fact=next(f for f in bank() if editorial_eligible(f))
        with tempfile.TemporaryDirectory() as td:
            state=Path(td);path=state/'stock_photos_verifiees.json'
            write(path,{fact['id']:{'statut':'PRET','date_controle':NOW.isoformat()}})
            before=path.read_bytes()
            result=stock_snapshot(now=NOW,state=state,facts=[fact])
            self.assertEqual(result['prets_en_stock'],0)
            self.assertEqual(result['prets_non_verifiables'],[fact['id']])
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual(list(state.iterdir()),[path])
    def test_snapshot_counts_only_verified_eligible_sets(self):
        fact=next(f for f in bank() if editorial_eligible(f))
        with tempfile.TemporaryDirectory() as td:
            state=Path(td)
            write(state/'stock_photos_verifiees.json',{fact['id']:{'statut':'PRET','date_controle':NOW.isoformat()}})
            with patch('anecdotes_auto.stock_reutilisable.restore_fresh',return_value=([],[])):
                self.assertEqual(stock_snapshot(now=NOW,state=state,facts=[fact])['faits_prets'],[fact['id']])
                write(state/'programmes.json',{'2026-12-09':{'etat':'PROGRAMME','fact_id':fact['id']}})
                self.assertEqual(stock_snapshot(now=NOW,state=state,facts=[fact])['prets_en_stock'],0)

    def test_new_engine_is_not_blocked_by_previous_failures(self):
        from anecdotes_auto.stock_images import attempt_is_deferred,engine_version
        fact={'id':'little-nemo-reves-journal'}
        rec={'statut':'INDISPONIBLE','date_controle':NOW.isoformat(),'echecs':4}
        self.assertFalse(attempt_is_deferred(fact,rec,NOW))
        rec['moteur']=engine_version(fact)
        self.assertTrue(attempt_is_deferred(fact,rec,NOW))
        self.assertFalse(attempt_is_deferred(fact,rec,NOW+dt.timedelta(days=8)))
    def test_existing_engine_keeps_its_backoff(self):
        from anecdotes_auto.stock_images import attempt_is_deferred
        self.assertTrue(attempt_is_deferred({'id':'other'},{'statut':'A_REPORTER','date_controle':NOW.isoformat(),'echecs':0},NOW))
