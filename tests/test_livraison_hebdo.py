import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path
from autonomie.memoire import Memory
from autonomie.references import candidats,panorama,Veille
from autonomie.recherche import suivre_indice

class Hebdo(unittest.TestCase):
    def test_citations(self):
        origin='https://edition.fr/news'
        links=['https://edition.fr/dossier','https://127.0.0.1/test','https://instagram.com/post',
               'https://ailleurs.fr/login','https://ailleurs.fr/dossier']
        page='<article><p>'+''.join(f'<a href="{u}">lien</a>' for u in links)+'</p></article>'
        self.assertEqual(list(candidats(page,origin)),links[-1:])

    def test_flux_sans_preuve(self):
        with tempfile.TemporaryDirectory() as d:
            m=Memory(Path(d)/'m')
            article=dict(body='texte',date='2026-12-12',title='Crazy Quilt Gotham',theme='COMICS',url='https://edition.fr/news')
            def reader(url):
                if url.endswith('feed'):
                    return b'<rss><channel><item><title>Crazy Quilt Gotham</title><link>https://ailleurs.fr/article</link><pubDate>Sat, 12 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>'
                raise OSError()
            result=panorama([article],dt.date(2026,12,14),Veille(m,reader=reader),['https://ailleurs.fr/feed'])
            self.assertEqual(result,dict(flux_lus=1,titres_dates=1,documents=0))
            self.assertNotIn('documents_concordants',article)

    def test_indice_en_memoire(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'m'
            visits={'https://www.institut-goscinny.org/prix/':dict(indices=[dict(noms=['Fabienne Blanchut','Catherine Locandro'])])}
            memory=Memory(path)
            self.assertEqual(suivre_indice(memory,visits,lambda q:[]),0)
            memory.save()
            self.assertIsNone(suivre_indice(Memory(path),visits,self.fail))

    @unittest.skipUnless(os.getenv('ILLYADERA_ESSAI_HEBDO'),'Atelier de qualification privé requis')
    def test_documents_reels(self):
        from autonomie.concordance import verifier,document
        from sources.edistat import comparer
        root=Path(os.environ['ILLYADERA_ESSAI_HEBDO'])
        for day in (14,15,17,18):
            folder=root/'sorties/validation'/f'2026-12-{day}'
            row=json.loads((folder/'validation.json').read_text())
            verifier(root,row,json.loads((folder/'actualites.json').read_text()) if day==14 else None)
            if day==15:
                proof=json.loads((root/row['dossier']).parent.joinpath('preuves_manga.json').read_text())
                raw=document(root,proof['controle_edistat']['page_sha256'])
                period=['2026-11-30','2026-12-06']
                rows=comparer(raw,period,proof)
                self.assertEqual(len(rows),200)
                self.assertEqual(rows[62]['rang_general_livres'],62)
                proof['rangs_generaux'][0]['ean']=rows[1]['ean']
                with self.assertRaises(ValueError):comparer(raw,period,proof)
