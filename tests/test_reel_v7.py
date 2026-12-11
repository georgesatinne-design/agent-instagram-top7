import unittest
from PIL import Image
from reel_alignment import align_words,active_word
from reel_motion import cover_frame,layered_scene
class StudioV7Tests(unittest.TestCase):
    def test_acoustic_timing(self):
        timing=align_words('Une brique ?', [('Une',.1,.3,.9),('brique',.3,.8,.9)],1)
        # French punctuation can be separated by a space: it is not a spoken word.
        self.assertIsNone(active_word(timing,.9))
    def test_alignment_and_no_false_subtitle(self):
        a=align_words('Une brique', [('Une',.1,.3,.9),('brique',.3,.8,.9)],1)
        self.assertEqual(active_word(a,.5),1)
        self.assertEqual(align_words('Une brique',[('autre',0,.5,.9)],1),[None,None])
    def test_depth_and_cover(self):
        art=Image.new('RGB',(900,800),'#d0bfa0')
        self.assertNotEqual(layered_scene(art,0,0,'BD').tobytes(),layered_scene(art,1,0,'BD').tobytes())
        self.assertEqual(cover_frame(art,'Une brique comme déclaration d’amour ?', 'COMICS').size,(720,1280))
