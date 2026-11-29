import unittest
import datetime as dt
import tempfile,json
from pathlib import Path
from anecdotes_auto.visuels import caption
from anecdotes_auto.storytelling import sentence_case
from anecdotes_auto.qualite_editoriale import score
from suivi_diffusion import audit_sent_tops
class NarrativeDiagnosticsTests(unittest.TestCase):
    def test_caption_contains_full_narrative(self):
        fact={'id':'test-narration','hook':'Pourquoi Astérix ?','fait':'Un fait vérifié.','contexte':'Le contexte explique le fait.','detail':'Une précision supplémentaire.','theme':'HISTOIRE'}
        text=caption(fact)
        self.assertIn('Pourquoi Astérix ?',text)
        for key in ('fait','contexte','detail'):self.assertIn(fact[key],text)
        self.assertEqual(sentence_case('un manga de Tezuka'),'Un manga de Tezuka')
    def test_score_prefers_progression(self):
        fact={'id':'test-narration','hook':'Pourquoi ce personnage ?','fait':'Le personnage est né en 1938.','contexte':'Le personnage est né en 1938.','detail':'Le personnage est né en 1938.','theme':'HISTOIRE'}
        better={**fact,'contexte':'Le journal paraît à Charleroi.','detail':'Le dessinateur travaille alors sur une nouvelle aventure.'}
        self.assertGreater(score(better),score(fact))
    def test_diffusion_diagnostics(self):
        now=dt.datetime(2026,11,29,tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'manga_buffer_receipts'/'MANGA_2026-11-15.json';p.parent.mkdir()
            due='2026-11-24T17:00:00Z'
            p.write_text(json.dumps({'edition':p.stem,'statut':'POST_PROGRAMME','id_buffer':'x','date_programmee_utc':due}))
            result=audit_sent_tops(td,[{'id':'x','text':'TOP 7 MANGA','dueAt':'2026-11-24T17:01:00Z'}],now)
            self.assertEqual(result['ecarts'][0]['edition'],p.stem)
            self.assertIn('date',result['ecarts'][0]['motifs'])
