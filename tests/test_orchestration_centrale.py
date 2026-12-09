import re
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'.github'/'workflows'
CENTRAL=ROOT/'illyadera_orchestration.yml'
def schedules(s):
    return re.findall(r"^    - cron: '([^']+)'\s*\n      timezone: 'Europe/Paris'",s,re.M)
def blocks(s):
    return re.findall(r'^  (\w+):\n((?:    .*\n|\n)+)',s.split('\njobs:\n',1)[1],re.M)
class CentralTests(unittest.TestCase):
    def test_exact_routes(self):
        src=CENTRAL.read_text()
        expected={p.name for p in ROOT.glob('*.yml') if p!=CENTRAL and schedules(p.read_text())}
        mapped=set();all_crons=set()
        for name,body in blocks(src):
            path=re.search(r'uses: \./\.github/workflows/([^\n]+)',body)[1]
            self.assertNotIn(path,mapped);mapped.add(path)
            wanted=set(schedules((ROOT/path).read_text()))
            actual=set(re.findall(r"github.event.schedule == '([^']+)'",body))
            self.assertEqual(actual,wanted,name);all_crons.update(actual)
            self.assertIn('central_call: true',body)
        self.assertEqual(mapped,expected)
        self.assertEqual(set(schedules(src)),all_crons)
        self.assertEqual(len(schedules(src)),len(all_crons))
    def test_exclusive_routing(self):
        src=CENTRAL.read_text()
        self.assertNotIn('\nconcurrency:',src)
        self.assertNotIn('pull_request:',src)
        for name,body in blocks(src):
            child=(ROOT/(name+'.yml')).read_text()
            self.assertIn("vars.ILLYADERA_CENTRAL_PUBLICATION != '0'",body)
            self.assertIn("github.ref == 'refs/heads/main'",body)
            self.assertIn('workflow_call:',child)
            self.assertIn("inputs.central_call == true && vars.ILLYADERA_CENTRAL_PUBLICATION != '0' && github.event_name == 'schedule'",child)
            self.assertIn("inputs.central_call != true && (github.event_name != 'schedule' || vars.ILLYADERA_CENTRAL_PUBLICATION == '0')",child)
    def test_named_secrets(self):
        src=CENTRAL.read_text()
        self.assertNotIn('secrets: inherit',src)
        for name,body in blocks(src):
            child=(ROOT/(name+'.yml')).read_text()
            if 'secrets.BUFFER_API_KEY' in child:
                self.assertIn('group: illyadera-buffer-operations',child)
                for k in ('BUFFER_API_KEY','BUFFER_CHANNEL_ID','BUFFER_ORGANIZATION_ID'):
                    self.assertIn('secrets.'+k,body)
                self.assertIn('github.run_attempt }}-'+name,child)
            else:
                self.assertNotIn('secrets:',body)
    def test_reels_and_manual_migration(self):
        self.assertIn('./.github/workflows/reels_illyadera.yml',CENTRAL.read_text())
        self.assertIn("github.event_name == 'workflow_dispatch'",(ROOT/'actus_9e_art.yml').read_text())

    def test_default_and_rollback_are_exclusive(self):
        for flag in ('','0','1'):
            for event in ('schedule','push','workflow_dispatch'):
                direct=event!='schedule' or flag=='0'
                central=event=='schedule' and flag!='0'
                self.assertEqual(int(direct)+int(central),1)
