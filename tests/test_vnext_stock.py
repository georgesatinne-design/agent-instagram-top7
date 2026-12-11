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
                                limiter_cache_images=lambda **kwargs: 0), \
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

    def test_manifest_cannot_change_license_or_reuse_notice(self):
        import hashlib
        from PIL import Image
        from anecdotes_auto.stock_reutilisable import pack
        fact={'id':'example','fait':'Example','contexte':'Context'}
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)
            files=[];proofs=[]
            for page,color in [(1,'red'),(3,'green'),(4,'blue')]:
                p=state/f'{page}.jpg'
                Image.new('RGB',(420,420),color).save(p)
                proof={'page':page,'fact_id':'example','pertinence':'Archive du sujet',
                       'url_commons':f'https://commons.wikimedia.org/wiki/File:Example{page}.jpg',
                       'licence':'CC0','sha256':hashlib.sha256(p.read_bytes()).hexdigest(),
                       'illustration_IA':False}
                write(p.with_suffix('.json'),proof)
                files.append(p);proofs.append(proof)
            self.assertIsNotNone(pack(fact,files,proofs,state))
            altered=[dict(p) for p in proofs]
            altered[0]['licence']='Autre licence'
            self.assertIsNone(pack(fact,files,altered,state))
            altered=[dict(p) for p in proofs]
            altered[0]['illustration_IA']=True
            self.assertIsNone(pack(fact,files,altered,state))
            altered=[dict(p) for p in proofs]
            altered[1]['url_commons']=altered[0]['url_commons']
            write(files[1].with_suffix('.json'),altered[1])
            self.assertIsNone(pack(fact,files,altered,state))

    def test_cache_eviction_prefers_unused_images(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            old=root/'old.jpg'
            new=root/'new.jpg'
            for p in (old,new):
                p.write_bytes(b'photo')
                p.with_suffix('.json').write_text('{}')
            os.utime(old,(100,100))
            os.utime(new,(200,200))
            self.assertEqual(stock.limiter_cache_images(root,max_photos=1,protected=[old]),1)
            self.assertTrue(old.exists())
            self.assertFalse(new.exists())
            self.assertFalse(new.with_suffix('.json').exists())
            self.assertEqual(stock.limiter_cache_images(root,max_photos=0,protected=[old]),1)
            self.assertFalse(old.exists())

    def test_explicit_restore_rejects_expired_manifest(self):
        from anecdotes_auto.stock_reutilisable import restore
        from anecdotes_auto.catalogue import fingerprint
        now=dt.datetime.now(dt.timezone.utc)
        fact={'id':'example','fait':'Example','contexte':'Context','detail':'Detail'}
        record={'statut':'PRET','date_controle':(now-dt.timedelta(days=30)).isoformat(),'empreinte_fait':fingerprint(fact),'medias':[]}
        with tempfile.TemporaryDirectory() as tmp, patch('anecdotes_auto.stock_reutilisable.pack') as pack:
            self.assertIsNone(restore(fact,Path(tmp),record))
            pack.assert_not_called()
