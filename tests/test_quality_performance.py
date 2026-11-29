import datetime as dt
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from media_integrite import verify_pages,local_file,verify_png
from manga_score_publication import evaluer
from comics_score_periodique import calculer
from test_manga_publication_70 import jeu
from test_comics_periodiques import context
from visual_top7 import base_image,font

class QualityPerformanceTests(unittest.TestCase):
    def test_manga_friday_saturday_end_to_end_score(self):
        data,proof,covers=jeu()
        proof['date_palmares_bede']='21/11/2026'
        self.assertTrue(evaluer(data,proof,covers)['autorise_publication'])
        proof['date_palmares_bede']='22/11/2026'
        self.assertFalse(evaluer(data,proof,covers)['autorise_publication'])
    def test_manga_swapped_covers(self):
        data,proof,covers=jeu()
        covers[0]['rang'],covers[1]['rang']=covers[1]['rang'],covers[0]['rang']
        self.assertFalse(evaluer(data,proof,covers)['autorise_publication'])
    def test_comics_inconsistent_proof_or_duplicate_rank(self):
        data=context()
        covers=[{'rang':i,'ok':True} for i in range(1,6)]
        today=dt.date(2026,11,17)
        self.assertTrue(calculer(data,{'mode_interne':data['mode_interne']},covers,today=today)['autorise_publication'])
        self.assertFalse(calculer(data,{'mode_interne':'BDFUGUE_30J'},covers,today=today)['autorise_publication'])
        covers[-1]['rang']=1
        self.assertFalse(calculer(data,{'mode_interne':data['mode_interne']},covers,today=today)['autorise_publication'])
    def test_png_truncated_duplicate_and_path_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            p=root/'01.png'
            Image.new('RGB',(1080,1350),'red').save(p)
            self.assertEqual(verify_pages(root,['01.png'],count=1),[p])
            with self.assertRaises(ValueError):verify_pages(root,['01.png','01.png'],count=2)
            with self.assertRaises(ValueError):local_file(root,'../01.png')
            p.write_bytes(p.read_bytes()[:100])
            with self.assertRaises(ValueError):verify_png(root,'01.png')
    def test_background_cache_copy_and_invalidation(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'base.png'
            Image.new('RGB',(200,250),'red').save(p)
            first=base_image(p);first.putpixel((0,0),(0,0,0))
            self.assertEqual(base_image(p).getpixel((0,0)),(255,0,0))
            Image.new('RGB',(201,250),'blue').save(p)
            self.assertEqual(base_image(p).getpixel((0,0)),(0,0,255))
        self.assertIs(font(30),font(30))
