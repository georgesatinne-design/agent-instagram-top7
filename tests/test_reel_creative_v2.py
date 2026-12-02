import unittest,copy
from reel_creative_v2 import validate_plan
from reel_film_v2 import timeline
class CreativeV2Tests(unittest.TestCase):
    def fixture(self):
        b={'claims':[{'id':'C','regions':['A','B'],'sources':['S']}],'required_claims':['C'],'regions':{'A':{'asset':'a'},'B':{'asset':'a'}}}
        texts=['Voici une image étonnante.','Cette preuve explique la première découverte.','Mais observez le détail visible ici.','Voilà la réponse à cette question.']
        p={k:'justification' for k in ('angle','promise','payoff','recipient','emotion','voice_direction','share_reason')}
        p['hooks']=[texts[0],'Quelle surprise dans ce dessin ?','Ce détail change le dessin.','Observez ces traits.','Une découverte inattendue.']
        p['beats']=[{'role':role,'text':text,'claims':['C'],'purpose':'comprendre','emotion':'curiosité','reward':'preuve','shots':[{'anchor':'start','region':'A','move':'push','why':'contexte'}]} for role,text in zip(['hook','context','reveal','payoff'],texts)]
        # 32 word minimum; use real unique words without changing the contract.
        p['beats'][1]['text']+=' Regardons les éléments de ce document original.'
        p['beats'][2]['text']+=' La comparaison rend la réponse très claire.'
        return b,p
    def test_generic_plan(self):
        b,p=self.fixture();r=validate_plan(b,p)
        self.assertEqual(r['beats'][0]['proof'],['S'])
    def test_reject_invented_claim(self):
        b,p=self.fixture();p['beats'][2]['claims']=['invented']
        with self.assertRaises(ValueError):validate_plan(b,p)
    def test_reject_unsupported_rotation(self):
        b,p=self.fixture();p['beats'][0]['shots'][0]['move']='rotate'
        with self.assertRaises(ValueError):validate_plan(b,p)
    def test_timeline_is_not_subject_specific(self):
        b,p=self.fixture();s=[{'start':0.,'end':3.,'role':'hook','shots':[{'anchor':'start','region':'A','move':'hold','why':'preuve'},{'anchor':'détail','region':'B','move':'push','why':'découverte'}],'events':[{'kind':'clip_1','at':1.2}]}]
        clips,_=timeline(b,s);self.assertEqual(clips[1]['start'],1.2);self.assertEqual(clips[1]['asset'],'a')
