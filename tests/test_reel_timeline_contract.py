import unittest
from reel_timeline_contract import compile_tracks
def example():
    m={'assets':[{'id':'other','kind':'archive','sha256':'a'*64}],'regions':{'a':[0,0,.5,1],'b':[.5,0,1,1]}}
    s={'role':'discovery','start':0.,'end':4.,'events':[{'kind':'detail','at':1.5}],
       'captions':[{'start':0.,'text':'Une découverte.'}],
       'edit':[{'from':'start','to':'detail','asset':'other','region':'a','mode':'wide','purpose':'Contexte'},
               {'from':'detail','to':'end','asset':'other','region':'b','mode':'close','purpose':'Preuve'}]}
    return m,[s]
class TimelineContractTests(unittest.TestCase):
    def test_not_verbeek_or_role_dependent(self):
        m,s=example();r=compile_tracks(m,s)
        self.assertEqual(len(r['video']),2);self.assertEqual(r['video'][1]['start'],1.5)
        self.assertEqual(r['video'][1]['asset'],'other')
        self.assertFalse(r['publication_allowed'])
    def test_missing_event_refused(self):
        m,s=example();s[0]['events']=[]
        with self.assertRaises(ValueError):compile_tracks(m,s)
    def test_wrong_region_refused(self):
        m,s=example();s[0]['edit'][1]['region']='absent'
        with self.assertRaises(ValueError):compile_tracks(m,s)
    def test_gap_refused(self):
        m,s=example();s[0]['edit'][1]['from']={'anchor':'detail','offset':.2}
        with self.assertRaises(ValueError):compile_tracks(m,s)
