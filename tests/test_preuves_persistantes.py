import datetime as dt
import unittest
from test_decouverte_structuree import row,HTML,NOW
from anecdotes_auto.decouverte_structuree import fact_from_row
from anecdotes_auto.preuves_persistantes import remember,load_pending,corroborate
class PersistentProofTests(unittest.TestCase):
    def test_cross_day_and_copy_rejected(self):
        a=fact_from_row(row(),HTML,NOW)
        r=row();r['ref']['value']='https://www.bnf.fr/exemple'
        b=fact_from_row(r,HTML,NOW+dt.timedelta(days=1))
        pending={};remember(pending,a)
        pending=load_pending(pending,NOW+dt.timedelta(days=1))
        remember(pending,b)
        self.assertIsNone(corroborate(pending[a['id']],NOW+dt.timedelta(days=1)))
        b=fact_from_row(r,HTML.replace('<main>','<main><h1>Archive</h1>'),NOW+dt.timedelta(days=1))
        remember(pending,b)
        self.assertIsNotNone(corroborate(pending[a['id']],NOW+dt.timedelta(days=1)))
        self.assertEqual(load_pending(pending,NOW+dt.timedelta(days=40)),{})
