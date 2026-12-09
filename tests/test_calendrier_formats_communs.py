import datetime as dt
import unittest
from calendrier_editorial import PARIS,story_slot,next_reel_day,validate_slot
from audit_buffer import report
from controle_file import final_guard
from test_illyadera_queue import FakeBuffer,make_post

class CommonCalendarTests(unittest.TestCase):
    def test_story_summer_and_winter(self):
        for day,hour in ((dt.date(2026,12,8),19),(dt.date(2027,7,8),18)):
            self.assertEqual(story_slot(day).astimezone(dt.timezone.utc).hour,hour)
            self.assertEqual(story_slot(day).hour,20)
    def test_story_wrong_time_rejected(self):
        with self.assertRaises(ValueError):
            validate_slot('STORY','2026-12-08T17:00:00Z',check_margin=False)
    def test_reel_only_wednesday(self):
        with self.assertRaises(ValueError):
            validate_slot('REEL','2026-12-10T17:00:00Z',check_margin=False)
        self.assertEqual(next_reel_day(dt.datetime(2026,12,9,16,30,tzinfo=PARIS)),dt.date(2026,12,16))
    def test_story_margin(self):
        now=dt.datetime(2026,12,8,19,45,tzinfo=PARIS)
        with self.assertRaises(ValueError):validate_slot('STORY',story_slot(now.date()),now=now)
    def test_unknown_kind_on_free_day_rejected(self):
        with self.assertRaises(ValueError):validate_slot('UNKNOWN','2026-12-09T17:00:00Z',check_margin=False)
    def test_audit_reel_on_wrong_day(self):
        p={'text':'📚 ANECDOTE BD','dueAt':'2026-12-10T17:00:00Z','metadata':{'type':'reel'}}
        self.assertEqual(report([p])['contenus_hors_calendrier'],1)
        self.assertEqual(report([p])['par_categorie'],{'REEL':1})
    def test_final_guard_rejects_changed_format_or_manual(self):
        now=dt.datetime(2026,12,8,9,tzinfo=PARIS)
        due='2026-12-08T17:00:00Z'
        p={'id':'p','status':'scheduled','text':'📚 TOP 7 MANGA','dueAt':due,'channelId':'chan','metadata':{'type':'post'},'schedulingType':'automatic'}
        def guard(row):
            return final_guard('MANGA',due,api_key='x',channel_id='chan',post=None,expected_id='p',buffer=FakeBuffer([row]),now=now)
        self.assertTrue(guard(p))
        for change in ({'metadata':{'type':'reel'}},{'schedulingType':'notification'},{'text':'📚 TOP 7 BD'}):
            with self.subTest(change=change),self.assertRaises(RuntimeError):guard(dict(p,**change))

    def test_actus_can_replace_only_exact_owned_anecdote(self):
        now=dt.datetime(2026,12,7,9,tzinfo=PARIS)
        due='2026-12-07T17:00:00Z'
        text='📚 ANECDOTE BD — sujet vérifié'
        row={'id':'p','status':'scheduled','text':text,'dueAt':due,'channelId':'chan','metadata':{'type':'post'},'schedulingType':'automatic'}
        def guard(p,proof):
            return final_guard('ACTUS',due,api_key='x',channel_id='chan',post=None,expected_id='p',buffer=FakeBuffer([p]),now=now,expected_anecdote_text=proof)
        self.assertTrue(guard(row,text))
        for p,proof in ((row,None),(row,'autre texte'),(dict(row,metadata={'type':'reel'}),text),(dict(row,schedulingType='notification'),text)):
            with self.assertRaises(RuntimeError):guard(p,proof)
