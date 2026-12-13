"""Contrôles du moteur courant. Les documents réels restent dans l’atelier privé."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from actus_9e_art.collecte import article,select
from actus_9e_art.editorial import editorial_score
from calendrier_editorial import PeriodeIndisponible
from manga_qualite import verifier_rangs,EvidenceError
from qualification_editions import read,verifier_manga
from sources.collecte import bd_disponible,SourceError


class Priorite(unittest.TestCase):
    def test_prix_attribue_et_non_prix_de_vente(self):
        def points(title):return editorial_score(dict(title=title))[0]
        self.assertGreater(points('Bananas vient de recevoir le prix Papiers Nickelés 2026.'),
                           points('Le manga Captive Hero est annoncé en France par Vega'))
        self.assertEqual(points('Le prix de vente reste stable'),0)


@unittest.skipUnless(os.getenv('ILLYADERA_COLLECTES_13'),'Branche privée qualification/collectes-13-decembre requise')
class Collectes(unittest.TestCase):
    def setUp(self):
        self.root=Path(os.environ['ILLYADERA_COLLECTES_13'])

    def test_hiver_sans_faux_classement(self):
        def panne(url):raise SourceError('indisponible')
        day=dt.date(2027,1,16)
        data=bd_disponible(day,self.root/'BD',fetcher=panne)
        self.assertTrue(data['archive_datee'])
        self.assertEqual((data['debut_ventes'],data['fin_ventes']),('2026-11-23','2026-11-29'))
        self.assertEqual([x['rang'] for x in data['titres'][:7]],list(range(1,8)))
        with tempfile.TemporaryDirectory() as tmp:
            import shutil
            copy=Path(tmp)/'BD'
            shutil.copytree(self.root/'BD',copy)
            next(copy.glob('*/*/page.bin')).write_bytes(b'')
            with self.assertRaises(PeriodeIndisponible):bd_disponible(day,copy,fetcher=panne)

    def test_top_200_et_preuve_editeur(self):
        folder=self.root/'MANGA'
        row=read(folder/'classement_manga.json')
        proof=read(folder/'preuves_manga.json')
        verifier_manga(read(folder/'collecte.json')['html_actualitte'],row,proof)
        verifier_rangs(row,proof)
        self.assertEqual([x['rang_general_livres'] for x in row['titres']],[4,5,22,23,44,49,57])
        self.assertEqual(proof['confirmations_editeur'][0]['statut'],'MANGA')
        self.assertEqual(len(list((folder/'carrousel').glob('0*.png'))),8)
        proof['audit_genre']['details'].pop()
        with self.assertRaises(EvidenceError):verifier_rangs(row,proof)

    def test_preparation_dimanche(self):
        folder=self.root/'ACTUS'
        plan=read(folder/'plan.json')
        rows=select(read(folder/'candidats.json'),dt.date(2026,12,14))
        self.assertEqual(rows,plan['sujets'])
        self.assertTrue(any('Papiers Nickelés' in x['title'] for x in rows))
        self.assertEqual(len(plan['names']),6)
        for name in plan['names']:self.assertTrue((folder/'carrousel'/name).is_file())
        for row,image in zip(rows,plan['preuves_images'],strict=True):
            self.assertEqual(image['article'],row['url'])
            sha=image.get('original_sha256') or image['sha256']
            self.assertEqual(hashlib.sha256((folder/(sha+'.bin')).read_bytes()).hexdigest(),sha)
            name=hashlib.sha256(row['url'].encode()).hexdigest()+'.html'
            source=article((folder/'pages'/name).read_text(),row['url'])
            for k in ('date','title','body'):self.assertEqual(row[k],source[k])
