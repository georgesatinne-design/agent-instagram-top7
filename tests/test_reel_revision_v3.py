import unittest
from PIL import Image
from reel_motion_scene import scene_layout,render_scene
from reel_film_v2 import frame_state
from reel_revision_v3 import invariant
class RevisionTests(unittest.TestCase):
    def test_primary_proof_moves_continuously(self):
        a=Image.new('RGB',(400,300));b=Image.new('RGB',(400,300))
        start,_,side=scene_layout(a,b,0);end,_,_=scene_layout(a,b,1)
        self.assertFalse(side);self.assertGreater(start[3],end[3])
        self.assertNotEqual(scene_layout(a,b,.5)[0],start)
        a=Image.new('RGB',(200,400));self.assertTrue(scene_layout(a,a,1)[2])
    def test_cache_preserves_graphic_states_and_subtitles(self):
        c={'start':0.,'end':4.,'move':'hold','graphic':{'kind':'scene','at':1.,'text_at':2.}}
        s={'start':0.,'captions':[{'start':0.,'text':'Un dessin.'},{'start':3.,'text':'Une preuve.'}]}
        key=lambda t:frame_state([c],[s],t)[2]
        self.assertEqual(key(.2),key(.5))
        self.assertNotEqual(key(.5),key(1.1))
        self.assertNotEqual(key(1.1),key(1.25))
        self.assertEqual(key(2.4),key(2.8))
        self.assertNotEqual(key(2.8),key(3.1))
    def test_invariant_ignores_visual_changes_not_words(self):
        b={'text':'Le dessin.','role':'hook','claims':['a'],'purpose':'preuve','emotion':'surprise','reward':'voir','shots':[]}
        p={'beats':[b]};original=invariant(p);b['shots']=[{'move':'push'}]
        self.assertEqual(invariant(p),original)
        b['text']='Une autre phrase.'
        self.assertNotEqual(invariant(p),original)
