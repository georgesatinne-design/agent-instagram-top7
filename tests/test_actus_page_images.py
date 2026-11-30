import unittest
from actus_9e_art.page_images import discover
from actus_9e_art.illustrations import source_candidates
class PageImagesTests(unittest.TestCase):
    def test_article_image_discovery_and_rights(self):
        url='https://www.manga-news.com/article'
        item={'url':url,'title':'Sakamoto Days prend fin'}
        html='<meta property="og:image" content="/cover.jpg"><article><img data-src="/inside.jpg"></article><script type="application/ld+json">{"@type":"ImageObject","contentUrl":"/official.jpg","caption":"Sakamoto Days","creator":{"name":"Auteur"},"license":"https://creativecommons.org/licenses/by/4.0/"}</script>'
        self.assertEqual(len(discover(html,url)),3)
        valid=list(source_candidates(html,item))
        self.assertEqual(len(valid),2)
        self.assertTrue(valid[0]['image_url'].endswith('/official.jpg'))
        self.assertEqual(len(list(source_candidates(html.replace('creativecommons.org','example.org'),item))),1)
