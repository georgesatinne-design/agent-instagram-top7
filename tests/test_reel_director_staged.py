import tempfile,unittest
from pathlib import Path
from reel_director_staged import stage,hook_validator,compile_shots
class StagedTests(unittest.TestCase):
    def test_retry_only_failed_stage_and_resume(self):
        with tempfile.TemporaryDirectory() as td:
            calls=[]
            def judge(*a,**k):
                calls.append(1)
                return {'ok':len(calls)>1}
            def validate(v):
                if not v['ok']:raise ValueError('incorrect')
            for _ in range(2):stage(Path(td),'test','prompt',{},validate,judge=judge)
            self.assertEqual(len(calls),2)
    def test_duplicate_hooks_rejected(self):
        h={'text':'Voici le dessin qui change','mechanism':'question','claims':['a'],'why':'preuve'}
        with self.assertRaises(ValueError):hook_validator({'hooks':[h]*5},{'a'})
    def test_sound_and_scene_independent(self):
        b={'claims':[{'id':'a','regions':['A','B']}],'regions':{'A':{'asset':'x','box':[0,0,1,1]},'B':{'asset':'x','box':[.2,.2,.4,.4]}}}
        beat={'text':'Voici le dessin puis le détail exact.','claims':['a']}
        row={'anchor':'start','region':'A','move':'hold','why':'comparer','sound':'reveal_tick','sound_anchor':'détail','other_region':'B','graphic_kind':'scene','graphic_anchor':'détail','graphic_text':'détail exact','text_anchor':'exact','relation':'link','entry':'slide'}
        shots=compile_shots({'shots':[row]},beat,b)
        self.assertEqual(shots[0]['graphic']['target_region'],'B')
        self.assertEqual(shots[0]['sound_anchor'],'détail')
        row['graphic_text']='prix inventé'
        with self.assertRaises(ValueError):compile_shots({'shots':[row]},beat,b)
