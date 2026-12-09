import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from illyadera_queue import planned_slots
from manga_buffer_auto import VERSION_PUBLIQUE,public_media_base,public_media_path

NOW=dt.datetime(2026,12,8,9,tzinfo=dt.timezone.utc)
REPO='fixture/repo'
EDITION='MANGA_2026-11-29'
BD='BD_2026-11-29'
BD_TEXT='📚 TOP 7 BD — Ventes DU 23/11 AU 29/11/2026'

class CommonTopPreflightTests(unittest.TestCase):
    def test_manga_path_and_version(self):
        path=public_media_path(EDITION)
        self.assertEqual(path.as_posix(),f'public_media/{EDITION}/'+VERSION_PUBLIQUE.replace('manga_','MANGA_',1))
        self.assertEqual(public_media_base(REPO,EDITION),f'https://raw.githubusercontent.com/{REPO}/main/{path.as_posix()}/')
        with self.assertRaises(ValueError):public_media_path('../bad')
        with self.assertRaises(ValueError):public_media_base('../repo',EDITION)

    def test_arbitrage_manga_uses_actual_public_version(self):
        payload={'assets':[{'image':{'url':public_media_base(REPO,EDITION)+'01.png'}}],'dueAt':'2026-12-08T17:00:00.000Z'}
        with tempfile.TemporaryDirectory() as td,patch('illyadera_queue.ROOT',Path(td)),patch('intentions_tops.lookup',return_value=None),patch('manga_buffer_auto.construire',return_value=payload) as build,patch('media_preflight.verify_public_assets') as verify:
            self.assertEqual(planned_slots('MANGA',NOW,preflight=True,edition=EDITION,repo=REPO),[payload['dueAt']])
            self.assertEqual(build.call_args.args[1],public_media_base(REPO,EDITION))
            verify.assert_called_once_with(payload['assets'])

    def test_bd_requires_real_payload_and_signature(self):
        assets=[{'image':{'url':'https://raw.githubusercontent.com/fixture/repo/main/01.png'}}]
        payload={'text':BD_TEXT,'assets':assets,'dueAt':'2026-12-11T16:00:00.000Z'}
        with tempfile.TemporaryDirectory() as td,patch('illyadera_queue.ROOT',Path(td)),patch('intentions_tops.lookup',return_value=None),patch('buffer_client.draft_payload',return_value={'variables':{'input':payload}}),patch('media_preflight.verify_public_assets') as verify:
            with patch.dict(os.environ,{'SIGNATURE':'a'*64}):
                self.assertEqual(planned_slots('BD',NOW,preflight=True,edition=BD,repo=REPO),[payload['dueAt']])
                self.assertEqual(verify.call_args.args[0],assets)
            verify.reset_mock()
            with patch.dict(os.environ,{'SIGNATURE':''}),self.assertRaises(RuntimeError):
                planned_slots('BD',NOW,preflight=True,edition=BD,repo=REPO)
            verify.assert_not_called()

    def test_bd_reserved_edition_never_arbitrates_again(self):
        with tempfile.TemporaryDirectory() as td,patch('illyadera_queue.ROOT',Path(td)),patch('intentions_tops.lookup',return_value={'etat':'CREATION_EN_COURS'}),patch('buffer_client.draft_payload') as build:
            self.assertEqual(planned_slots('BD',NOW,preflight=True,edition=BD,repo=REPO),[])
            build.assert_not_called()

    def test_manga_workflow_paths_share_version_helper(self):
        workflow=(Path(__file__).resolve().parents[1]/'.github/workflows/manga_top7_collecte.yml').read_text()
        self.assertIn('dest=public_media_path(edition)',workflow)
        self.assertIn('public_media_base(os.environ',workflow)
