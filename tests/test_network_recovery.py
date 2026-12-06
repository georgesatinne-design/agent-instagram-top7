import datetime as dt
import unittest
from unittest.mock import Mock
import requests
from reseau_illyadera import read_request,graphql_request
from pilotage_illyadera import duration_summary,inspect_runs

class NetworkRecoveryTests(unittest.TestCase):
    def test_read_retries_but_mutation_never(self):
        response=Mock(status_code=200)
        call=Mock(side_effect=[requests.Timeout(),response])
        with unittest.mock.patch('reseau_illyadera.time.sleep'):
            self.assertIs(read_request(call,'url',pause=lambda _:None),response)
        self.assertEqual(call.call_count,2)
        call=Mock(side_effect=requests.Timeout())
        with self.assertRaises(requests.Timeout):
            graphql_request(call,'url',query='mutation Create { createPost }')
        self.assertEqual(call.call_count,1)
    def test_long_rate_limit_no_retry(self):
        response=Mock(status_code=429,headers={'Retry-After':'120'})
        call=Mock(return_value=response)
        self.assertIs(read_request(call,'url',pause=lambda _:None),response)
        self.assertEqual(call.call_count,1)
    def test_buffer_429_without_retry_header_stops(self):
        response=Mock(status_code=429,headers={})
        call=Mock(return_value=response)
        self.assertIs(graphql_request(call,'url',query='query Queue { posts }'),response)
        self.assertEqual(call.call_count,1)
    def test_transient_http(self):
        bad=Mock(status_code=503,headers={})
        good=Mock(status_code=200)
        call=Mock(side_effect=[bad,good])
        self.assertIs(read_request(call,'url',pause=lambda _:None),good)
        bad.close.assert_called_once()
    def test_duration_and_manual_cadence(self):
        run={'id':1,'status':'completed','conclusion':'success','created_at':'2026-11-01T00:00:00Z','run_started_at':'2026-11-01T00:00:10Z','updated_at':'2026-11-01T00:01:10Z'}
        self.assertEqual(duration_summary([run])['duree_mediane_s'],60)
        self.assertEqual(duration_summary([run])['attente_mediane_s'],10)
        now=dt.datetime(2026,11,29,tzinfo=dt.timezone.utc)
        self.assertEqual(inspect_runs([run],None,now)['etat'],'OK')
