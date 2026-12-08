import unittest
from reel_alignment import align_words,combine_timings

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

    def test_complementary_passes_use_only_measured_intervals(self):
        text='une brique dans le ciel'
        a=align_words(text,[('une',.1,.2,.9),('brique',.3,.5,.9),('dans',.6,.7,.9)],2,min_coverage=0)
        b=align_words(text,[('dans',.61,.71,.9),('le',.8,.9,.9),('ciel',1.,1.4,.9)],2,min_coverage=0)
        self.assertEqual(combine_timings(a,b,text),a[:3]+b[3:])
    def test_disagreeing_passes_never_merge(self):
        text='une brique dans le ciel'
        a=align_words(text,[('une',.1,.2,.9),('brique',.3,.5,.9),('dans',.6,.7,.9)],2,min_coverage=0)
        b=align_words(text,[('dans',1.,1.1,.9),('le',1.2,1.3,.9),('ciel',1.4,1.8,.9)],2,min_coverage=0)
        self.assertEqual(combine_timings(a,b,text),[None]*5)
