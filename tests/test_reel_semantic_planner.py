import unittest
from reel_semantic_planner import plan,score,verify
def asset(id,subjects,kind='character',roles=()):
    return dict(id=id,subjects=subjects,kind=kind,roles=roles,verified=True,notice='proof',sha256='a',vertical=.9,motion=.8)
def beat(role,subjects,start,end,**kw):
    return dict(role=role,subjects=subjects,start=start,end=end,text='Test',captions=[dict(start=start,text='Test')],**kw)
class PlannerTests(unittest.TestCase):
    def test_generic_story_and_continuity(self):
        assets=[asset('a',['hero']),asset('b',['rival']),asset('c',['other'])]
        beats=[beat('hook',['hero'],0,2),beat('conflict',['hero','rival'],2,4),beat('action',['hero','rival'],4,6,continuity=True,action_at=4.4),beat('payoff',['hero','rival'],6,9,continuity=True)]
        s=plan(beats,assets)
        self.assertEqual(s[1]['assets'],['a','b'])
        self.assertEqual(s[2]['transition'],'continue')
        self.assertNotIn('c',sum([x['assets'] for x in s],[]))
    def test_non_character_story(self):
        assets=[asset('book',['edition'],'archive',['context']),asset('wrong',['different'],'archive')]
        s=plan([beat('hook',['edition'],0,2),beat('context',['edition'],2,6),beat('payoff',['unknown'],6,9)],assets)
        self.assertEqual(s[1]['assets'],['book'])
        self.assertEqual(s[-1]['template'],'type')
    def test_unverified_rejected(self):
        a=asset('fake',['hero']);a['verified']=False
        self.assertIsNone(score(a,beat('hook',['hero'],0,2)))
    def test_bad_timing(self):
        with self.assertRaises(ValueError):plan([beat('hook',['a'],0,1),beat('payoff',['a'],2,3)],[])

    def test_two_subjects_never_reduced_to_hero(self):
        s=plan([beat('hook',['a'],0,2),beat('introduction',['a','b'],2,4),beat('payoff',['a','b'],4,6)], [asset('a',['a']),asset('b',['b'])])
        self.assertEqual(s[1]['template'],'pair')
        self.assertEqual(s[1]['assets'],['a','b'])
