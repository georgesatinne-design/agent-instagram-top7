"""Une légende commune ne rend jamais un Reel ou un post manuel modifiable."""
import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

from anecdotes_auto.buffer import Buffer,is_anecdote,is_anecdote_carousel
from illyadera_queue import free_capacity_for_priority
from stories_illyadera import principal_failed,today_posts
from calendrier_editorial import PARIS
from test_illyadera_queue import FakeBuffer,make_post,owned,TODAY,at

class ProtectionFormatsTests(unittest.TestCase):
    def test_caption_distinct_from_mutable_format(self):
        p={'text':'📚 ANECDOTE DU 9e ART','metadata':{'type':'post'},'schedulingType':'automatic'}
        self.assertTrue(is_anecdote_carousel(p))
        for meta in ({'type':'reel'},{'type':'reels'},{'type':'story'},None,{}):
            row=dict(p,metadata=meta)
            self.assertTrue(is_anecdote(row))
            self.assertFalse(is_anecdote_carousel(row))
        self.assertFalse(is_anecdote_carousel(dict(p,schedulingType='notification')))
        self.assertFalse(is_anecdote_carousel(dict(p,schedulingType=None)))

    def test_queue_never_releases_reel_manual_or_shifted_post(self):
        for change in ({'metadata':{'type':'reel'}},{'schedulingType':'notification'},
                       {'dueAt':(dt.datetime.fromisoformat(at(3).replace('Z','+00:00'))+dt.timedelta(seconds=30)).isoformat()}):
            with self.subTest(change=change),tempfile.TemporaryDirectory() as td:
                posts=[make_post(1,3)]
                registry=owned(posts,0)
                posts[0].update(change);b=FakeBuffer(posts)
                with self.assertRaises(RuntimeError):
                    free_capacity_for_priority(at(3),buffer=b,registry=registry,registry_path=Path(td)/'r.json',now=TODAY)
                self.assertEqual(b.deleted,[])

    def test_live_unknown_format_is_not_eligible(self):
        b=Buffer(api_key='fixture',channel_id='chan',organization_id='org')
        p=make_post(1,3,'📚 ANECDOTE DU 9e ART')
        b.call=Mock(return_value={'posts':{'pageInfo':{'hasNextPage':False},'edges':[{'node':p}]}})
        self.assertFalse(is_anecdote_carousel(b.list_scheduled()[0]))

    def test_pending_intention_is_not_preempted(self):
        posts=[make_post(1,3)];registry=owned(posts,0)
        next(iter(registry.values()))['intention_envoi']={'operation':'edit'}
        b=FakeBuffer(posts)
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(RuntimeError):
                free_capacity_for_priority(at(3),buffer=b,registry=registry,registry_path=Path(td)/'r.json',now=TODAY)
        self.assertFalse(b.deleted)

    def test_story_cancellation_distinguishes_failure_from_delay(self):
        day=dt.date(2026,12,7);now=dt.datetime(2026,12,7,19,tzinfo=PARIS)
        r={'etat':'PROGRAMME','id_post_principal':'principal'}
        p={'id':'principal','dueAt':'2026-12-07T17:00:00Z','text':'📚 ANECDOTE BD'}
        self.assertTrue(principal_failed([],r,day,now))
        self.assertTrue(principal_failed([dict(p,status='error')],r,day,now))
        for status in ('scheduled','sending','sent'):
            self.assertFalse(principal_failed([dict(p,status=status)],r,day,now))
        self.assertFalse(principal_failed([dict(p,id='replacement',status='sent')],r,day,now))
        self.assertFalse(principal_failed([],dict(r,etat='ANNULATION_EN_COURS'),day,now))

    def test_incomplete_story_history_does_not_authorize_cancel(self):
        b=Mock(channel_id='chan')
        b.call.return_value={'posts':{'pageInfo':{'hasNextPage':False}}}
        with self.assertRaises(RuntimeError):today_posts(b,dt.date(2026,12,7))
