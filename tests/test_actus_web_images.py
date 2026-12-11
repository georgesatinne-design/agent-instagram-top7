import unittest
from unittest.mock import patch
from actus_9e_art.web_images import confirms,web_candidates
class WebImagesTests(unittest.TestCase):
    def test_exact_subject(self):
        self.assertTrue(confirms('Sakamoto Days — couverture','Sakamoto Days'))
        self.assertFalse(confirms('Sakamoto et les beaux days','Sakamoto Days'))
    def test_secondary_page_requires_subject(self):
        item={'title':'Sakamoto Days prend fin','url':'https://example.org/news','image_sources':['https://example.com/book']}
        with patch('actus_9e_art.web_images.search_pages',return_value=[]),patch('actus_9e_art.web_images.public_url',return_value=True),patch('actus_9e_art.web_images.fetch_public',return_value='<title>Sakamoto Days</title><meta property="og:image" content="https://example.com/cover.jpg">'):
            self.assertEqual(len(list(web_candidates(item,None,['Sakamoto Days']))),1)
        with patch('actus_9e_art.web_images.search_pages',return_value=[]),patch('actus_9e_art.web_images.public_url',return_value=True),patch('actus_9e_art.web_images.fetch_public',return_value='<title>Autre manga</title><meta property="og:image" content="https://example.com/cover.jpg">'):
            self.assertEqual(list(web_candidates(item,None,['Sakamoto Days'])),[])
