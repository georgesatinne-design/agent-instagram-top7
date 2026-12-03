import unittest
from reel_cinema_stock import TARGET,next_category,stock_status,record
class CinemaStockTests(unittest.TestCase):
    def manifest(self):return {'version':1,'target':dict(TARGET),'entries':[],'attempts':[],'publication_allowed':False}
    def entry(self,i,status,category='popular'):
        return {'id':str(i),'status':status,'category':category,'artifact_id':i,'sha256':'a'*64,'path':str(i)+'/film_cinema.mp4'}
    def test_exact_target(self):self.assertEqual(sum(TARGET.values()),20)
    def test_pending_never_ready(self):
        s=self.manifest();s['entries']=[self.entry(1,'AWAITING_REVIEW'),self.entry(2,'USED'),self.entry(3,'REJECTED')]
        q=stock_status(s,lambda x:True);self.assertEqual(q['ready_total'],0);self.assertEqual(q['pending_total'],1)
    def test_expired_artifact_not_counted(self):
        s=self.manifest();s['entries']=[self.entry(1,'APPROVED_READY')]
        self.assertEqual(stock_status(s,lambda x:False)['ready_total'],0)
    def test_bootstrap_limit(self):
        s=self.manifest();s['entries']=[self.entry(i,'AWAITING_REVIEW') for i in range(1,4)]
        self.assertIsNone(next_category(s,lambda x:True)[0])
    def test_full_stock_stops(self):
        s=self.manifest()
        for k,n in TARGET.items():
            for _ in range(n):
                e=self.entry(len(s['entries'])+1,'APPROVED_READY',k);e['approval']={'owner_confirmed':True};s['entries'].append(e)
        self.assertEqual(next_category(s,lambda x:True)[2],'STOCK_OR_REVIEW_QUEUE_FULL')
    def test_record_never_self_approves(self):
        s=record(self.manifest(),{'status':'AWAITING_REVIEW','run_id':'1','id':'test','category':'popular','sha256':'a'*64,'path':'test/film_cinema.mp4','review_status':'READY_FOR_HUMAN_REVIEW'},123)
        self.assertEqual(s['entries'][0]['status'],'AWAITING_REVIEW')
