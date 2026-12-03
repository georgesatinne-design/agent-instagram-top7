import tempfile,unittest
from pathlib import Path
from reel_scene_dramaturgy import contracts,qualify,compile_screenplay,dated_events
class TestSceneCompiler(unittest.TestCase):
    def row(self):
        return {'id':'fixture','topic':'fixture','seed':{'fait':'La case change quand on la retourne.','contexte':'Un vieux monsieur porte un panier.','detail':'Après rotation il représente un chiot.','hook':'Une case réversible.'},'records':[{'id':'P1','text':'Le dessin est réversible.'}],'archives':[{'id':'A1','description':'Une planche','relevance':'Dessin original','role':'preuve'}]}
    def reg(self):
        return {'r':{'asset':'A1','crop':[0,0,1000,1000],'rotatable':True,'claims':['Le vieux monsieur avec un panier représente un chiot lorsqu’il est retourné.']}}
    def test_exact_verified_action_not_blocked_by_empty_surprise(self):
        with tempfile.TemporaryDirectory() as d:
            def bad(*a,**k):raise AssertionError('No metadata model call for verified rotation')
            c,_=qualify(self.row(),self.reg(),Path(d),bad)
            self.assertEqual(c['kind'],'rotation')
    def test_short_imperative_compiles_without_invented_title(self):
        c=contracts(self.row(),self.reg())['turn_r']
        s=compile_screenplay({'before':'Ce vieux monsieur porte un panier. Pourtant, il y a une autre lecture de cette case.','action':'Retournez le dessin.','after':'Le vieux monsieur devient un chiot. Vous venez de découvrir une deuxième lecture de la même case sans modifier le dessin.'},self.row(),c,self.reg())
        self.assertEqual(s['headline'],'')
        self.assertEqual(s['anchor'],'retournez')
        self.assertEqual(s['beats'][s['action_index']]['text'],'Retournez le dessin.')
    def test_title_number_not_history(self):
        r=self.row();r['seed'].update(fait='Morris publie Arizona 1880 en décembre 1946.',detail='Dans Almanach Spirou 1947.')
        self.assertEqual(dated_events(r),['1946'])
    def test_two_contextual_photos_do_not_create_contract(self):
        r=self.row();r['archives'].append({'id':'A2','description':'Un homme sur scène','relevance':'Portrait','role':'contexte'})
        self.assertEqual(contracts(r,{}),{})
