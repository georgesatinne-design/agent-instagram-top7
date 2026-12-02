import unittest
from PIL import Image,ImageDraw
from reel_adaptive_director import AdaptiveDirector,validate_scene,FULL
class RegionsTests(unittest.TestCase):
    def test_focus_and_panel_comparison(self):
        im=Image.new('RGB',(900,600),'#ebd1a2');d=ImageDraw.Draw(im);d.rectangle((20,20,300,400),fill='red');d.rectangle((500,100,850,500),fill='blue')
        regions={'left':{'asset':'A','crop':[0,0,450,1000]},'right':{'asset':'A','crop':[500,0,1000,1000]}}
        b={'text':'Voici la preuve authentique','archives':['A'],'evidence_ids':['A']}
        common={'primary':'A','crop':FULL,'target':FULL,'secondary':'none','secondary_crop':FULL,'region':'left','anchor':'preuve','label':'','why':'expliquer','visual_claim':'détail'}
        focus={**common,'mode':'focus'}
        pair={**common,'mode':'panel_compare','crop':regions['left']['crop'],'target':regions['left']['crop'],'secondary':'A','secondary_crop':regions['right']['crop'],'region':'right'}
        timed=[{'start':0,'end':4,'events':[{'kind':'visual','at':1}],'captions':[{'start':0,'text':'Voici la preuve'}]}]
        for x in (focus,pair):
            validate_scene(x,b,regions)
            plan={'regions':regions,'scenes':[x],'opening':{'genre':'BD','variants':[{'title':'Voici la preuve'}],'selected':0}}
            director=AdaptiveDirector({'A':im},plan,timed)
            self.assertNotEqual(director.frame(.2).tobytes(),director.frame(2.).tobytes())
        with self.assertRaises(ValueError):validate_scene({**focus,'region':'unknown'},b,regions)
