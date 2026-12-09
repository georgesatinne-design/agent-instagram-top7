import datetime as dt
import tempfile,unittest,hashlib
from pathlib import Path
from PIL import Image,ImageDraw
import random
from anecdotes_auto.decouverte_directe import extract,run,organization
from anecdotes_auto.catalogue import write,read,independent_proofs
from anecdotes_auto.stock_reutilisable import pack,restore
from unittest.mock import patch
NOW=dt.datetime(2026,11,29,tzinfo=dt.timezone.utc)
URL1='https://www.citebd.org/example'
URL2='https://www.bnf.fr/fr/example'
HTML='<main><p>The comic character Hero Example was named after Person Example.</p><p>Hero Example was created by Author Example.</p><p>Hero Example first appeared in 1938.</p></main>'
class AutonomousDiscoveryTests(unittest.TestCase):
    def test_requires_three_assertions_and_refuses_uncertainty(self):
        self.assertEqual(len(extract(HTML,URL1,NOW)),1)
        self.assertEqual(extract(HTML.replace('first appeared in 1938','appeared somewhere'),URL1,NOW),[])
        self.assertEqual(extract(HTML.replace('was named after','was not named after'),URL1,NOW),[])
        self.assertEqual(extract(HTML, 'https://example.com/test',NOW),[])
    def test_discover_across_cycles_without_index(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);state=root/'state';state.mkdir()
            write(state/'pistes_editoriales.json',{'pistes':[{'url':URL1}]})
            with patch('anecdotes_auto.decouverte_directe.SOURCES',{'points_entree_editoriaux':[]}):
                first=run(session=object(),now=NOW,state=state,root=root,fetch_html=lambda *a:HTML)
                self.assertEqual(first['nouveaux'],0)
                write(state/'pistes_editoriales.json',{'pistes':[{'url':URL2}]})
                second=run(session=object(),now=NOW+dt.timedelta(hours=8),state=state,root=root,fetch_html=lambda *a:HTML.replace('<main>','<main><h1>Archive indépendante</h1>'))
                self.assertEqual(second['nouveaux'],1)
                self.assertTrue(independent_proofs(read(state/'decouvertes.json')['faits'][0]))
    def test_conflicting_third_assertion(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);state=root/'state';state.mkdir()
            write(state/'pistes_editoriales.json',{'pistes':[{'url':URL1},{'url':URL2}]})
            with patch('anecdotes_auto.decouverte_directe.SOURCES',{'points_entree_editoriaux':[]}):
                result=run(session=object(),now=NOW,state=state,root=root,fetch_html=lambda u,*a:HTML if u==URL1 else HTML.replace('1938','1939'))
            self.assertEqual(result['nouveaux'],0)
        self.assertEqual(organization('https://gallica.bnf.fr/test'),organization(URL2))
    def test_prepared_stock_reuse_and_corruption(self):
        fact=extract(HTML,URL1,NOW)[0]
        with tempfile.TemporaryDirectory() as td:
            state=Path(td);files=[];proofs=[]
            for page,color in [(1,'red'),(3,'green'),(4,'blue')]:
                p=state/f'{page}.jpg';im=Image.new('RGB',(420,420),'white');draw=ImageDraw.Draw(im)
                rng=random.Random(page)
                for _ in range(75):
                    x,y=rng.randrange(370),rng.randrange(370)
                    draw.rectangle((x,y,x+40,y+40),fill=tuple(rng.randrange(256) for _ in range(3)))
                im.save(p)
                proof={'page':page,'fact_id':fact['id'],'pertinence':'Archive du sujet','url_commons':URL1+str(page),'licence':'CC0','sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'illustration_IA':False}
                write(p.with_suffix('.json'),proof);files.append(p);proofs.append(proof)
            packed=pack(fact,files,proofs,state)
            self.assertIsNotNone(packed)
            record={'statut':'PRET',**packed}
            self.assertIsNotNone(restore(fact,state,record))
            files[0].write_bytes(b'bad')
            self.assertIsNone(restore(fact,state,record))
