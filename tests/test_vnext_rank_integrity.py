import datetime as dt
import unittest
from surveillance_bd import identifier_edition
from manga_score_publication import evaluer
from test_manga_publication_70 import jeu
from test_surveillance_bd_v17 import TestSurveillanceBd

class RankIntegrityTests(unittest.TestCase):
    def test_duplicate_bd_titles(self):
        data=TestSurveillanceBd.ranking()
        data['titres'][0]['titre']='Étoile du Nord'
        data['titres'][1]['titre']='  etoile  DU nord '
        with self.assertRaisesRegex(ValueError,'dupliqués'):
            identifier_edition(data,now=dt.datetime(2026,11,22,tzinfo=dt.timezone.utc))

    def test_omitted_manga_blocks_publication(self):
        data,proof,covers=jeu()
        proof['audit_genre']['details'][0]['statut']='MANGA'
        self.assertFalse(evaluer(data,proof,covers)['autorise_publication'])

    def test_double_counted_isbn_blocks_publication(self):
        data,proof,covers=jeu()
        proof['audit_genre']['details'][0]['ean']=data['titres'][0]['ean']
        self.assertFalse(evaluer(data,proof,covers)['autorise_publication'])

    def test_existing_reconstruction_policy_preserved(self):
        data,proof,covers=jeu()
        self.assertTrue(evaluer(data,proof,covers)['autorise_publication'])
