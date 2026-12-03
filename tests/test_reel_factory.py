import unittest
from PIL import Image,ImageDraw
from reel_factory_story import catalog,validate
from reel_factory_stage import Stage
class NewFactoryTests(unittest.TestCase):
    def row(self):
        return {'id':'fixture','seed':{'fait':'Un monsieur porte un panier et devient un chiot lorsque le dessin est retourné.','contexte':'Une planche de six cases permet deux lectures.','detail':'Le même dessin peut devenir un chiot.'},'records':[{'id':'P1','text':'Planche originale.'}],'archives':[{'id':'A1','description':'Une planche originale'}]}
    def reg(self):
        return {'r':{'asset':'A1','crop':[0,0,1000,1000],'rotatable':True,'claims':['Un monsieur porte un panier et devient un chiot lorsque le dessin est retourné.']}}
    def test_real_rotation_cannot_be_substituted(self):
        claims,shots=catalog(self.row(),self.reg())
        ids={v['kind']:k for k,v in shots.items()}
        def scene(kind,voice,anchor=''):
            return {'voice':voice,'shot':ids[kind],'fact':shots[ids[kind]]['claims'][0],'intent':'Montrer le dessin','anchor':anchor,'left':'','right':'','relation':''}
        scenes=[scene('detail','Ce monsieur tient un panier, regarde bien le dessin.'),scene('rotate','Maintenant retourne le dessin.','retourne'),scene('result','Le monsieur devient un chiot, sans changer le dessin original.')]
        story=validate({'scenes':scenes},self.row(),claims,shots)
        im=Image.new('RGB',(300,300),'white');ImageDraw.Draw(im).rectangle((15,25,100,75),fill='red')
        timeline=[{**s,'start':i*4.,'end':(i+1)*4.,'action_at':i*4.+.3,'captions':[{'start':i*4.,'text':'Le dessin original'}]} for i,s in enumerate(scenes)]
        film=Stage(story,timeline,{'A1':im},self.reg())
        self.assertNotEqual(film.frame(4.3,False).tobytes(),film.frame(5.,False).tobytes())
        self.assertEqual(len(film.audit()['actions']),1)
        with self.assertRaises(ValueError):validate({'scenes':[scenes[0],scenes[2],scene('dual','Le même dessin peut devenir un chiot.')]},self.row(),claims,shots)
    def test_document_exact_source_not_word_graph(self):
        claims,shots=catalog(self.row(),{})
        self.assertTrue(any(x['kind']=='document' for x in shots.values()))
        self.assertFalse(any(x['kind']=='rotate' for x in shots.values()))
    def test_real_archives_and_catalog(self):
        from reel_factory_media import ROOT,archives,regions
        from reel_editorial_batch_v11 import inventory
        rows={r['id']:r for r in inventory(ROOT)}
        for id in ('verbeek-bd-a-retourner','krazykat-brique-amour'):
            row=rows[id];reg=regions(row,ROOT);claims,shots=catalog(row,reg);images=archives(row,ROOT)
            self.assertTrue(reg and claims and images)
            self.assertTrue(all(x.get('asset') in images for x in shots.values() if 'asset' in x))
