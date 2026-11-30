import unittest
from unittest.mock import Mock
from illyadera_covers import publisher_candidates,PUBLISHER_PAGES
from comics_sources_periodiques import article_urls
from anecdotes_auto.decouverte_structuree import explicit_relation
from anecdotes_auto.catalogue import independent_proofs

class SourceReliabilityTests(unittest.TestCase):
    def test_publisher_exact_ean_and_volume(self):
        ean='9791032723531';url=PUBLISHER_PAGES[ean]
        book={'ean':ean,'titre':"Les Carnets de l'Apothicaire Tome 17"}
        html=f'<main><h1>Les Carnets de l\'Apothicaire T17</h1><p>{ean}</p></main><script type="application/ld+json">{{"isbn":"{ean}","image":"https://ki-oon.com/cover.jpg"}}</script>'
        response=Mock(url=url,content=html.encode())
        self.assertEqual(len(list(publisher_candidates(book,Mock(return_value=response)))),1)
        response.content=html.replace('T17','T16').encode()
        self.assertEqual(list(publisher_candidates(book,Mock(return_value=response))),[])
    def test_comics_variant_name(self):
        url='https://mdcu.fr/news/42518-meilleures-ventes-comics-bd-fugue-semaine-47'
        self.assertEqual(article_urls(f'<a href="{url}">Meilleures ventes comics BD Fugue semaine 47</a>'),[url])
    def test_uncertainty_creator_and_adaptation(self):
        html='<main><p>Héros Exemple tire son nom de Personne Exemple.</p><p>Auteur Exemple a créé Héros Exemple, selon une rumeur.</p></main>'
        self.assertIsNone(explicit_relation(html,'Héros Exemple','Personne Exemple','Auteur Exemple','P138'))
        html='<main><p>Héros Exemple est inspiré de Personne Exemple.</p><p>Auteur Exemple a créé Héros Exemple.</p></main>'
        self.assertIsNone(explicit_relation(html,'Héros Exemple','Personne Exemple','Auteur Exemple','P144'))
    def test_independent_hosts(self):
        p={'url':'https://www.citebd.org/test','page_sha256':'a'*64,'assertions_sha256':'b'*64}
        fact={'url_source':p['url'],'preuves_independantes':[p,dict(p,url='https://www.citebd.org/autre')]}
        self.assertFalse(independent_proofs(fact))
        fact['preuves_independantes'][1]['url']='https://www.bnf.fr/test'
        self.assertFalse(independent_proofs(fact))  # même page, autre domaine
        fact['preuves_independantes'][1]['page_sha256']='c'*64
        self.assertTrue(independent_proofs(fact))
        fact['url_source']='https://www.bnf.fr/test'
        fact['preuves_independantes'][0]['url']='https://gallica.bnf.fr/test'
        self.assertFalse(independent_proofs(fact))
