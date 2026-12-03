import unittest
from PIL import Image,ImageDraw
from reel_scene_dramaturgy import contracts,check_script
from reel_scene_renderer import Film
class ProofSceneTests(unittest.TestCase):
    def row(self):
        return {'id':'test-rotation','topic':'test','seed':{'fait':'La case change quand on la retourne.','contexte':'Un vieux monsieur porte un panier.','detail':'Après rotation il représente un chiot.','hook':'Une case réversible.'},'records':[{'id':'P1','text':'Le dessin est réversible.'}],'archives':[{'id':'A1','description':'Une planche','relevance':'Dessin original','role':'preuve'}]}
    def region(self):
        return {'r':{'asset':'A1','crop':[0,0,1000,1000],'rotatable':True,'claims':['Le vieux monsieur avec un panier représente un chiot lorsqu’il est retourné.']}}
    def test_physical_contract_cannot_be_waived(self):
        c=contracts(self.row(),self.region())
        self.assertEqual(list(c),['turn_r'])
        self.assertEqual(c['turn_r']['required'],['observe','rotate','compare_orientation'])
    def test_rotation_changes_real_pixels_same_archive(self):
        c=contracts(self.row(),self.region())['turn_r']
        image=Image.new('RGB',(300,300),'white');ImageDraw.Draw(image).rectangle((10,20,110,70),fill='red')
        story={'headline':'Un dessin change','genre':'BD','beats':[{'text':'Un dessin change.'}]*5}
        timed=[{'start':i*4,'end':(i+1)*4,'captions':[]} for i in range(5)]
        film=Film(story,c,{'A1':image},self.region(),timed,[0.,4.,8.,12.,16.])
        self.assertEqual(film.geometry(7.99)['angle'],0)
        self.assertEqual(film.geometry(8.81)['angle'],180)
        self.assertEqual(film.geometry(7.99)['crop'],film.geometry(8.81)['crop'])
        self.assertNotEqual(film.frame(7.99,False).tobytes(),film.frame(8.81,False).tobytes())
        self.assertTrue(film.audit()['actual_pixel_operation'])
    def test_no_replacing_missing_proof_with_portrait(self):
        self.assertEqual(contracts(self.row(),{}),{})
    def test_word_only_revelation_rejected(self):
        c=contracts(self.row(),self.region())['turn_r']
        raw={'opening':'Un dessin change de sens.','observation':'Le vieux monsieur porte un panier.','turn':'Il est connu pour sa technique.','consequence':'Le chiot est une autre image.','ending':'C’est le même dessin que dans la première case.','headline':'Un dessin change','anchor':'connu'}
        with self.assertRaises(ValueError):check_script(raw,self.row(),c,self.region())
