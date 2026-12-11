import unittest
from PIL import Image
from reel_transitions import apply,LIBRARY
from reel_quality import parse_diagnostics,validate
from reel_alignment import align_words
class V8Tests(unittest.TestCase):
    def test_transitions_protect_text(self):
        old=Image.new('RGB',(720,1280),'red');new=Image.new('RGB',(720,1280),'blue')
        for mode in LIBRARY:
            im=apply(old,new,mode,.5)
            self.assertEqual(im.getpixel((300,1000)),new.getpixel((300,1000)))
            self.assertEqual(apply(old,new,mode,1).tobytes(),new.tobytes())
    def test_good_audio(self):
        row=parse_diagnostics('mean_volume: -18.0 dB\nmax_volume: -1.0 dB')
        self.assertEqual(validate(row)['mean_db'],-18)
    def test_bad_audio_and_black(self):
        for log in ('black_duration:1.5','silence_duration:3.0'):
            with self.assertRaises(ValueError):validate(parse_diagnostics(log+'\nmean_volume: -18.0 dB\nmax_volume: -1.0 dB'))
    def test_null_recognition_does_not_destroy_good_words(self):
        a=align_words('Une brique',[('Une',.1,.3,.9),('bruit',None,None,None),('brique',.3,.8,.9)],1)
        self.assertEqual(a[1]['word'],'brique')
