import unittest
from PIL import Image
from reel_motion_scene import render_scene
from reel_information_graphics import graphic_events,resolve_graphic,graphic_times
class MotionSceneTests(unittest.TestCase):
    def test_separate_proof_and_text_timing(self):
        a=Image.new('RGB',(1080,1920),'#eee6d4');main=Image.new('RGB',(400,300),'red');other=Image.new('RGB',(400,300),'blue')
        g={'kind':'scene','anchor':'preuve','text_anchor':'exact','text':'preuve exact','target_region':'b','entry':'slide','relation':'link','why':'compare'}
        events=[{**x,'at':i+1.} for i,x in enumerate(graphic_events({'graphic':g},0))]
        g=resolve_graphic({'graphic':g},events,0,0.,4.)
        self.assertEqual(graphic_times(g),[1.,2.])
        frames=[]
        for t in (.5,1.5,2.5):
            im=a.copy();render_scene(im,main,other,g,t);frames.append(im)
        self.assertEqual(frames[0].getpixel((485,500)),(255,0,0))
        self.assertEqual(frames[1].getpixel((485,500)),(255,0,0))
        self.assertEqual(frames[0].getpixel((485,920)),a.getpixel((485,920)))
        self.assertEqual(frames[1].getpixel((485,920)),(0,0,255))
        self.assertNotEqual(frames[1].crop((80,270,890,356)).tobytes(),frames[2].crop((80,270,890,356)).tobytes())
