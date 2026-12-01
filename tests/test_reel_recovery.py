import tempfile,unittest
from pathlib import Path
import requests
from reel_recovery import Recovery
from reel_benchmark_recovery import get_with_retry
class RecoveryTests(unittest.TestCase):
    def test_alternative_and_verified_resume(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'piece';calls=[]
            def bad():calls.append('bad');raise ValueError('erreur')
            def good():calls.append('good');p.write_text('preuve')
            r=Recovery(td);r.run('render',{'a':1},['piece'],[('a',bad),('b',good)])
            self.assertEqual(calls,['bad','good'])
            Recovery(td).run('render',{'a':1},['piece'],[('b',good)])
            self.assertEqual(calls,['bad','good'])
            p.write_text('corrompu')
            Recovery(td).run('render',{'a':1},['piece'],[('b',good)])
            self.assertEqual(calls,['bad','good','good'])
    def test_never_accept_invalid_output(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'piece'
            def fail():raise ValueError('contrôle bloquant')
            r=Recovery(td)
            with self.assertRaises(RuntimeError):r.run('render',{},['piece'],[('a',lambda:p.write_text('bad')),('b',lambda:p.write_text('bad'))],validate=fail)
            self.assertEqual(r.data['stages']['render']['state'],'BLOQUE')
            self.assertFalse(r.data['publication_allowed'])
    def test_transient_then_success(self):
        calls=[]
        def action():
            calls.append(1)
            if len(calls)<3:raise requests.Timeout()
            return 'ok'
        self.assertEqual(get_with_retry(action,sleep=lambda _:None),'ok')
        self.assertEqual(len(calls),3)
    def test_license_no_retry(self):
        calls=[]
        def action():calls.append(1);raise ValueError('licence refusée')
        with self.assertRaises(ValueError):get_with_retry(action,sleep=lambda _:None)
        self.assertEqual(len(calls),1)
