import tempfile,unittest
from pathlib import Path
from illyadera_reels.editor import ROOT,inventory,references,check,write,CYCLE
class AuthorTests(unittest.TestCase):
    def test_reference_material_and_exact_mix(self):
        r=references()
        self.assertEqual(len(r["style"]),9)
        self.assertEqual({k:CYCLE.count(k) for k in set(CYCLE)},{"popular":5,"discoveries":3,"heritage":2})
        self.assertTrue(all(any(x["category"]==k for x in inventory()) for k in set(CYCLE)))
    def test_short_script_cannot_be_approved(self):
        d=next(x for x in inventory() if x["id"]=="asterix-idefix-lecteurs")
        self.assertTrue(check("Le nom Idéfix est choisi par les lecteurs.",d))
        self.assertTrue(any("Année" in x for x in check("En 2099.",d)))
    def test_failed_writer_does_not_pass_documentary_notes_as_a_script(self):
        d=next(x for x in inventory() if x["id"]=="asterix-idefix-lecteurs")
        def broken(*a,**k):raise TimeoutError("local model unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);r=write(d,references(),out,broken)
            self.assertEqual(r["status"],"NO_SCRIPT")
            self.assertFalse((out/"narration.txt").exists())
            self.assertFalse(r["publication_allowed"])
    def test_bad_draft_preserved_and_flagged(self):
        d=next(x for x in inventory() if x["id"]=="verbeek-bd-a-retourner")
        def short(*a,**k):return "Une planche est retournée."
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);r=write(d,references(),out,short)
            self.assertEqual(r["status"],"NEEDS_REVIEW")
            self.assertTrue((out/"narration.txt").is_file())
            self.assertTrue(r["mechanical_issues"])
            self.assertFalse(r["publication_allowed"])
