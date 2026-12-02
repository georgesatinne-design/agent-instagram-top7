import unittest
from PIL import Image,ImageDraw
from reel_adaptive_director import AdaptiveDirector,validate_scene,validate_plan,FULL
def scene(mode='hold',**kw):
    return dict(mode=mode,primary='A',crop=FULL[:],target=FULL[:],secondary='none',secondary_crop=FULL[:],region='none',anchor='preuve',label='',why='montrer la découverte',visual_claim='preuve citée',**kw)
def base(mode,**kw):
    s=scene(mode);s.update(kw);return s
class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        self.beat={'text':'Voici la preuve authentique','archives':['A','B'],'evidence_ids':['A','B']}
        a=Image.new('RGB',(800,600),'#b88c57');d=ImageDraw.Draw(a);d.rectangle((20,20,180,180),fill='red');d.rectangle((500,300,700,550),fill='green')
        self.images={'A':a,'B':Image.new('RGB',(600,900),'#a1bbce')}
        self.opening={'genre':'BD','variants':[{'primary':'A','crop':FULL,'title':'Voici la preuve','why':'question'},{'primary':'A','crop':FULL,'title':'la preuve authentique','why':'détail'},{'primary':'B','crop':FULL,'title':'preuve authentique','why':'comparaison'}],'selected':0}
    def test_refuse_uncited_archive(self):
        with self.assertRaises(ValueError):validate_scene(base('compare',secondary='C'),self.beat,{})
    def test_refuse_unsupported_rotation(self):
        with self.assertRaises(ValueError):validate_scene(base('rotate',region='case'),self.beat,{})
        validate_scene(base('rotate',region='case'),self.beat,{'case':{'asset':'A','crop':FULL,'rotatable':True}})
    def test_refuse_fake_inspect_and_early_label(self):
        with self.assertRaises(ValueError):validate_scene(scene('inspect'),self.beat,{})
        with self.assertRaises(ValueError):validate_scene(base('hold',label='preuve authentique'),self.beat,{})
    def test_real_different_operations(self):
        cases=[base('inspect',target=[100,100,650,650]),base('compare',secondary='B'),base('reveal',secondary='B'),base('rotate',region='case')]
        results=[]
        for s in cases:
            plan={'opening':self.opening,'scenes':[s]}
            timed=[{'start':0,'end':4,'events':[{'kind':'visual','at':1}],'captions':[{'start':0,'text':'Voici la preuve'}]}]
            director=AdaptiveDirector(self.images,plan,timed)
            self.assertNotEqual(director.frame(.2).tobytes(),director.frame(2.).tobytes())
            self.assertEqual(director.audit()['empty_scenes'],0)
            results.append(director.frame(2.).tobytes())
        self.assertEqual(len(set(results)),4)
    def test_all_hold_rejected(self):
        h={'script':{'beats':[self.beat,self.beat]}}
        p={'opening':self.opening,'scenes':[scene(),scene()],'publication_allowed':False}
        with self.assertRaises(ValueError):validate_plan(p,h,{})
