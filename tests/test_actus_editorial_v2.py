import unittest
from actus_9e_art.editorial import editorial_score,compose_brief
class EditorialV2Tests(unittest.TestCase):
    def test_major_before_promotional(self):
        self.assertGreater(editorial_score({'title':'Le Grand Prix ACBD récompense un album'})[0],editorial_score({'title':'Un éditeur dévoile une couverture'})[0])
    def test_factual_sentence_not_generic(self):
        result=compose_brief('Sakamoto Days prend fin','Une information à suivre.', ['Le manga Sakamoto Days se termine avec le chapitre 284 dans le Weekly Shônen Jump.'])
        self.assertIn('284',result['text'])
        self.assertIn('284',result['evidence'])
    def test_no_unrelated_sentence(self):
        self.assertIsNone(compose_brief('Sakamoto Days prend fin','', ['Un festival a ouvert ses portes dans la ville de Paris.']))
