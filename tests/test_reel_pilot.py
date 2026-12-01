import unittest
from PIL import Image
from reel_pilot import load,make_assets,frame,float_layer,W,H
class PilotTests(unittest.TestCase):
    def test_artwork_and_scene_layout(self):
        arts=load();assets=make_assets(arts)
        images=[frame(arts,assets,i,.5,'Une anecdote.') for i in range(5)]
        self.assertTrue(all(x.size==(W,H) for x in images))
        self.assertEqual(len({x.tobytes() for x in images}),5)
    def test_fractional_motion(self):
        art=Image.new('RGBA',(80,80),(0,0,0,0))
        from PIL import ImageDraw
        ImageDraw.Draw(art).rectangle((20,20,60,60),fill='red')
        a=float_layer(art,(120,120),(60.,60.),1.)
        b=float_layer(art,(120,120),(60.3,60.),1.)
        self.assertNotEqual(a.tobytes(),b.tobytes())
