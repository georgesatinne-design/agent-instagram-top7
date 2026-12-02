import tempfile,unittest
from pathlib import Path
from reel_recovery import Recovery
from reel_cross_run import restore_verified
class CrossRunTests(unittest.TestCase):
    def test_restore_and_revalidate(self):
        with tempfile.TemporaryDirectory() as td:
            a=Path(td)/'a';b=Path(td)/'b';a.mkdir();b.mkdir()
            r=Recovery(a);r.run('mix',{'voice':'x'},['mix.wav'],[('generate',lambda:(a/'mix.wav').write_bytes(b'valid'))])
            self.assertEqual(restore_verified(a,b,{'mix'}),['mix'])
            Recovery(b).run('mix',{'voice':'x'},['mix.wav'],[('never',lambda:self.fail('recalcul inutile'))])
            (a/'mix.wav').write_bytes(b'changed')
            self.assertEqual(restore_verified(a,b,{'mix'}),[])
    def test_wrong_input_recomputed(self):
        with tempfile.TemporaryDirectory() as td:
            a=Path(td)/'a';b=Path(td)/'b';a.mkdir();b.mkdir()
            Recovery(a).run('mix',{'v':1},['mix.wav'],[('first',lambda:(a/'mix.wav').write_bytes(b'a'))])
            restore_verified(a,b,{'mix'})
            Recovery(b).run('mix',{'v':2},['mix.wav'],[('new',lambda:(b/'mix.wav').write_bytes(b'b'))])
            self.assertEqual((b/'mix.wav').read_bytes(),b'b')
