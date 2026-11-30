import unittest
from actus_9e_art.page_images import discover
from actus_9e_art.illustrations import source_candidates
class ProductImageTests(unittest.TestCase):
    def test_book_cover_structured_data(self):
        html='<script type="application/ld+json">{"@type":"Book","name":"Sakamoto Days Tome 1","image":"https://www.glenat.com/cover.jpg"}</script>'
        rows=discover(html,'https://www.glenat.com/book')
        self.assertEqual(rows[0]['origine'],'image principale')
    def test_finalist_cover_named_in_news(self):
        item={'title':'Cinq albums encore en lice','url':'https://www.acbd.fr/news','image_anchors':['Detroit Roma'],'source':'ACBD'}
        self.assertTrue(list(source_candidates('<article><img src="/Detroit-Roma.jpg"></article>',item)))
