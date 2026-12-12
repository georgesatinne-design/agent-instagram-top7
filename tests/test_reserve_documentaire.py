import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from anecdotes_auto import archives_institutionnelles as archives
from anecdotes_auto.photos_reelles import PhotosIndisponibles


class ArchiveTests(unittest.TestCase):
    def test_planches_epinglees(self):
        rows=list(archives.sources('little-nemo-reves-journal',None))
        self.assertEqual(len(set(row[1] for row in rows)),5)
        with tempfile.TemporaryDirectory() as td, patch.object(archives,'request',return_value=b'wrong content'):
            with self.assertRaisesRegex(PhotosIndisponibles,'Numérisation'):
                archives.file_for(None,*rows[0],Path(td))
            self.assertFalse(list(Path(td).iterdir()))

    def test_distance_perceptuelle(self):
        fact={'id':'little-nemo-reves-journal','hook':'test'}
        # 127 et 128 sont voisins numériques, mais huit bits les distinguent.
        with tempfile.TemporaryDirectory() as td, patch.object(archives,'file_for',return_value=('photo',{})), \
                patch.object(archives,'_phash',side_effect=[127,128,65535]):
            files,proofs=archives.resolve(fact,cache=td)
            self.assertEqual(len(files),3)
            self.assertEqual([x['page'] for x in proofs],[1,3,4])
