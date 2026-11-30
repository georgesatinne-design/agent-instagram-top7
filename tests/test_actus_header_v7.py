import unittest
from PIL import Image,ImageDraw
from unittest.mock import patch
from actus_9e_art.design_news import draw_header,VERSION
class HeaderV7(unittest.TestCase):
    def test_single_brand(self):
        d=ImageDraw.Draw(Image.new('RGB',(1080,1350)))
        with patch.object(d,'text',wraps=d.text) as calls:
            draw_header(d)
        self.assertEqual([c.args[1] for c in calls.call_args_list],['Illy','adera',' / LE FIL DU 9e ART'])
        self.assertEqual(VERSION,'ACTUS_NEWS_V7')
