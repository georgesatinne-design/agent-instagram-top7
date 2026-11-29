import unittest
from anecdotes_auto.decouverte import documentary_url, editorial_links

class DocumentaryFilterTests(unittest.TestCase):
    def test_commercial_paths(self):
        for url in (
            'https://www.dupuis.com/actualites/FR/gagnants-du-concours-kid-paddle/6028',
            'https://www.dupuis.com/seriebd/les-secrets-des-soeurs-gremillet/33457',
            'https://www.dupuis.com/les-secrets-des-soeurs-gremillet/bd/example/143558',
            'https://example.com/histoire',
        ):
            with self.subTest(url=url):
                self.assertFalse(documentary_url(url))
        self.assertTrue(documentary_url('https://www.bnf.fr/fr/pour-une-histoire-de-la-bande-dessinee'))
        self.assertTrue(documentary_url('https://www.institut-goscinny.org/bibliographie/asterix-dans-pilote/'))

    def test_filter_applied_to_links(self):
        html = '<a href="/actualites/FR/concours-histoire/123">Histoire de la bande dessinée</a>'
        self.assertEqual(editorial_links(html, 'https://www.dupuis.com/'), [])
