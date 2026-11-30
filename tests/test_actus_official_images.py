import unittest
from actus_9e_art.illustrations import official_candidates
class OfficialImageTests(unittest.TestCase):
    def test_explicit_figure_license_and_subject(self):
        item={'title':'Sakamoto Days prend fin','url':'https://www.manga-news.com/test'}
        html='<article><figure><img src="/photo.jpg" alt="Sakamoto Days"><figcaption><span itemprop="creditText">Auteur</span><a rel="license" href="https://creativecommons.org/licenses/by/4.0/">CC BY</a></figcaption></figure></article>'
        self.assertEqual(len(list(official_candidates(html,item))),1)
        self.assertEqual(list(official_candidates(html.replace('Sakamoto Days','Autre série'),item)),[])
        self.assertEqual(list(official_candidates(html.replace('rel="license"','rel="nofollow"'),item)),[])
        self.assertEqual(list(official_candidates(html.replace('/photo.jpg','https://other.example/photo.jpg'),item)),[])
        self.assertEqual(list(official_candidates(html.replace('Sakamoto Days','Sakamoto Days AI-generated'),item)),[])
