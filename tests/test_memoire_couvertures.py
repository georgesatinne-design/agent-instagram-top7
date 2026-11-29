import json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from PIL import Image
from memoire_couvertures import restore,remember,archive_candidate
from manga_pipeline_auto import verifier_couvertures
from sources.couvertures import cover_path
BOOK={'rang':1,'ean':'9782749958200','titre':'Instinct - Tome 3'}
URL='https://cdn.bede.fr/box/208x285/media/manga/70995.jpg?v2-1793892500'
class MemoryCoverTests(unittest.TestCase):
    def test_archive_recovers_then_no_network(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);archive=root/'archive';archive.mkdir()
            (archive/'references_historiques.json').write_text(json.dumps({BOOK['ean']:{**BOOK,'url':URL,'reference':BOOK['titre']}}))
            def download(book,selected,folder):
                if not selected:return False,'absent'
                self.assertEqual(selected[1]['url'],URL)
                Image.new('RGB',(208,285),'red').save(cover_path(folder,book['titre']))
                return True,URL
            a=verifier_couvertures({'titres':[BOOK]},root/'first',downloader=download,archive=archive)
            self.assertTrue(a[0]['ok'])
            network=Mock(side_effect=AssertionError('Aucun réseau nécessaire'))
            b=verifier_couvertures({'titres':[BOOK]},root/'second',downloader=network,archive=archive)
            self.assertTrue(b[0]['ok'])
            network.assert_not_called()
            self.assertEqual(b[0]['origine'],'Mémoire ISBN vérifiée')
    def test_corrupt_or_wrong_edition_refused(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=root/'source.png';Image.new('RGB',(208,285),'red').save(p)
            self.assertTrue(remember(BOOK,root,p,{'url':URL}))
            self.assertFalse(restore({**BOOK,'ean':'9791032723531'},root,root/'out.png'))
            (root/'images'/(BOOK['ean']+'.png')).write_bytes(b'bad')
            self.assertFalse(restore(BOOK,root,root/'out.png'))
