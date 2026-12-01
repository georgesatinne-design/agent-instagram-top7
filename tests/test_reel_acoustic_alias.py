import unittest
from reel_semantic_planner import align
class AcousticAliasTests(unittest.TestCase):
    def test_explicit_homophone(self):
        b={'text':'Retournez la case.','action_word':'retournez','acoustic_aliases':{'retournez':'retourner'}}
        heard=[{'word':x,'start':i*.5,'end':i*.5+.4} for i,x in enumerate(('retourner','la','case'))]
        rows,c=align([b],heard,2)
        self.assertEqual(c,1);self.assertEqual(rows[0]['action_at'],0)
        self.assertEqual(rows[0]['text'],b['text'])
    def test_no_proper_name_replacement(self):
        with self.assertRaises(ValueError):
            align([{'text':'Verbeek','acoustic_aliases':{'verbeek':'verbic'}}],[],2)
