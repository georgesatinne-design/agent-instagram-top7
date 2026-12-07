import datetime as dt
import unittest
from unittest.mock import Mock
from publication_delivery import recent,evaluate
from anecdotes_auto.buffer import BufferError

NOW=dt.datetime(2026,12,25,12,tzinfo=dt.timezone.utc)
DUE=NOW-dt.timedelta(days=1)
START=NOW-dt.timedelta(days=7)
END=NOW-dt.timedelta(hours=2)
TEXT='📚 TOP 7 BD — test'
def post(**kw):
    return {'id':'p','channelId':'c','dueAt':DUE.isoformat(),'status':'sent','sentAt':DUE.isoformat(),'text':TEXT,'externalLink':'https://www.instagram.com/p/TEST/','schedulingType':'automatic',**kw}
class DeliveryTests(unittest.TestCase):
    def result(self,p):
        return evaluate([('BD','p',DUE,TEXT)],p,START,END,NOW)
    def test_sent_exact_with_link(self):
        self.assertEqual(self.result([post()])['par_format']['BD']['ENVOYE_BUFFER_LIEN_INSTAGRAM'],1)
    def test_scheduled_is_not_sent(self):
        self.assertEqual(self.result([post(status='scheduled')])['par_format']['BD']['RETARD_DIFFUSION'],1)
    def test_error_is_not_sent(self):
        self.assertEqual(self.result([post(status='error')])['par_format']['BD']['ERREUR_DIFFUSION'],1)
    def test_missing_is_not_sent(self):
        self.assertEqual(self.result([])['par_format']['BD']['ABSENT_NON_CONFIRME'],1)
    def test_wrong_text_is_not_sent(self):
        self.assertEqual(self.result([post(text='wrong')])['par_format']['BD']['DIVERGENCE'],1)
    def test_manual_is_not_automatic(self):
        self.assertEqual(self.result([post(schedulingType='notification')])['par_format']['BD']['ENVOI_NON_AUTOMATIQUE'],1)
    def test_no_fake_success_without_sent_time(self):
        self.assertEqual(self.result([post(sentAt=None)])['par_format']['BD']['ENVOI_SANS_DATE_CONFIRMEE'],1)
    def test_history_pagination(self):
        b=Mock(channel_id='c');b.organization.return_value='o'
        b.call.side_effect=[{'posts':{'edges':[{'node':post()}],'pageInfo':{'hasNextPage':True,'endCursor':'cursor'}}},{'posts':{'edges':[{'node':post(id='p2')}],'pageInfo':{'hasNextPage':False}}}]
        self.assertEqual(len(recent(b,START,END)),2)
        self.assertEqual(b.call.call_count,2)
    def test_history_incomplete(self):
        b=Mock(channel_id='c');b.organization.return_value='o'
        b.call.return_value={'posts':{'edges':[],'pageInfo':{'hasNextPage':True,'endCursor':'same'}}}
        with self.assertRaises(BufferError):recent(b,START,END)

    def test_reel_replaces_source_anecdote_without_double_count(self):
        text='📚 ANECDOTE DU 9e ART'
        rows=[('ANECDOTE','p',DUE,text),('REEL','p',DUE,text)]
        result=evaluate(rows,[post(text=text,metadata={'type':'reel'})],START,END,NOW)
        self.assertEqual(result['recus_controles'],1)
        self.assertEqual(result['par_format']['REEL']['ENVOYE_BUFFER_LIEN_INSTAGRAM'],1)
        self.assertNotIn('ANECDOTE',result['par_format'])
    def test_conflicting_receipts_not_counted_as_success(self):
        rows=[('BD','p',DUE,TEXT),('MANGA','p',DUE,'📚 TOP 7 MANGA')]
        result=evaluate(rows,[post()],START,END,NOW)
        self.assertEqual(result['par_format']['CONFLIT_RECU']['AMBIGU'],1)
    def test_missing_receipt_text_is_partial(self):
        result=evaluate([('BD','p',DUE,None)],[post()],START,END,NOW)
        self.assertEqual(result['etat'],'CONTROLE_PARTIEL')
    def test_reel_not_anecdote_without_conversion_receipt(self):
        text='📚 ANECDOTE DU 9e ART'
        result=evaluate([('ANECDOTE','p',DUE,text)],[post(text=text,metadata={'type':'reel'})],START,END,NOW)
        self.assertEqual(result['par_format']['ANECDOTE']['DIVERGENCE'],1)
    def test_malformed_registry_is_reported(self):
        import tempfile
        from pathlib import Path
        from publication_delivery import receipts
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'anecdotes_state'/'programmes.json'
            p.parent.mkdir();p.write_text('broken')
            self.assertEqual(list(receipts(Path(td))),[('RECU_INVALIDE',None,None,None)])
