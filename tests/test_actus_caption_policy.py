import datetime as dt
import unittest
from actus_9e_art.run import caption
from image_policy import caption_free
from qualite_publication import check_news_plan
class CaptionPolicy(unittest.TestCase):
    def test_no_public_sources(self):
        text=caption([{'title':'Une annonce','source':'ACBD','url':'https://example.org'}],dt.date(2026,11,30))
        self.assertNotIn('ACBD',text)
        self.assertNotIn('https://',text)
        self.assertNotIn('Source :',text)
    def test_attribution_required(self):
        self.assertFalse(caption_free({'licence':'CC BY 4.0'}))
        self.assertTrue(caption_free({'licence':'CC0 1.0'}))
    def test_invalid_plan(self):
        with self.assertRaises(ValueError):check_news_plan({})
