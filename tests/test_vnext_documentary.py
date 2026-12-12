import unittest
from anecdotes_auto.decouverte import documentary_url, editorial_links

class DocumentaryFilterTests(unittest.TestCase):
    def test_commercial_paths(self):
        for url in (
            'https://www.dupuis.com/actualites/FR/gagnants-du-concours-kid-paddle/6028',
            'https://www.dupuis.com/seriebd/les-secrets-des-soeurs-gremillet/33457',
            'https://www.dupuis.com/les-secrets-des-soeurs-gremillet/bd/example/143558',
            'https://example.com/histoire',
        ):
            with self.subTest(url=url):
                self.assertFalse(documentary_url(url))
        self.assertTrue(documentary_url('https://www.bnf.fr/fr/pour-une-histoire-de-la-bande-dessinee'))
        self.assertTrue(documentary_url('https://www.institut-goscinny.org/bibliographie/asterix-dans-pilote/'))

    def test_filter_applied_to_links(self):
        html = '<a href="/actualites/FR/concours-histoire/123">Histoire de la bande dessinée</a>'
        self.assertEqual(editorial_links(html, 'https://www.dupuis.com/'), [])

class DirectLanguageTests(unittest.TestCase):
    def test_explicit_french_name_origin(self):
        import datetime as dt
        from anecdotes_auto.decouverte_directe import extract
        html="<main><p>Le personnage de bande dessinée Héros Exemple a été nommé d'après Modèle Exemple.</p><p>Héros Exemple a été créé par Auteur Exemple.</p><p>Héros Exemple est apparu pour la première fois en 1950.</p></main>"
        facts=extract(html,'https://www.bnf.fr/fr/test',dt.datetime(2026,11,30,tzinfo=dt.timezone.utc))
        self.assertEqual(len(facts),1)
        self.assertEqual(facts[0]['preuve_structuree']['premiere_annee'],1950)
        self.assertEqual(facts[0]['controle_editorial'],'DIRECT_CANDIDAT')

    def test_adaptation_requires_explicit_relation(self):
        import datetime as dt
        from anecdotes_auto.decouverte_directe import extract
        now=dt.datetime(2026,11,30,tzinfo=dt.timezone.utc)
        html="<main><p>The comic book Example Story was adapted from Original Novel.</p><p>Example Story was written by Example Author.</p><p>Example Story was first published in 1950.</p></main>"
        url='https://www.loc.gov/test'
        self.assertEqual(len(extract(html,url,now)),1)
        self.assertEqual(extract(html.replace('was adapted from','was based on'),url,now),[])
        self.assertEqual(extract(html.replace('was adapted from','was not adapted from'),url,now),[])

class PrioriteDocumentaire(unittest.TestCase):
    def test_tri_identique_apres_reprise_et_navigation_ecartee(self):
        from anecdotes_auto.decouverte import saved_leads
        html="""<a href="/archives">BnF Archives et manuscrits</a>
        <a href="/histoire">Aller au contenu principal</a>
        <a href="/dossier">La première apparition du personnage</a>
        <a href="/archives-institutionnelles">Les archives institutionnelles de la BnF</a>"""
        leads=editorial_links(html,'https://www.bnf.fr/')
        self.assertEqual(len(leads),2)
        self.assertEqual(leads[0]['url'],'https://www.bnf.fr/dossier')
        self.assertEqual(saved_leads({'pistes':leads}),leads)
        self.assertTrue(all(x['statut']=='A_VERIFIER' for x in leads))

    def test_sans_candidat_ciblage_sans_promotion(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from autonomie.memoire import Memory
        from autonomie.recherche import seek_relations
        with tempfile.TemporaryDirectory() as tmp:
            m=Memory(Path(tmp)/'memoire.json')
            url='https://www.bnf.fr/fr/personnage'
            def search(query):
                self.assertIn('site:www.bnf.fr',query)
                return [(url,'Le personnage tire son nom de son auteur'),
                        ('https://www.citebd.org/autre','Première apparition du personnage'),
                        ('https://www.bnf.fr/fr/galerie','Aller au contenu principal')]
            with patch('autonomie.recherche.indexes',return_value=['https://www.bnf.fr/']):
                self.assertEqual(seek_relations(m,search),1)
            m.save()
            self.assertEqual(Memory(m.path).ranked_leads('DOCUMENTS'),{url:9})
