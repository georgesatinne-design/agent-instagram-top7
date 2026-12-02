import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from reel_compact_editorial import write
class RepairTests(unittest.TestCase):
    def test_global_script_failure_switches_to_units(self):
        angle={'hook':'Pourquoi cette bande dessinée change de sens ?','payoff':'Une seconde lecture du dessin'}
        text={'context':'Le dessinateur présente une planche composée de plusieurs cases distinctes à lire dans un ordre précis.',
              'action':'Le lecteur retourne ensuite la page entière et découvre une image orientée dans le sens opposé.',
              'reveal':'Les formes déjà présentes constituent alors une scène différente qui prolonge le récit initial.',
              'payoff':'Le même dessin peut donc raconter deux moments successifs sans qu’une nouvelle case soit dessinée.'}
        calls=[]
        def fake(out,name,prompt,schema,validate,**kwargs):
            calls.append(name)
            if name=='compact_script':raise RuntimeError('Structure invalide')
            role=name.removeprefix('compact_script_')
            v={'evidence_ids':['P1','A1'],'archives':['A1'],'reward':'Question sur le dessin' if role=='hook' else ' '.join(text[role].split()[:5]),'visual_claim':'Montrer une région'}
            if role!='hook':v['text']=text[role]
            validate(v);return v
        with tempfile.TemporaryDirectory() as td,patch('reel_compact_editorial.stage',fake):
            result=write(Path(td),'Dossier',angle,'direct',{'P1','A1'},{'A1'},None)
            self.assertEqual(len(result['beats']),5)
            self.assertEqual(calls,['compact_script','compact_script_hook','compact_script_context','compact_script_action','compact_script_reveal','compact_script_payoff'])
