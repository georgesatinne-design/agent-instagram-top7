import tempfile,unittest
from pathlib import Path
from reel_autonomous_cycle import cycle,BudgetExpired
class CycleTests(unittest.TestCase):
    def row(self,id):return {'id':id,'status':'QUALIFY','theme':'COULISSES','archives':[1]}
    def test_failed_subject_replaced_same_category_until_delivery(self):
        rows=[self.row(x) for x in ('asterix-a','tintin-a','verbeek-bd-a-retourner','mccay-a')]
        ledger={'version':1,'entries':[],'publication_allowed':False};calls=[]
        def work(root,out,row):
            fid=row['id'];calls.append(fid)
            if fid=='asterix-a':raise ValueError('rédaction échouée')
            return {'id':fid,'status':'PREVIEW_AVAILABLE','sha256':'a'*64}
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            result=cycle(out,out,rows,ledger,2,work=work,minutes=3,max_candidates=4)
            self.assertEqual(calls,['asterix-a','tintin-a','verbeek-bd-a-retourner'])
            self.assertEqual(len(result['films']),2)
            self.assertEqual(result['results'][0]['slot'],result['results'][1]['slot'])
            self.assertTrue((out/'autonomous_report.json').is_file())
    def test_budget_failure_does_not_count_or_block_next_candidate(self):
        rows=[self.row(x) for x in ('asterix-a','tintin-a')]
        def work(root,out,row):
            if row['id']=='asterix-a':raise BudgetExpired('timeout')
            return {'id':row['id'],'status':'PREVIEW_AVAILABLE','sha256':'b'*64}
        with tempfile.TemporaryDirectory() as td:
            result=cycle(Path(td),Path(td),rows,{'entries':[]},1,work=work,minutes=3,max_candidates=2)
            self.assertEqual(result['films'][0]['id'],'tintin-a')
    def test_no_success_is_not_delivery(self):
        with tempfile.TemporaryDirectory() as td:
            def work(*args):raise ValueError('aucune preuve')
            result=cycle(Path(td),Path(td),[self.row('asterix-a')],{'entries':[]},1,work=work,minutes=3,max_candidates=2)
            self.assertFalse(result['films'])
