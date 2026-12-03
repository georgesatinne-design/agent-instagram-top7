import unittest
from PIL import Image
from reel_cinema_canvas import Cinema,semantic_layout
from reel_cinema_writer import validate_visual,phrases,normalize_story
class CinemaTests(unittest.TestCase):
    def setUp(self):
        self.story={'genre':'MANGA','promise':'une relation','payoff':'une influence','beats':[{'text':'Un théâtre inspire une bande dessinée célèbre.'},{'text':'Le spectacle présente un univers visuel particulier.'},{'text':'Un dessinateur reprend cette idée dans son récit.'},{'text':'La création trouve ainsi sa forme originale et se développe dans une publication.'}]}
        self.v={'language':'relationship','concept':'représenter deux univers','title':'Un théâtre inspire','events':[{'phrase':'B0_0','beat':0,'label':'Un théâtre','asset':'A1','region':'none','action':'establish','target':-1,'reason':'Contexte historique','lo':0,'hi':2},{'phrase':'B1_0','beat':1,'label':'univers visuel','asset':'none','region':'none','action':'connect','target':0,'reason':'Le concept du spectacle','lo':4,'hi':6},{'phrase':'B2_0','beat':2,'label':'Un dessinateur','asset':'A2','region':'none','action':'reveal','target':1,'reason':'Le créateur','lo':0,'hi':2}]}
        self.images={'A1':Image.new('RGB',(400,300),'white'),'A2':Image.new('RGB',(300,400),'white')}
    def test_graph_rejects_all_photos(self):
        self.v['events'][1]['asset']='A1'
        with self.assertRaises(ValueError):validate_visual(self.v,self.story,self.images,{})
    def test_rejects_unspoken_concept(self):
        self.v['events'][1]['label']='Un concept inventé'
        with self.assertRaises(ValueError):validate_visual(self.v,self.story,self.images,{})
    def test_persistent_archive_and_actual_changes(self):
        validate_visual(self.v,self.story,self.images,{})
        timed=[{'start':i*4,'end':(i+1)*4,'captions':[]} for i in range(4)]
        c=Cinema(self.story,self.v,self.images,{},timed,[0.,5.,9.])
        self.assertEqual(len(c.state(0)[3]),1)
        self.assertEqual(len(c.state(10)[3]),3)
        self.assertIn(0,c.state(10)[3])
        self.assertNotEqual(c.frame(0).tobytes(),c.frame(10).tobytes())
        self.assertEqual(c.audit()['image_swaps'],0)
    def test_semantically_different_layouts(self):
        self.assertNotEqual(semantic_layout('timeline',[0,1],[],1),semantic_layout('transformation',[0,1],[],1))
    def test_no_invented_rotation(self):
        self.v['events'][1]['action']='rotate'
        with self.assertRaises(ValueError):validate_visual(self.v,self.story,self.images,{})
    def test_phrase_inventory_is_actual_speech(self):
        from reel_cinema_writer import exact
        for p in phrases(self.story).values():self.assertTrue(exact(p['label'],self.story['beats'][p['beat']]['text']))
