import datetime as dt
import unittest
from unittest.mock import patch
from actus_9e_art.collecte import collect
from actus_9e_art.illustrations import queries
class ActusRecoveryTests(unittest.TestCase):
    def test_seed_failure_continues_to_live_sources(self):
        day=dt.date(2026,11,30)
        with patch('actus_9e_art.collecte.fetch',return_value=''),patch('actus_9e_art.collecte.links',return_value=[]),patch('actus_9e_art.collecte.rss',return_value=[]) as rss:
            with self.assertRaises(RuntimeError):collect(day,eligible=lambda x:False)
            self.assertGreater(rss.call_count,0)
    def test_context_subject_query(self):
        item={'title':'Un prix pour un roman graphique','body':'La biologiste Simona Kossak est au centre du récit.'}
        self.assertIn('Simona Kossak',queries(item))

    def test_breves_limitees_au_site_et_au_bon_index(self):
        from actus_9e_art.collecte import links
        base='https://www.actuabd.com/spip.php?page=listebreves'
        html='<a href="+Prix+">Le prix de bande dessinée annonce ses finalistes</a>'
        html+=html.replace('+Prix+','https://exemple.invalid/+Prix+')
        self.assertEqual(links(html,base),['https://www.actuabd.com/+Prix+'])
        self.assertEqual(links(html,'https://www.actuabd.com/'),[])

    def test_reprise_bornee_apres_changement_index(self):
        from autonomie.memoire import Memory
        from autonomie.validation import upcoming
        import tempfile
        from pathlib import Path
        now=dt.datetime(2026,12,13,9,tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as td:
            m=Memory(Path(td)/'test.json',now=now)
            row=dict(etat='ECHEC',module='ACTUS',cause='RuntimeError',origine='collecte.py:231',tentatives=2,date=(now-dt.timedelta(hours=7)).isoformat())
            m.data['actions']['VALIDATION@2026-12-14']=row
            with patch('autonomie.controle.agenda',return_value=[('ACTUS',now+dt.timedelta(days=1),'A_PREPARER',{})]):
                self.assertEqual(len(list(upcoming(m))),1)
                row['index_complementaires']=True
                self.assertFalse(list(upcoming(m)))
