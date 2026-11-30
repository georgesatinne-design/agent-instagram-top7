import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from anecdotes_auto import stock_images as stock
from anecdotes_auto.catalogue import write, read

class StockFreshnessTests(unittest.TestCase):
    def test_expired_stock_not_counted_when_no_attempt_allowed(self):
        now = dt.datetime(2026, 11, 29, tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            manifest = state / 'stock.json'
            write(manifest, {'old': {'statut': 'PRET', 'date_controle':
                (now - dt.timedelta(days=22)).isoformat()}})
            with patch.multiple(stock, STATE=state, STOCK=manifest,
                                bank=lambda: [{'id': 'old'}],
                                editorial_eligible=lambda f: True,
                                limiter_cache_images=lambda: 0), \
                 patch('anecdotes_auto.catalogue.CONFIG', {'stock_validite_jours': 21}), \
                 patch('anecdotes_auto.catalogue.topic', return_value='example'), \
                 patch('anecdotes_auto.qualite_editoriale.score', return_value=1), \
                 patch('anecdotes_auto.catalogue.curated_proofs', return_value=False), \
                 patch('anecdotes_auto.catalogue.independent_proofs', return_value=False), \
                 patch('anecdotes_auto.stock_reutilisable.restore', return_value=True):
                report = stock.preparer_stock(limit=0, now=now)
            self.assertEqual(report['prets_en_stock'], 0)
            self.assertEqual(read(manifest)['old']['statut'], 'A_REVALIDER')

    def test_implicit_restore_rejects_expired_manifest(self):
        from anecdotes_auto.stock_reutilisable import restore
        from anecdotes_auto.catalogue import fingerprint
        now=dt.datetime(2026,11,29,tzinfo=dt.timezone.utc)
        fact={'id':'example','fait':'Example','contexte':'Context','detail':'Detail'}
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)
            write(state/'stock_photos_verifiees.json', {'example':{
                'statut':'PRET','date_controle':(now-dt.timedelta(days=30)).isoformat(),
                'empreinte_fait':fingerprint(fact),'medias':[]}})
            with patch('anecdotes_auto.stock_reutilisable.pack') as pack:
                self.assertIsNone(restore(fact,state,now=now))
                pack.assert_not_called()
