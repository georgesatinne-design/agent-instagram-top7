import unittest,tempfile,wave,json
from pathlib import Path
from unittest.mock import patch
from reel_adaptive_director import prepare_voice,title_fits
from reel_evidence_first import title_options
from reel_recovery import sha
class VoiceResilienceTests(unittest.TestCase):
    def test_title_that_blocked_real_saphir_render(self):
        self.assertTrue(title_fits('Un théâtre a inspiré un manga culte'))
        self.assertTrue(all(title_fits(x) for x in title_options('Un théâtre a inspiré un manga culte')))
    def test_alternate_after_native_failure(self):
        calls=[]
        def fake(manifest,casting,folder,segmented=False,engine='estelle'):
            calls.append(engine)
            if engine=='estelle':raise ValueError('prise refusée')
            p=folder/'voix.wav'
            with wave.open(str(p),'wb') as w:
                w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(b'\x00\x01'*80000)
            (folder/'voice_audit.json').write_text(json.dumps({'voice':engine,'engine':'supertonic','coverage':.98,'wpm':155,'sha256':sha(p),'heard':[]}))
        h={'status':'DOCUMENTED_FIRST_CUT_ONLY','script':{'beats':[{'role':'hook','text':'Voici une histoire illustrée.'}]}}
        with tempfile.TemporaryDirectory() as td,patch('reel_voice_native._take',fake),patch('reel_semantic_planner.align',return_value=([],.98)):
            p,a,d=prepare_voice(h,Path(td))
            self.assertEqual(calls,['estelle','supertonic_F3'])
            self.assertEqual(a['voice'],'supertonic_F3')
            self.assertEqual(d,10)
            self.assertNotIn('siwis',calls)
