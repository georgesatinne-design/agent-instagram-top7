import datetime as dt
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from media_integrite import atomic_bytes,valid_cover,read_photo_cache,save_png
from sources.couvertures import bede_catalog_pages,match_catalog,download_cover,cover_path
from anecdotes_auto import recherche_images as ri

class MediaIntegrityTests(unittest.TestCase):
    def test_atomic_and_cover_repair(self):
        with tempfile.TemporaryDirectory() as td:
            book={'rang':1,'titre':'Gaston Tome 23'}
            path=cover_path(td,book['titre'])
            atomic_bytes(path,b'corrupt')
            self.assertFalse(valid_cover(path))
            out=io.BytesIO();Image.new('RGB',(300,450),'red').save(out,'JPEG')
            class Response:
                url='https://cdn.bede.fr/23.jpg'
                content=out.getvalue()
                headers={'Content-Type':'image/jpeg'}
                def raise_for_status(self):pass
            ok,_=download_cover(book,{1:{'url':Response.url,'reference':'Gaston Tome 23'}},td,getter=lambda *a,**k:Response())
            self.assertTrue(ok)
            self.assertTrue(valid_cover(path))
            self.assertFalse(list(Path(td).glob('*.tmp')))
    def test_truncated_png_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'cover.png'
            save_png(Image.new('RGB',(300,450),'red'),p)
            self.assertTrue(valid_cover(p))
            p.write_bytes(p.read_bytes()[:80])
            self.assertFalse(valid_cover(p))
    def test_calendar_catalogue(self):
        pages=bede_catalog_pages(dt.date(2027,1,1))
        self.assertIn('https://www.bede.fr/sorties-bd-janvier-2027',pages)
        self.assertFalse(any('2026' in p for p in pages))
    def test_duplicate_does_not_hide_ambiguity(self):
        a={'alt':'Gaston Tome 23','url':'https://cdn.bede.fr/a.jpg'}
        b=dict(a,url='https://cdn.bede.fr/b.jpg')
        self.assertEqual(match_catalog([{'rang':1,'titre':'Gaston Tome 23'}],[a,a,b]),{})
    def test_bad_photo_proof_and_corrupt_search_cache(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=root/'photo.jpg';proof=root/'photo.json'
            p.write_bytes(b'not an image')
            proof.write_text(json.dumps({'licence':'CC0','sha256':hashlib.sha256(p.read_bytes()).hexdigest()}))
            self.assertIsNone(read_photo_cache(p,proof))
            key=hashlib.sha256(b'commons|query').hexdigest()[:24]
            cache=root/'recherches'/(key+'.json')
            atomic_bytes(cache,b'broken json')
            with patch.object(ri,'_requetes_faites',0),patch.object(ri,'_commons_results',return_value=[]) as fetch:
                self.assertEqual(ri._cached_search('commons','query',None,root),[])
                self.assertEqual(ri._cached_search('commons','query',None,root),[])
                self.assertEqual(fetch.call_count,1)
