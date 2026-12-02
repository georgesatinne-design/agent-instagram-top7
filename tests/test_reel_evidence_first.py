import tempfile,unittest
from pathlib import Path
from PIL import Image
from reel_evidence_first import source_script,plan,choose,handoff
from reel_adaptive_director import validate_plan
class EvidenceFirstTests(unittest.TestCase):
    def row(self):
        return {'id':'asterix-test','topic':'asterix','theme':'COULISSES','status':'QUALIFY','seed':{'hook':'Comment le lecteur découvre cette histoire ?','contexte':'Les auteurs présentent un récit dans plusieurs pages de leur journal.','fait':'Le dessinateur publie la suite de cette histoire dans le même journal.','detail':'Le lecteur découvre alors la conclusion du récit dans une nouvelle publication.','preuve_courte':'Notice documentaire','url_source':'https://example.org'},'records':[{'id':'P1','url':'https://example.org','text':'notice'}],'archives':[{'id':'A1','url':'https://example.org/1','description':'journal','relevance':'journal','author':'a','licence':'CC0'},{'id':'A2','url':'https://example.org/2','description':'dessinateur','relevance':'dessinateur','author':'b','licence':'CC0'}]}
    def test_only_documented_words(self):
        row=self.row();s=source_script(row)
        self.assertEqual([b['text'] for b in s['beats']],[row['seed'][k] for k in ('hook','contexte','fait','detail')])
        self.assertTrue(all('P1' in b['evidence_ids'] for b in s['beats']))
    def test_general_director_has_distinct_operations(self):
        row=self.row();h=handoff(row)
        with tempfile.TemporaryDirectory() as td:
            v=plan(row,h,Path(td),{'A1':Image.new('RGB',(800,600)),'A2':Image.new('RGB',(600,800))})
            validate_plan(v,h,{})
            self.assertTrue({'compare','reveal'}<=set(x['mode'] for x in v['scenes']))
    def test_short_subject_not_padded(self):
        r=self.row();r['seed'].update(contexte='Un journal.',fait='Une histoire.',detail='Fin.')
        with self.assertRaises(ValueError):source_script(r)
    def test_category_not_replaced(self):
        r=self.row();self.assertEqual(choose([r],{'entries':[]},'heritage',[]),[])
