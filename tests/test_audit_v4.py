import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from audit_coherence import audit_receipts
from audit_buffer import report
from marketing_illyadera import metrics,collect
from marketing_decisions import priorities
from anecdotes_auto.buffer import parse,Buffer,BufferError

NOW=dt.datetime(2026,11,29,tzinfo=dt.timezone.utc)
DUE='2026-12-01T17:00:00Z'

class AuditV4Tests(unittest.TestCase):
    def test_future_receipt_and_missing(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=root/'manga_buffer_receipts'/'MANGA_2026-11-22.json';p.parent.mkdir()
            p.write_text(json.dumps({'statut':'POST_PROGRAMME','id_buffer':'p','date_programmee_utc':DUE}))
            live={'id':'p','status':'scheduled','dueAt':DUE,'text':'📚 TOP 7 MANGA'}
            self.assertEqual(audit_receipts(root,[live],NOW)['par_format']['MANGA']['coherent'],1)
            self.assertEqual(audit_receipts(root,[],NOW)['par_format']['MANGA']['absent_file_future'],1)
            self.assertEqual(audit_receipts(root,[],NOW+dt.timedelta(days=4))['par_format']['MANGA']['echeance_passee_non_verifiee'],1)
    def test_duplicate_story(self):
        p={'id':'a','dueAt':'2026-11-29T19:00:00Z','text':'','metadata':{'type':'story'}}
        self.assertEqual(report([p,dict(p,id='b')])['jours_avec_plusieurs_stories'],1)
    def test_conflicting_metrics(self):
        self.assertEqual(metrics({'metrics':[{'type':'reach','value':20},{'type':'accountsReached','value':21},{'type':'follows','value':True}]}),{})
    def test_incomplete_metrics(self):
        b=Mock();b.channel_id='c'
        b.call.side_effect=[{'posts':{'edges':[],'pageInfo':{'hasNextPage':True,'endCursor':str(i)}}} for i in range(5)]
        with self.assertRaises(RuntimeError):collect(b)
    def test_naive_buffer_date(self):
        with self.assertRaises(ValueError):parse('2026-12-01T17:00:00')
    def test_priorities_without_current_audit(self):
        with tempfile.TemporaryDirectory() as td:
            result=priorities({},Path(td)/'absent.json',NOW)
            self.assertIn('ACTUALISER_AUDIT_BUFFER',result['actions'])
            self.assertFalse(result['audit_buffer_frais'])
