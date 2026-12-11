import datetime as dt,unittest,tempfile
from reel_learning import assignment,evaluate,select_profile
class ReelLearningTests(unittest.TestCase):
    def test_alternance(self):
        self.assertEqual(assignment('2026-12-02'),'A')
        self.assertEqual(assignment('2026-12-09'),'B')
    def test_no_early_winner(self):
        self.assertIsNone(evaluate([{'profile':'A','partages_par_portee':.8}])['choix'])
    def test_confirmed_signal(self):
        rows=[{'edition':f'{i:02d}','profile':a,'partages_par_portee':v} for a,v in [('A',.04),('B',.01)] for i in range(6)]
        self.assertEqual(evaluate(rows)['choix'],'A')
    def test_retention_guard(self):
        rows=[{'edition':f'{i:02d}','profile':a,'partages_par_portee':v,'visionnage_normalise':w} for a,v,w in [('A',.04,.2),('B',.01,.8)] for i in range(6)]
        self.assertIsNone(evaluate(rows)['choix'])
    def test_missing_policy(self):
        with tempfile.TemporaryDirectory() as d:self.assertEqual(select_profile('2026-12-02',d),'A')
