import json
import tempfile
import unittest
from pathlib import Path
from tops_run_summary import summarize


class TopSummaryTests(unittest.TestCase):
    def test_outcomes(self):
        for action, ready, receipts, expected in [
            ('EDITION_DEJA_PROGRAMMEE', False, 0, 'DEJA_PROGRAMMEE_SELON_ETAT'),
            ('EDITION_DEPASSEE', False, 0, 'EDITION_DEPASSEE'),
            ('EDITION_RESERVEE', False, 0, 'ATTENTE_RECONCILIATION'),
            ('SOURCE_INDISPONIBLE', False, 0, 'NON_ENVOYE'),
            ('CARROUSEL_PRET', True, 0, 'PRET_SANS_CONFIRMATION'),
            ('CARROUSEL_PRET', True, 1, 'RECU_CONFIRME'),
            ('CARROUSEL_PRET', True, 2, 'RECUS_AMBIGUS'),
        ]:
            with self.subTest(action=action, receipts=receipts), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                folder = root / 'edition'
                folder.mkdir()
                (folder / 'ETAT.json').write_text(json.dumps({
                    'edition': 'edition', 'action': action, 'pret_buffer': ready
                }), encoding='utf8')
                for n in range(receipts):
                    p = folder / str(n)
                    p.mkdir()
                    (p / 'RECU_BUFFER.json').write_text(json.dumps({
                        'edition': 'edition', 'statut': 'POST_PROGRAMME', 'id_buffer': str(n)
                    }), encoding='utf8')
                self.assertEqual(summarize(root)[0]['etat'], expected)

    def test_empty_and_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(summarize(root)[0]['etat'], 'AUCUN_RAPPORT_DE_COLLECTE')
            folder = root / 'edition'
            folder.mkdir()
            (folder / 'ETAT.json').write_text('[]', encoding='utf8')
            self.assertEqual(summarize(root)[0]['etat'], 'RAPPORT_ILLISIBLE')
