import unittest
from anecdotes_auto.decouverte import documentary_link, saved_leads
from anecdotes_auto.preuves_persistantes import load_pending
from test_decouverte_structuree import fact_from_row, row, HTML, NOW


class Collecte(unittest.TestCase):
    def test_notices(self):
        base='https://www.bnf.fr/'
        self.assertEqual(documentary_link(base,'/notice?utm_source=x&id=A%2FB&lang=fr#titre'),
                         base+'notice?id=A%2FB&lang=fr')
        for href in ['https://[',None,{},'#x','https://user@www.bnf.fr/test']:
            self.assertFalse(documentary_link(base,href))
        self.assertEqual(saved_leads({'pistes':[{}, {'url':base,'priorite':[]}]}),
                         [{'url':base,'priorite':0}])

    def test_preuve_incomplete(self):
        f=fact_from_row(row(),HTML,NOW)
        del f['empreinte_page_sha256']
        self.assertFalse(load_pending({f['id']:[f]},NOW))

    def test_resultat_prix_documente(self):
        from actus_9e_art.collecte import article
        import datetime as dt
        html="""<main><h1>La revue Exemple, Prix des Illustrateurs de la revue BD</h1>
        <div class="post_commentbox"><span>11 décembre 2026</span></div>
        <div class="single_page_content"><p>Exemple vient de recevoir le prix des Illustrateurs 2026 de la meilleure revue ou site sur la BD.</p></div></main>"""
        url='https://www.actuabd.com/Exemple'
        item=article(html,url)
        self.assertEqual(item['date'],'2026-12-11')
        self.assertIn('prix des Illustrateurs 2026',item['title'])
        self.assertIsNone(article(html,url,dt.date(2026,12,10)))
        self.assertIsNone(article(html.replace('Exemple vient','Autre vient'),url))

    def test_resume_tronque(self):
        from actus_9e_art.editorial import rewrite_brief
        self.assertIsNone(rewrite_brief('Exposition à Paris',
            "La ville de Paris annonce une exposition sur les auteurs de la série (…).",[]))
