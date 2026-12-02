import unittest
from reel_portfolio_ledger import next_plan,record
class LedgerTests(unittest.TestCase):
    def row(self,id):return {'id':id,'status':'QUALIFY','theme':'COULISSES','archives':[1]}
    def test_deficit_retained_after_partial_delivery(self):
        ledger={'version':1,'entries':[],'publication_allowed':False}
        rows=[self.row(x) for x in ('asterix-a','verbeek-bd-a-retourner','tintin-a','mccay-a')]
        _,p=next_plan(rows,ledger,3)
        self.assertEqual([x['id'] for x in p['slots'] if x['id']],['asterix-a','verbeek-bd-a-retourner','tintin-a'])
        s={'status':'PREVIEWS_AVAILABLE','publication_allowed':False,'films':[{'id':'verbeek-bd-a-retourner','status':'PREVIEW_AVAILABLE','sha256':'a'*64}]}
        n=record(ledger,p,s,12)
        self.assertEqual(n['entries'][0]['slot'],1)
        _,q=next_plan(rows,n,3)
        self.assertEqual(q['slots'][0]['slot'],0)
        self.assertNotIn('verbeek-bd-a-retourner',[x['id'] for x in q['slots']])
        self.assertEqual(record(n,p,s,12),n)
    def test_no_delivery_no_progress(self):
        ledger={'version':1,'entries':[],'publication_allowed':False}
        self.assertEqual(record(ledger,{}, {'status':'NO_VERIFIED_DELIVERY'},1),ledger)
