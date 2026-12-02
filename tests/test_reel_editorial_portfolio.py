import unittest
from collections import Counter
from reel_editorial_portfolio import CYCLE,classify,plan
class PortfolioTests(unittest.TestCase):
    def row(self,id,theme='COULISSES',status='QUALIFY'):
        return {'id':id,'theme':theme,'status':status,'archives':[1]}
    def test_ten_slots(self):
        self.assertEqual(Counter(CYCLE),{'popular':5,'discoveries':3,'heritage':2})
    def test_popular_overrides_theme(self):
        self.assertEqual(classify(self.row('asterix-idefix-lecteurs')),'popular')
        self.assertEqual(classify(self.row('verbeek-bd-a-retourner')),'discoveries')
        self.assertEqual(classify(self.row('mccay-pseudonyme-silas')),'heritage')
    def test_no_fill_with_unrelated_archive(self):
        rows=[self.row('mccay-pseudonyme-silas'),self.row('yellowkid-guerre-journaux')]
        selected,report=plan(rows,10)
        self.assertEqual(len(selected),2)
        self.assertEqual(report['deficits'],{'popular':5,'discoveries':3})
    def test_exclude_trivial_and_unverified(self):
        selected,report=plan([self.row('lucky-luke-80'),self.row('asterix-idefix-lecteurs',status='RESEARCH')],1)
        self.assertEqual(selected,[])
