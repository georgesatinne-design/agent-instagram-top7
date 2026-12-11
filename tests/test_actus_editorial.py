import unittest
from actus_9e_art.editorial import important,brief
from actus_9e_art.illustrations import specific
class EditorialTests(unittest.TestCase):
    def test_news_not_features(self):
        self.assertFalse(important('Emmanuel Lepage, président du jury du Prix BD'))
        self.assertFalse(important('Saint Seiya : le défi de l’adaptation'))
        self.assertTrue(important('Star Wars et Marvel dévoilent leur crossover'))
        self.assertFalse(specific('1er décembre'))
    def test_brief(self):
        self.assertIsNone(brief('Titre','Une information sur les séries et la création manga.',[]))
        self.assertEqual(brief('Titre','Le festival annonce les cinq albums retenus pour le prix national.',[]),'Le festival annonce les cinq albums retenus pour le prix national.')
