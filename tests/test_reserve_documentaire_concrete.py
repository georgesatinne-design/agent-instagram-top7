import unittest
from anecdotes_auto.catalogue import bank,valid_fact,curated_proofs
from anecdotes_auto.recherche_images import SCENES
from anecdotes_auto.storytelling import story
from anecdotes_auto.run import editorial_eligible
class ReserveDocumentaryTests(unittest.TestCase):
    def test_new_real_editorial_bank(self):
        facts=[f for f in bank() if curated_proofs(f)]
        self.assertGreaterEqual(len(facts),8)
        for f in facts:
            with self.subTest(fact=f['id']):
                self.assertTrue(valid_fact(f));self.assertTrue(editorial_eligible(f))
                self.assertEqual(len(SCENES[f['id']]),3)
                self.assertTrue(story(f)['detail'])
                self.assertFalse(valid_fact(dict(f,preuves_documentaires=f['preuves_documentaires'][:1])))
