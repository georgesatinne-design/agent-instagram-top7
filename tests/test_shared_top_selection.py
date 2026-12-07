import datetime as dt
import re
import unittest
from unittest.mock import Mock,patch
from buffer_client import scheduled_selection,BD_HEADER

START='2026-12-11T00:00:00Z'
END='2026-12-12T00:00:00Z'
POST={'id':'p','status':'scheduled','channelId':'c','dueAt':'2026-12-11T16:00:00Z',
      'text':'📚 TOP 7 BD','metadata':{'type':'post'},'schedulingType':'automatic'}

class SharedTopSelectionTests(unittest.TestCase):
    def read(self,rows,*,complete=True):
        query=Mock(side_effect=[{'account':{'organizations':[{'id':'org'}]}},
            {'posts':{'pageInfo':{'hasNextPage':not complete},'edges':[{'node':p} for p in rows]}}])
        return scheduled_selection('fixture','c',START,END,post=Mock(),header=BD_HEADER,graphql=query)

    def test_correct_format(self):
        self.assertEqual(self.read([POST]),[POST])
    def test_other_format_not_selected(self):
        self.assertEqual(self.read([dict(POST,text='TOP 7 MANGA')]),[])
    def test_manual_or_reel_never_authorizes_mutation(self):
        for changed in ({'schedulingType':'notification'},{'metadata':{'type':'reel'}}):
            with self.subTest(changed=changed),self.assertRaises(RuntimeError):
                self.read([dict(POST,**changed)])
    def test_partial_or_duplicate_page_blocked(self):
        with self.assertRaises(RuntimeError):self.read([],complete=False)
        with self.assertRaises(RuntimeError):self.read([POST,POST])
    def test_missing_format_in_durable_production_blocked(self):
        row={k:v for k,v in POST.items() if k!='metadata'}
        with patch.dict('os.environ',{'ILLYADERA_DURABLE_JOURNAL':'1'}):
            with self.assertRaises(RuntimeError):self.read([row])
    def test_outside_window_in_durable_production_blocked(self):
        with patch.dict('os.environ',{'ILLYADERA_DURABLE_JOURNAL':'1'}):
            with self.assertRaises(RuntimeError):self.read([dict(POST,dueAt='2026-12-13T16:00:00Z')])
