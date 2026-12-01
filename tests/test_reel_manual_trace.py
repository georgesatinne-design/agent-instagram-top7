import tempfile
import unittest
from pathlib import Path
from reel_manual_trace import load_registry, evidence, verify_evidence, trace

class ManualTraceTests(unittest.TestCase):
    def test_exact_160_sections(self):
        self.assertEqual([x['id'] for x in load_registry()['sections']],list(range(1,161)))
    def test_missing_and_modified_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'proof.txt'
            with self.assertRaises(ValueError): evidence(td,'proof.txt')
            p.write_text('original')
            ev=evidence(td,'proof.txt')
            self.assertTrue(verify_evidence(td,ev))
            p.write_text('modified')
            self.assertFalse(verify_evidence(td,ev))
    def test_outside_directory_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError): evidence(td,'../outside')
    def test_report_not_certification(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'production_dossier.json'
            p.write_text('{}')
            r=trace(td,'brief',[p.name])
            self.assertEqual(len(r['sections']),160)
            self.assertGreater(r['documented'],0)
            self.assertEqual(r['validated'],0)
            self.assertFalse(r['publication_allowed'])
    def test_unknown_phase(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError): trace(td,'published')
