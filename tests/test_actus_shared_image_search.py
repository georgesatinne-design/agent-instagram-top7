import unittest
from unittest.mock import patch
from illyadera_image_search import exact_book_candidates
class SharedImageTests(unittest.TestCase):
    def test_catalogue_bridge(self):
        item={'url':'https://example.com/news','books':[{'title':'Detroit Roma','isbn':'9782377319145'}]}
        class Session:
            get=None
        with patch('isbn_catalogues.candidates',return_value=[('catalogue','https://example.com/cover.jpg',{'page':'https://example.com/book','ean':'9782377319145'})]):
            self.assertEqual(list(exact_book_candidates(item,Session()))[0]['recoupement']['ean'],'9782377319145')
