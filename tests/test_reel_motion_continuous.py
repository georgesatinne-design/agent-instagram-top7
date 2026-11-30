import unittest
from reel_motion_continuous import validate_hook,pose
class MotionTests(unittest.TestCase):
    def manifest(self):
        return {'hook':{'subject':'Akira','category':'Manga','benefit':'Un détail étonnant ?','format':'Les anecdotes du 9e art','spoken_prefix':'Akira','image_subjects':['work'],'proof':'https://example.org/source'},'beats':[{'role':'hook','subjects':['work'],'text':'Akira raconte une histoire.'}]}
    def test_generic_hook(self):
        self.assertEqual(validate_hook(self.manifest())['subject'],'Akira')
    def test_logo_first_rejected(self):
        m=self.manifest();m['beats'][0]['text']='Le savais-tu ? Akira raconte une histoire.'
        with self.assertRaises(ValueError):validate_hook(m)
    def test_continuous_motion(self):
        self.assertNotEqual(pose(1),pose(1+1/30))
        self.assertLess(abs(pose(1)[0]-pose(1+1/30)[0]),2)
