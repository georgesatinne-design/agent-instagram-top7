import datetime as dt
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from actus_9e_art.design_news import render,BG,YELLOW,VERSION
from actus_9e_art.collecte import collect
class NewsDesignTests(unittest.TestCase):
    def test_six_pages_and_colors(self):
        day=dt.date(2026,11,30)
        with tempfile.TemporaryDirectory() as tmp:
            names=render(collect(day),Path(tmp),day)
            self.assertEqual(len(names),6)
            for n in names:
                with Image.open(Path(tmp)/n) as im:
                    self.assertEqual(im.size,(1080,1350))
                    self.assertEqual(im.getpixel((0,0)),(48,20,63))
                    self.assertEqual(im.getpixel((800,513)),(255,222,50))
    def test_requires_five_news(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):render([],Path(tmp),dt.date(2026,11,30))
