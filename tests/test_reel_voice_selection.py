import unittest
from reel_voice_native import rank_technical
class VoiceSelectionTests(unittest.TestCase):
    def test_refused_never_selected(self):
        rows=[{'status':'REFUSE','coverage':1},{'status':'ELIGIBLE_TECHNIQUE','coverage':.91,'wpm':155,'engine':'siwis','attempt':1}]
        self.assertEqual(rank_technical(rows)[0]['engine'],'siwis')
    def test_no_winner(self):
        self.assertEqual(rank_technical([{'status':'REFUSE'}]),[])
    def test_technical_ranking(self):
        a={'status':'ELIGIBLE_TECHNIQUE','coverage':.95,'wpm':150,'engine':'estelle','attempt':1}
        b={**a,'engine':'siwis','wpm':155}
        self.assertEqual(rank_technical([a,b])[0]['engine'],'siwis')
