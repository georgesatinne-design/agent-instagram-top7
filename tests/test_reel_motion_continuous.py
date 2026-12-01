import unittest
from reel_motion_continuous import validate_hook,entry,format_label,ease
class MotionTests(unittest.TestCase):
    def manifest(self):
        return {'hook':{'subject':'Akira','category':'Manga','benefit':'Un détail étonnant ?','format':'ANECDOTE MANGA','spoken_prefix':'Akira','image_subjects':['work'],'proof':'https://example.org/source'},'beats':[{'role':'hook','subjects':['work'],'text':'Akira raconte une histoire.'}]}
    def test_generic_hook(self):
        self.assertEqual(validate_hook(self.manifest())['subject'],'Akira')
    def test_logo_first_rejected(self):
        m=self.manifest();m['beats'][0]['text']='Le savais-tu ? Akira raconte une histoire.'
        with self.assertRaises(ValueError):validate_hook(m)
    def test_continuous_motion(self):
        values=[entry(i/30,180,0,.24)[0] for i in range(30)]
        self.assertEqual(values[0],180)
        self.assertEqual(values[-1],0)
        self.assertEqual(values,sorted(values,reverse=True))

    def test_explicit_format(self):
        self.assertEqual(format_label('BD américaine'),'ANECDOTE BD')
        self.assertEqual(format_label('Comics américains'),'ANECDOTE COMICS')
        m=self.manifest();m['hook']['format']='LE 9e ART'
        with self.assertRaises(ValueError):validate_hook(m)

    def test_camera_is_continuous(self):
        self.assertEqual(ease(0),0)
        self.assertEqual(ease(.28),1)
        self.assertEqual(ease(3),1)
    def test_known_asr_variant(self):
        from reel_sync_story import tokens
        self.assertEqual(tokens('Chrésie Kat'),tokens('Krazy Kat'))
