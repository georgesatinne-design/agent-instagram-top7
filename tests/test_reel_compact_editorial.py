import unittest,copy
from reel_compact_editorial import assemble,angle_candidate
class CompactEditorialTests(unittest.TestCase):
    def setUp(self):
        self.angle={'hook':'Pourquoi cette bande dessinée change de sens ?','mechanism':'demonstration','payoff':'Une seconde lecture du dessin','visual_proof':'Les deux orientations du dessin','evidence_ids':['P1','A1']}
        text={'context':'Le dessinateur présente une planche composée de plusieurs cases distinctes à lire dans un ordre précis.',
              'action':'Le lecteur retourne ensuite la page entière et découvre une image orientée dans le sens opposé.',
              'reveal':'Les formes déjà présentes constituent alors une scène différente qui prolonge le récit initial.',
              'payoff':'Le même dessin peut donc raconter deux moments successifs sans qu’une nouvelle case soit dessinée.'}
        self.value={'hook':{'evidence_ids':['P1','A1'],'archives':['A1'],'reward':'Question sur le dessin','visual_claim':'Montrer la planche'}}
        for k,t in text.items():self.value[k]={'text':t,'evidence_ids':['P1','A1'],'archives':['A1'],'reward':' '.join(t.split()[:5]),'visual_claim':'Montrer une région'}
    def compile(self,v):return assemble(v,self.angle,'direct',{'P1','A1'},{'A1'})
    def test_role_order_and_hook(self):
        s=self.compile(self.value)
        self.assertEqual([x['role'] for x in s['beats']],['hook','context','action','reveal','payoff'])
        self.assertEqual(s['beats'][0]['text'],self.angle['hook'])
    def test_repeated_model_output_rejected(self):
        v=copy.deepcopy(self.value);v['action']['text']=v['context']['text']
        with self.assertRaises(ValueError):self.compile(v)
    def test_source_and_archive_both_required(self):
        v=copy.deepcopy(self.value);v['reveal']['evidence_ids']=['A1']
        with self.assertRaises(ValueError):self.compile(v)
        with self.assertRaises(ValueError):angle_candidate({**self.angle,'evidence_ids':['A1']},{'P1','A1'},{'A1'})
