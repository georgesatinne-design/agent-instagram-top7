import unittest
from actus_9e_art.page_images import discover
from actus_9e_art.illustrations import source_candidates
class KeywordTests(unittest.TestCase):
    def test_filename_matches_work_without_alt(self):
        item={'title':'Sakamoto Days prend fin','url':'https://www.manga-news.com/article','source':'Manga-news'}
        html='<article><img src="/images/Sakamoto-Days-cover.jpg"></article>'
        self.assertEqual(len(list(source_candidates(html,item))),1)
    def test_jsonld_does_not_hide_main_image(self):
        html='<script type="application/ld+json">{"@type":"ImageObject","url":"/cover.jpg"}</script><meta property="og:image" content="/cover.jpg">'
        self.assertEqual(discover(html,'https://www.acbd.fr/article')[0]['origine'],'image principale')
