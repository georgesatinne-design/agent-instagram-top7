import datetime as dt
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from actus_9e_art.design_news import render
from actus_9e_art.collecte import collect
class NoTechnicalFooters(unittest.TestCase):
    def test_all_six_pages(self):
        day=dt.date(2026,11,30);items=collect(day);calls=[]
        from actus_9e_art import design_news as design
        original=design.fit
        def capture(d,text,*a,**kw):
            calls.append(text)
            return original(d,text,*a,**kw)
        with TemporaryDirectory() as folder,patch.object(design,'fit',side_effect=capture):
            self.assertEqual(len(render(items,folder,day,proofs=[{'correspondance':'test'}]*5)),6)
        # A publisher name can legitimately be part of the news itself (e.g. ACBD).
        # Only standalone attribution labels are forbidden, not editorial text.
        self.assertFalse(any(t.strip() == x['source'] for x in items for t in calls))
        self.assertFalse(any(any(w in t.lower() for w in ('crédits en légende','visuel documentaire','titre relayé','sans illustration','source /','source :','sources en légende')) for t in calls))
