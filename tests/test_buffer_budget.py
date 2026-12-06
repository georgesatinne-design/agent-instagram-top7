import tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from buffer_budget import reserve,observe,load,save,INITIAL_UNTIL,BufferCooldown,guarded_post
class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'state.json';self.now=INITIAL_UNTIL+100
    def test_confirmed_cooldown_without_api_call(self):
        with patch.dict('os.environ',{'ILLYADERA_BUFFER_BUDGET':str(self.path)}),patch('buffer_budget.time.time',return_value=INITIAL_UNTIL-10):
            post=Mock()
            with self.assertRaises(BufferCooldown):guarded_post(post,'https://api.buffer.com')
            post.assert_not_called()
    def test_cooldown_survives_next_process(self):
        reserve(self.path,self.now)
        observe(self.path,Mock(status_code=429,headers={'Retry-After':'3600'}),self.now)
        with self.assertRaises(BufferCooldown):reserve(self.path,self.now+3599)
        reserve(self.path,self.now+3606)
    def test_server_remaining_zero_before_429(self):
        reserve(self.path,self.now)
        observe(self.path,Mock(status_code=200,headers={'RateLimit':'"100-in-15min";r=2;t=100, "1000-in-30days"; r=0; t=7200'}),self.now)
        with self.assertRaises(BufferCooldown):reserve(self.path,self.now+100)
    def test_local_rolling_budget(self):
        for i in range(25):reserve(self.path,self.now+i)
        with self.assertRaises(BufferCooldown):reserve(self.path,self.now+30)
        reserve(self.path,self.now+901)
    def test_unknown_429_is_not_retried(self):
        reserve(self.path,self.now)
        observe(self.path,Mock(status_code=429,headers={}),self.now)
        with self.assertRaises(BufferCooldown):reserve(self.path,self.now+3600)
    def test_corrupt_state_never_permits_mutation(self):
        self.path.write_text('broken')
        post=Mock()
        with patch.dict('os.environ',{'ILLYADERA_BUFFER_BUDGET':str(self.path)}):
            with self.assertRaises(ValueError):guarded_post(post,'https://api.buffer.com')
        post.assert_not_called()
