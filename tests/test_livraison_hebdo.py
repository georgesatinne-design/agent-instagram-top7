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

    @unittest.skipUnless(os.getenv('ILLYADERA_ESSAI_HEBDO'),'Atelier de qualification privé requis')
    def test_bandeaux_et_legende_bd_reconstituee(self):
        from PIL import Image,ImageDraw,ImageChops
        from visual_top7 import DESIGN,font,render_top7,style_for_category
        root=Path(os.environ['ILLYADERA_ESSAI_HEBDO'])
        folder=root/'sorties/hebdomadaire/2026-12-18/edistat_2026-12-06'
        data=json.loads((folder/'snapshot_bd_verifie.json').read_text())
        self.assertEqual(data['source'],'Edistat')
        self.assertEqual(data['nature_classement'],'BD_HORS_MANGA_TOP200')
        style,_=style_for_category('BD',json.loads(DESIGN.read_text()))
        label=Image.new('RGB',(890,39),style['violet'])
        ImageDraw.Draw(label).text((0,0),'BD HORS MANGA • TOP 7 RECONSTITUÉ',
                                   font=font(32,True),fill=style['jaune'])
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            render_top7(data,out,folder/'BD/couvertures')
            exported=json.loads((out/'classement_donnees.json').read_text())
            self.assertEqual(exported['nature_classement'],data['nature_classement'])
            caption=(out/'legende_instagram.txt').read_text()
            self.assertIn('Classement reconstitué hors mangas',caption.splitlines()[0])
            self.assertIn('Top 200 général',caption)
            self.assertNotIn('gfk',caption.lower())
            pages=json.loads((out/'post_manifest.json').read_text())['pages']
            self.assertEqual(len(pages),8)
            for name in pages:
                with Image.open(out/name) as image:
                    band=image.crop((34,1267,924,1306)).convert('RGB')
                    self.assertIsNone(ImageChops.difference(band,label).getbbox(),name)
        panel=folder.parent/'initial'
        original=json.loads((panel/'snapshot_bd_verifie.json').read_text())
        self.assertIn('GfK',original['source'])
        self.assertNotEqual(original.get('nature_classement'),data['nature_classement'])
        self.assertNotIn('reconstitu',(panel/'BD/legende_instagram.txt').read_text().lower())
        expected=Image.new('RGB',label.size,style['violet'])
        ImageDraw.Draw(expected).text((0,0),'TOP DES VENTES • BD',font=font(32,True),fill=style['jaune'])
        old_pages=json.loads((panel/'BD/post_manifest.json').read_text())['pages']
        self.assertEqual(len(old_pages),8)
        for name in old_pages:
            with Image.open(panel/'BD'/name) as image:
                band=image.crop((34,1267,924,1306)).convert('RGB')
                self.assertIsNone(ImageChops.difference(band,expected).getbbox(),name)
