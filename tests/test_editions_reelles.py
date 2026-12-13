"""Concordances relevées sur les pages des éditeurs et des palmarès.

ILLYADERA_ARCHIVES_EDITIONS désigne l'extraction privée qualification/editions-2026-12-13.
Aucun téléchargement, aucune donnée de démonstration.
"""
import datetime as dt
import os
from pathlib import Path
import unittest
from qualification_editions import read, original, digest, verifier_manga
from actus_9e_art.collecte import article,select
from actus_9e_art.recoupement import recouper
from sources.collecte import parse_bdzoom
from sources.couvertures import cover_path

ARCHIVE=os.getenv('ILLYADERA_ARCHIVES_EDITIONS')


@unittest.skipUnless(ARCHIVE,'Archives privées requises pour le contrôle des éditions réelles')
class EditionsReelles(unittest.TestCase):
    def setUp(self):
        self.root=Path(ARCHIVE)

    def test_tableaux_bdzoom(self):
        for day,leaders in {
            '2026-11-15':['Lucky Luke','Gaston','Blake','Les Vieux','Mortelle','Ariol','Hugo'],
            '2026-11-22':['Lucky Luke','Gaston','Les Vieux','Blake','Le Grimoire','Mortelle','L’Insensé'],
            '2026-11-29':['Lucky Luke','Gaston','Les Vieux','Blake','Mortelle','Elles','Le Grimoire']
        }.items():
            folder=self.root/'BD'/day
            target=read(folder/'source.json')
            html=original(self.root,target['url_source']).decode()
            actual=parse_bdzoom(html,target['url_source'])
            self.assertEqual(actual['fin_ventes'],day)
            self.assertEqual(actual['titres'][:7],target['titres'])
            for i,word in enumerate(leaders):
                self.assertTrue(actual['titres'][i]['titre'].startswith(word),day+' '+word)

    def test_tous_les_predecesseurs_et_les_isbn(self):
        series={'2026-11-15':[3,8,34,38,54,55,62],
                '2026-11-22':[3,8,14,20,29,36,53],
                '2026-11-29':[3,16,22,53,76,78,124],
                '2026-12-06':[4,5,22,23,44,49,57]}
        for day,ranks in series.items():
            folder=self.root/'MANGA'/day
            row=read(folder/'source.json')
            proof=read(folder/'preuves.json')
            self.assertEqual([x['rang_general_livres'] for x in row['titres']],ranks)
            html=original(self.root,row['url_source']).decode()
            verifier_manga(html,row,proof)
            proof['audit_genre']['details'].pop()
            with self.assertRaises(ValueError):verifier_manga(html,row,proof)

    def test_selection_effective_et_dates(self):
        candidates=[]
        for url in read(self.root/'articles.json'):
            raw=original(self.root,url).decode()
            x=article(raw,url)
            if not x:continue
            refs=recouper(x,raw,lambda u:original(self.root,u))
            if refs:x['documents_concordants']=refs
            candidates.append(x)
        for folder in sorted((self.root/'ACTUS').glob('2026-*')):
            monday=dt.date.fromisoformat(folder.name)
            source=read(folder/'carrousel/edition.json')
            eligible=[x for x in candidates if 1<=(monday-dt.date.fromisoformat(x['date'])).days<=7]
            result=select(eligible,monday,version=3)
            self.assertEqual(result,source['sujets'])
            self.assertEqual(len({x['url'] for x in result}),5)
            self.assertEqual([x['url'] for x in result],[x['article'] for x in source['images']])
            self.assertTrue(all(x['redaction']['evidence'] for x in result))

    def test_octets_des_images_et_carrousels(self):
        counts=[0,0,0]
        for file in self.root.glob('*/*/carrousel/edition.json'):
            row=read(file)
            images=file.parent.parent/'images'
            counts[0]+=1
            if 'titres' in row:
                hashes=[digest(cover_path(images,x['titre'])) for x in row['titres']]
                self.assertEqual(hashes,row['images'])
            else:
                hashes=[x['sha256'] for x in row['images']]
                for h in hashes:self.assertEqual(digest(images/(h+'.jpg')),h)
            self.assertEqual(len(hashes),len(set(hashes)))
            counts[1]+=len(hashes)
            for name,h in row['pages'].items():
                self.assertEqual(digest(file.parent/name),h)
                counts[2]+=1
        self.assertEqual(counts,[10,64,74])
