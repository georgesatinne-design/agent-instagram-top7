import unittest
from PIL import Image
from reel_information_graphics import validate_graphic,resolve_graphic,graphic_events,sequence,focus
from reel_voice_language import tokens
class ConstructionTests(unittest.TestCase):
    def test_accumulation_only_spoken_and_ordered(self):
        words=tokens('Un dessin puis deux scènes.')
        s={'move':'hold','graphic':{'kind':'sequence','why':'comparer','steps':[{'text':'Un dessin','anchor':'dessin'},{'text':'deux scènes','anchor':'scènes'}]}}
        validate_graphic(s,words,0,len(words))
        events=[{**x,'at':i+1.} for i,x in enumerate(graphic_events(s,0))]
        g=resolve_graphic(s,events,0,0.,3.)
        a=Image.new('RGB',(1080,1920),'#eee6d4');b=a.copy();c=a.copy()
        sequence(a,g,.5);sequence(b,g,1.3);sequence(c,g,2.3)
        self.assertNotEqual(a.tobytes(),b.tobytes());self.assertNotEqual(b.tobytes(),c.tobytes())
        self.assertEqual(a.crop((0,270,1080,825)).tobytes(),c.crop((0,270,1080,825)).tobytes())
        s['graphic']['steps'][1]['text']='trois scènes'
        with self.assertRaises(ValueError):validate_graphic(s,words,0,len(words))
    def test_focus_must_be_contained(self):
        regs={'a':{'asset':'x','box':[0,0,1,1]},'b':{'asset':'x','box':[.2,.2,.4,.4]},'c':{'asset':'y','box':[.2,.2,.4,.4]}}
        s={'move':'hold','region':'a','graphic':{'kind':'focus','anchor':'détail','target_region':'b','why':'preuve'}}
        validate_graphic(s,tokens('Ce détail.'),0,2,regs,set(regs))
        s['graphic']['target_region']='c'
        with self.assertRaises(ValueError):validate_graphic(s,tokens('Ce détail.'),0,2,regs,set(regs))
    def test_focus_preserves_interior(self):
        im=Image.new('RGB',(1080,1920),'white')
        g={'kind':'focus','at':1.}
        focus(im,g,1.4,[0,0,1,1],[.2,.2,.4,.4],(100,300,900,1100))
        self.assertEqual(im.getpixel((340,540)),(255,255,255))
        self.assertNotEqual(im.getpixel((255,540)),(255,255,255))
