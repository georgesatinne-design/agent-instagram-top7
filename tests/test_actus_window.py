import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from actus_9e_art import run
from calendrier_editorial import PARIS

class ActusWindowTests(unittest.TestCase):
    def test_late_monday_replaces_stale_plan_and_never_calls_buffer(self):
        now=dt.datetime(2026,12,7,17,30,tzinfo=PARIS)
        with tempfile.TemporaryDirectory() as td, patch.object(run,'OUT',Path(td)), patch.object(run,'collect') as collect, patch.object(run,'Buffer') as buffer:
            (Path(td)/'plan.json').write_text('{"etat":"PRET"}')
            run.prepare('fixture/repo',now=now)
            plan=json.loads((Path(td)/'plan.json').read_text())
            self.assertEqual(plan['etat'],'HORS_FENETRE')
            self.assertTrue(plan['skip'])
            run.send(now=now)
            collect.assert_not_called();buffer.assert_not_called()
    def test_existing_confirmed_edition_needs_no_buffer(self):
        now=dt.datetime(2026,12,7,10,tzinfo=PARIS)
        with tempfile.TemporaryDirectory() as td, patch.object(run,'OUT',Path(td)/'out'), patch.object(run,'STATE',Path(td)), patch.object(run,'Buffer') as buffer, patch.object(run,'collect') as collect:
            (Path(td)/'2026-12-07.json').write_text('{"etat":"PROGRAMME","revision":1}')
            run.prepare('fixture/repo',now=now)
            run.send(now=now)
            collect.assert_not_called();buffer.assert_not_called()
