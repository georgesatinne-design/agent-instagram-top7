import datetime as dt
import unittest
from test_decouverte_structuree import row,HTML,NOW
from anecdotes_auto.decouverte_structuree import fact_from_row
from anecdotes_auto.preuves_persistantes import remember,load_pending,corroborate
class PersistentProofTests(unittest.TestCase):
    def test_cross_day_and_copy_rejected(self):
        a=fact_from_row(row(),HTML,NOW)
        r=row();r['ref']['value']='https://www.bnf.fr/exemple'
        b=fact_from_row(r,HTML,NOW+dt.timedelta(days=1))
        pending={};remember(pending,a)
        pending=load_pending(pending,NOW+dt.timedelta(days=1))
        remember(pending,b)
        self.assertIsNone(corroborate(pending[a['id']],NOW+dt.timedelta(days=1)))
        b=fact_from_row(r,HTML.replace('<main>','<main><h1>Archive</h1>'),NOW+dt.timedelta(days=1))
        remember(pending,b)
        self.assertIsNotNone(corroborate(pending[a['id']],NOW+dt.timedelta(days=1)))
        self.assertEqual(load_pending(pending,NOW+dt.timedelta(days=40)),{})

    def test_index_recoupe_par_lecture_directe(self):
        from anecdotes_auto.decouverte_directe import recheck_indexed
        a=fact_from_row(row(),HTML,NOW)
        pending={a['id']:[a]}
        url='https://www.bnf.fr/exemple'
        other=HTML.replace('Auteur Exemple a créé Héros Exemple','Héros Exemple a été créé par Auteur Exemple')
        def check(html,source=url):
            return list(recheck_indexed(pending,html,source,NOW))
        self.assertFalse(check(HTML))
        self.assertFalse(check(other,'https://www.citebd.org/autre'))
        self.assertFalse(check(other.replace('Auteur Exemple','Auteur Inconnu')))
        self.assertFalse(check(other.replace('tire son nom','ne tire pas son nom')))
        self.assertEqual(check(other)[0]['controle_editorial'],'DEUX_SOURCES_INDEPENDANTES')
