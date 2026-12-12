import unittest
from pathlib import Path


class WorkflowSafetyTests(unittest.TestCase):
    def test_actus_migration_requires_success(self):
        source = (Path(__file__).resolve().parents[1] /
                  '.github/workflows/actus_9e_art.yml').read_text(encoding='utf8')
        for name in ('Mettre à jour toutes les anecdotes déjà programmées',
                     'Confirmer chaque nouvelle version des anecdotes dans Buffer'):
            with self.subTest(step=name):
                self.assertIn('name: ' + name + '\n        if: success()', source)
        self.assertIn('name: Enregistrer les reçus\n        if: always()', source)
