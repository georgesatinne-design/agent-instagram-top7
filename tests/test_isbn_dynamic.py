import datetime as dt
import json,tempfile,unittest
from pathlib import Path
from isbn_catalogues import extract,pages
from continuite_editoriale import check_slots
from anecdotes_auto.catalogue import write
from anecdotes_auto.decouverte_structuree import enrich
from test_decouverte_structuree import NOW

EAN='9791032723531'
TITLE="Les Carnets de l'apothicaire Tome 17"
URL='https://www.bubblebd.com/test'
class DynamicISBNTests(unittest.TestCase):
    def test_dynamic_any_isbn(self):
        self.assertIn('https://www.abebooks.fr/products/isbn/9782344071120',pages('9782344071120','One Piece T113'))
    def test_structured_and_microdata(self):
        row={'name':TITLE,'gtin13':EAN,'image':'https://media.electre-ng.com/images/exact.jpg'}
        html='<script type="application/ld+json">'+json.dumps(row)+'</script>'
        self.assertEqual(len(extract(html,URL,EAN,TITLE)),1)
        self.assertEqual(extract(html.replace(EAN,'9791032723548'),URL,EAN,TITLE),[])
        self.assertEqual(extract(html.replace('Tome 17','Tome 16'),URL,EAN,TITLE),[])
        html=f'<div itemscope itemtype="https://schema.org/Book"><meta itemprop="name" content="{TITLE}"><meta itemprop="isbn" content="{EAN}"><img itemprop="image" src="https://media.electre-ng.com/images/exact.jpg"></div>'
        self.assertEqual(len(extract(html,URL,EAN,TITLE)),1)
    def test_indexed_image_not_random(self):
        html=f'<main><h1>{TITLE}</h1><p>ISBN {EAN}</p><img src="https://www.bubblebd.com/{EAN}.jpg"><img src="https://www.bubblebd.com/other.jpg"></main>'
        self.assertEqual(len(extract(html,URL,EAN,TITLE)),1)
        self.assertEqual(extract(html.replace(EAN+'.jpg','other.jpg'),URL,EAN,TITLE),[])
    def test_old_reserve_report_not_reused(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);state=root/'state';state.mkdir()
            write(state/'decouverte_structuree_rapport.json',{'jour':NOW.date().isoformat(),'statut':'RESERVE_SUFFISANTE'})
            class Response:
                def raise_for_status(self):pass
                def json(self):return {'results':{'bindings':[]}}
            class Session:
                def get(self,*a,**k):return Response()
            result=enrich(root=root,state=state,now=NOW,session=Session())
            self.assertEqual(result['objectif_nouveaux'],30)
            self.assertEqual(result['nouveaux_doublement_confirmes_inutilises'],0)
    def test_missing_slot_detected(self):
        with tempfile.TemporaryDirectory() as td:
            now=dt.datetime(2026,12,1,9,tzinfo=dt.timezone.utc)
            alerts=check_slots(td,now)['alertes']
            self.assertTrue(any(a['format']=='MANGA' and a['etat']=='CRENEAU_SANS_RECU' for a in alerts))
