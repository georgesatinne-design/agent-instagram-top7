import tempfile,unittest,hashlib
from pathlib import Path
from PIL import Image
from reel_lab_supply import save_verified,select_research
class SupplyTests(unittest.TestCase):
    def test_authentic_rights_only(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=root/'archive.jpg';Image.new('RGB',(250,250),'white').save(p)
            proof={'fact_id':'asterix-test','illustration_IA':False,'licence':'CC0','url_commons':'https://example.org/archive','pertinence':'archive de test','sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
            self.assertEqual(save_verified(root,'asterix-test',[p],[proof]),1)
            self.assertEqual(save_verified(root,'asterix-test',[p],[{**proof,'licence':'inconnue'}]),0)
            self.assertEqual(save_verified(root,'asterix-test',[p],[{**proof,'fact_id':'different'}]),0)
    def test_research_priorities(self):
        def row(id,records=True):return {'id':id,'status':'RESEARCH','records':[{}] if records else [],'archives':[],'theme':'COULISSES'}
        result,_=select_research([row('asterix-a'),row('asterix-b'),row('tintin-a',False),row('mccay-a')],{'entries':[]},3)
        self.assertEqual([x['id'] for x in result],['asterix-a','mccay-a'])
