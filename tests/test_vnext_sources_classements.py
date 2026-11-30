import unittest
from unittest.mock import Mock
from audit_sources_classements import audit,probe,SOURCES

class SourcesClassementsTests(unittest.TestCase):
    def getter(self,url,**kwargs):
        return Mock(url=url,status_code=200,text='<title>Palmarès</title><p>Meilleures ventes des 30 derniers jours</p>',content=b'html')
    def test_families_and_no_publication(self):
        report=audit(getter=self.getter)
        self.assertEqual(len(report['sources']),len(SOURCES))
        self.assertEqual(report['familles_avec_signal_visible'],['BDFUGUE','EDISTAT','FNAC','NIQ'])
        self.assertFalse(report['publication_autorisee'])
        self.assertTrue(all(not r['autorise_publication'] for r in report['sources']))
    def test_redirect_and_block(self):
        self.assertEqual(probe('fnac_comics',getter=lambda *a,**k:self.getter('https://example.com'))['etat'],'REDIRECTION_NON_AUTORISEE')
        r=self.getter(SOURCES['fnac_comics'][0]);r.text='<title>Access denied</title>'
        self.assertEqual(probe('fnac_comics',getter=lambda *a,**k:r)['etat'],'ACCES_NON_CONFIRME')
    def test_annual_never_weekly(self):
        self.assertEqual(probe('comicsblog',getter=self.getter)['periode'],'ANNUEL_2025_PARTIEL')
        self.assertEqual(probe('fnac_comics',getter=self.getter)['periode'],'PERIODE_A_VERIFIER')
