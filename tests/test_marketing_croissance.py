import unittest
from marketing_croissance import plan_growth,FORMATS
from marketing_illyadera import classify
class GrowthTests(unittest.TestCase):
    def test_all_formats_and_sparse_data(self):
        r=plan_growth({'formats':{'BD':{'mesures_comparables':{'save':4,'follows':1}}}})
        self.assertEqual(set(r['par_format']),set(FORMATS))
        self.assertEqual(r['par_format']['BD']['etat'],'OBSERVER_COHORTES')
        self.assertEqual(r['par_format']['MANGA']['etat'],'MESURER')
    def test_watch_not_demand(self):
        r=plan_growth({'veille':{'comparaison_par_segment':{'segments':{'bd':{'pages':1,'frequence_moyenne_par_page':{'selection':1}},'manga':{'pages':2,'frequence_moyenne_par_page':{'selection':.5}}}}}})
        self.assertEqual(len(r['hypotheses_veille']),1)
        self.assertEqual(r['hypotheses_veille'][0]['segment'],'manga')
    def test_unknown_reel_not_carousel(self):
        self.assertEqual(classify({'metadata':{'type':'reel'},'text':'📚 TOP 7 MANGA'}),'AUTRE')
