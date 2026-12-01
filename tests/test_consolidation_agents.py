import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from actus_9e_art import run
from anecdotes_auto import recherche_images as ri
from calendrier_editorial import reserved_kind, slot_on
from image_policy import open_credit_license

class ConsolidationTests(unittest.TestCase):
    def test_outside_window_clears_stale_plan_without_buffer(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(run,'OUT',Path(tmp)), patch.object(run,'Buffer',side_effect=AssertionError('Buffer interdit')):
            run.write(Path(tmp)/'plan.json',{'stale':True})
            now=dt.datetime(2026,12,1,12,tzinfo=dt.timezone.utc)
            run.prepare('test/repo',now=now)
            plan=run.read(Path(tmp)/'plan.json')
            self.assertTrue(plan['skip'])
            self.assertEqual(plan['reason'],'HORS_FENETRE_COLLECTE')
            self.assertNotIn('stale',plan)
            run.send(now=now)

    def test_commons_attribution_complete_and_restricted(self):
        class Reply:
            def raise_for_status(self): pass
            def json(self):
                rows=[]
                for name,label,url,artist in [
                    ('zero','CC0 1.0','',''),
                    ('by','CC BY 4.0','https://creativecommons.org/licenses/by/4.0/','Artist'),
                    ('missing','CC BY 4.0','',''),
                    ('nc','CC BY-NC 4.0','https://creativecommons.org/licenses/by-nc/4.0/','Artist'),
                    ('sa','CC BY-SA 4.0','https://creativecommons.org/licenses/by-sa/4.0/','Artist')]:
                    rows.append({'title':'File:'+name+'.jpg','imageinfo':[{'mime':'image/jpeg','url':'https://upload.wikimedia.org/example.jpg','extmetadata':{k:{'value':v} for k,v in [('LicenseShortName',label),('LicenseUrl',url),('Artist',artist)]}}]})
                return {'query':{'pages':rows}}
        class Session:
            def get(self,*a,**kw): return Reply()
        self.assertEqual({x['title'] for x in ri._commons_results('test',Session())},{'zero.jpg','by.jpg','sa.jpg'})

    def test_central_slots_unchanged(self):
        for day,kind,hour in [(7,'ACTUS',18),(8,'MANGA',18),(10,'COMICS_HEBDO',18),(11,'BD',17),(13,'COMICS_MENSUEL',18)]:
            d=dt.date(2026,12,day)
            self.assertEqual(reserved_kind(d),kind)
            self.assertEqual(slot_on(d).hour,hour)

    def test_migration_explicit(self):
        workflow=(Path(__file__).resolve().parents[1]/'.github/workflows/actus_9e_art.yml').read_text()
        self.assertIn('default: false',workflow)
        self.assertEqual(workflow.count('inputs.migrate_anecdotes == true'),2)
