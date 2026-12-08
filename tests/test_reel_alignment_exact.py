import unittest
from reel_alignment import align_words

class ExactAcousticAlignmentTests(unittest.TestCase):
    def test_split_contraction_keeps_measured_endpoints(self):
        rows=[('C',.1,.2,.9),('est',.21,.4,.9),('vrai',.45,.8,.9)]
        aligned=align_words("C’est vrai",rows,1)
        self.assertEqual(aligned[0],{'word':'C’est','start':.1,'end':.4})
        self.assertEqual(aligned[1]['start'],.45)
    def test_canonical_and_spoken_forms_can_coexist(self):
        rows=[('George',.1,.3,.9),('Hèrimane',.3,.7,.9),('parle',.7,1,.9)]
        aligned=align_words('George Herriman parle',rows,1.1,'Djordj Hèrimane parle')
        self.assertEqual([x['word'] for x in aligned],['George','Herriman','parle'])
    def test_no_invented_boundary_for_joined_recognition(self):
        self.assertEqual(align_words('la brique',[('labrique',.1,.8,.99)],1),[None,None])
    def test_low_confidence_fragment_not_merged(self):
        self.assertEqual(align_words("C’est vrai",[('C',.1,.2,.2),('est',.2,.4,.9),('vrai',.5,.9,.9)],1),[None,None])
    def test_gap_cannot_be_merged(self):
        self.assertEqual(align_words("C’est vrai",[('C',.1,.2,.9),('est',.5,.6,.9),('vrai',.7,.9,.9)],1),[None,None])
    def test_better_confidence_resolves_duplicate(self):
        rows=[('Une',.1,.2,.51),('Une',.3,.4,.99),('brique',.5,.9,.9)]
        self.assertEqual(align_words('Une brique',rows,1)[0]['start'],.3)
