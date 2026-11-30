import unittest
from actus_9e_art.editorial import rewrite_brief
from qualite_illyadera import news_quality,repair_advice
class QualityV3(unittest.TestCase):
    def test_incomplete_not_success(self):
        row=news_quality({'sujets':[{}]*5,'preuves_images':[{'image_url':'x','sha256':'same'}]*5})
        self.assertEqual(row['etat'],'A_CORRIGER')
        self.assertFalse(repair_advice({'ACTUS':[row]})[0]['mutation_buffer'])
    def test_factual_rewrite(self):
        r=rewrite_brief('Sakamoto Days prend fin','Le manga Sakamoto Days se termine avec le chapitre 284.',[])
        self.assertIn('284',r['text'])
        self.assertTrue(r['evidence'])
