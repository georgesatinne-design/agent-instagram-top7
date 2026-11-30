import unittest
from actus_9e_art.book_images import valid_isbn,book_candidates
from unittest.mock import patch
class BookImagesTests(unittest.TestCase):
    def test_isbn(self):
        self.assertTrue(valid_isbn('9782377319145'))
        self.assertFalse(valid_isbn('9782377319146'))
    def test_verified_book(self):
        item={'url':'https://example.com/news','title':'Prix BD','body':'Detroit Roma est finaliste','books':[{'title':'Detroit Roma','author':'Elene Usdin','isbn':'9782377319145','notice':'https://example.com/book'}]}
        with patch('actus_9e_art.book_images.fetch_public',return_value='<p>Detroit Roma, Elene Usdin, ISBN 978-2-37731-914-5</p>'):
            self.assertEqual(len(list(book_candidates(item,None))),1)
