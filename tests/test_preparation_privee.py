import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import preparation_privee as prive


class PreparationPrivee(unittest.TestCase):
    def test_stockage_prive_uniquement(self):
        with tempfile.TemporaryDirectory() as td,patch.object(prive,'ROOT',Path(td)):
            data=b'original'
            url='https://example.org/a.jpg'
            self.assertIsNone(prive.conserver(data,url))
            with patch.object(prive,'_active',True):
                for i in range(2):
                    self.assertEqual(prive.conserver(data,url),hashlib.sha256(data).hexdigest())
                with self.assertRaises(ValueError):prive.conserver(data,'file:///tmp/test')
            self.assertEqual(len(list(Path(td).rglob('*.bin'))),1)
            notice=json.loads(next(Path(td).rglob('*.json')).read_text())
            self.assertFalse(notice['diffusion'])
            self.assertEqual(notice['licence'],prive.INCONNU)

    def test_photo_sans_licence_et_refus_ia(self):
        from anecdotes_auto.photos_reelles import _license,PhotosIndisponibles
        with patch.object(prive,'_active',True):
            self.assertEqual(_license({},'Photo.jpg',{}),prive.INCONNU)
            with self.assertRaises(PhotosIndisponibles):_license({},'AI-generated art.jpg',{})
        with self.assertRaises(PhotosIndisponibles):_license({},'Photo.jpg',{})

    def test_fermeture_transport_et_checkout(self):
        from reseau_illyadera import graphql_request
        import requests
        with tempfile.TemporaryDirectory() as td,patch.object(prive,'ROOT',Path(td)),patch.object(Path,'cwd',return_value=Path(td)):
            (Path(td)/'.git').write_text('gitdir: interdit')
            with self.assertRaises(RuntimeError):prive.ouvrir()
        with patch.object(prive,'_active',True),patch('requests.post') as post:
            with self.assertRaises(requests.RequestException):
                graphql_request(post,'https://api.buffer.com',query='query Posts { posts }')
            post.assert_not_called()

    def test_liens_archives_sans_promotion_ni_lecture_reseau(self):
        from autonomie.memoire import Memory
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as td,patch.object(prive,'ROOT',Path(td)),patch.object(prive,'_active',True):
            source='https://www.bnf.fr/fr/recherche'
            url='https://www.citebd.org/actualites/archives-de-la-bande-dessinee'
            text='<html><main><p><a href="'+url+'">Les archives de la bande dessinée</a></p></main></html>'
            prive.conserver(text.encode(),source,nature='source_actualites')
            m=Memory(Path(td)/'autonomie.json')
            with patch('requests.sessions.Session.send') as send:
                self.assertEqual(prive.relier(m),1)
                self.assertEqual(prive.relier(m),0)
                send.assert_not_called()
            self.assertEqual(m.leads('DOCUMENTS'),[url])
            self.assertFalse(m.data['actions'])
