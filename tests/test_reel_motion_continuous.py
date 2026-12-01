import unittest
from reel_motion_continuous import validate_hook,pose,format_label,camera
class MotionTests(unittest.TestCase):
    def manifest(self):
        return {'hook':{'subject':'Akira','category':'Manga','benefit':'Un détail étonnant ?','format':'ANECDOTE MANGA','spoken_prefix':'Akira','image_subjects':['work'],'proof':'https://example.org/source'},'beats':[{'role':'hook','subjects':['work'],'text':'Akira raconte une histoire.'}]}
    def test_generic_hook(self):
        self.assertEqual(validate_hook(self.manifest())['subject'],'Akira')
    def test_logo_first_rejected(self):
        m=self.manifest();m['beats'][0]['text']='Le savais-tu ? Akira raconte une histoire.'
        with self.assertRaises(ValueError):validate_hook(m)
    def test_continuous_motion(self):
        self.assertNotEqual(pose(1),pose(1+1/30))
        self.assertLess(abs(pose(1)[0]-pose(1+1/30)[0]),2)

    def test_explicit_format(self):
        self.assertEqual(format_label('BD américaine'),'ANECDOTE BD')
        self.assertEqual(format_label('Comics américains'),'ANECDOTE COMICS')
        m=self.manifest();m['hook']['format']='LE 9e ART'
        with self.assertRaises(ValueError):validate_hook(m)

    def test_camera_is_continuous(self):
        self.assertAlmostEqual(camera(0),camera(1.55))
        self.assertGreater(camera(.6),.5)
    def test_known_asr_variant(self):
        from reel_sync_story import tokens
        self.assertEqual(tokens('Chrésie Kat'),tokens('Krazy Kat'))
