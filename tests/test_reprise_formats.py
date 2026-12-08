import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from reprise_formats import recover_record,reconcile_formats
from reconciliation_auto import read_json,save_json

NOW=dt.datetime(2026,12,8,9,tzinfo=dt.timezone.utc)
DAY='2026-12-08'
DUE='2026-12-08T19:00:00Z'

class FormatRecoveryTests(unittest.TestCase):
    def story(self):
        return {'date':DAY,'due':DUE,'etat':'EN_COURS','text':'📲 STORY ILLYADERA',
                'mutation_id_confirme':'p'}
    def post(self):
        return {'id':'p','dueAt':DUE,'status':'scheduled','text':'',
                'schedulingType':'automatic','metadata':{'type':'story'}}
    def test_story_blank_caption_with_confirmed_identity(self):
        self.assertEqual(recover_record('STORY',self.story(),[self.post()],NOW)['etat'],'PROGRAMME')
    def test_no_confirmation_no_adoption(self):
        r=self.story();r.pop('mutation_id_confirme')
        self.assertIsNone(recover_record('STORY',r,[self.post()],NOW))
    def test_manual_wrong_format_or_duplicate_never_adopted(self):
        p=self.post()
        for rows in ([dict(p,schedulingType='notification')],[dict(p,metadata={'type':'post'})],[p,p],[dict(p,id='other')]):
            self.assertIsNone(recover_record('STORY',self.story(),rows,NOW))
    def test_expired_is_not_confirmation_or_retry(self):
        self.assertEqual(recover_record('STORY',self.story(),[],NOW+dt.timedelta(days=1))['etat'],'EXPIRE_INCERTAIN')
    def test_cancel_absence_not_proof(self):
        self.assertIsNone(recover_record('STORY',dict(self.story(),etat='ANNULATION_EN_COURS'),[],NOW))
    def test_reel_requires_confirmed_response_and_changed_source(self):
        day='2026-12-09';due=day+'T17:00:00Z'
        r={'date':day,'due':due,'etat':'EN_COURS','text':'📚 ANECDOTE BD','id_buffer':'p',
           'mutation_id_confirme':'p','sources_avant':['old']}
        p={'id':'p','dueAt':due,'status':'scheduled','text':r['text'],'schedulingType':'automatic','metadata':{'type':'reel'}}
        self.assertIsNone(recover_record('REEL',r,[p],NOW,video_sources=lambda _:['old']))
        self.assertEqual(recover_record('REEL',r,[p],NOW,video_sources=lambda _:['new'])['source_buffer'],'new')
    def test_audit_writes_only_proven_record(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=root/'stories_state'/(DAY+'.json')
            save_json(p,self.story())
            result=reconcile_formats(root,[self.post()],NOW,read=read_json,write=save_json)
            self.assertEqual(result,{'STORY_PROGRAMME':1})
            self.assertEqual(read_json(p)['id_buffer'],'p')
