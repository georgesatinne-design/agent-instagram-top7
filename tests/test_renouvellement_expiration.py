import datetime as dt
import unittest
from unittest.mock import Mock,patch
from anecdotes_auto import renouvellement as r

class RenewalExpiryTests(unittest.TestCase):
    def test_past_not_reopened(self):
        now=dt.datetime(2026,11,29,2,tzinfo=dt.timezone.utc)
        self.assertTrue(r.expired('2026-11-28',now))
        self.assertFalse(r.expired('2026-11-29',now))
        buffer=Mock()
        buffer.list_scheduled.return_value=[]
        with patch.object(r,'DATES',{'2026-11-28':('a','b')}),patch.object(r.run,'get_registry',return_value={}),patch.object(r,'bank',return_value=[]),patch.object(r.run,'write') as write:
            r.prepare('owner/repo',buffer=buffer,now=now)
            self.assertEqual(write.call_args.args[1],{'plans':[],'erreurs':[]})
        with patch.object(r,'DATES',{'2026-11-28':('a','b')}),patch.object(r.run,'get_registry',return_value={}),patch.object(r.run,'read',return_value={'plans':[{'date':'2026-11-28','old':{},'new':{}}],'erreurs':[]}):
            r.send(buffer=buffer,now=now)
        buffer.edit_own.assert_not_called()
