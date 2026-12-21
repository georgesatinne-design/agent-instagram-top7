import datetime as dt
import unittest
from unittest.mock import patch

from manga_sources_hebdo import parse_top200, EvidenceError, parse_bede_current, classify_item
from test_manga_sources_hebdo import article
from reseau_illyadera import budget_buffer
from protection_instagram import controle_creneau, etat, lire, prevol, REFUS
from actus_9e_art.collecte import article as actualite


class Mission44(unittest.TestCase):
    def test_premiere_fiche_absente(self):
        html=article(size=199)
        dates=['2026-12-07','2026-12-13']
        rows=[dict(position=i,rang_general_livres=i,ean=b['ean'],titre=b['titre_article'],
                   editeur='',segment='') for i,b in enumerate(parse_top200(article())[:199],2)]
        rows.insert(0,dict(position=1,rang_general_livres=1,ean='9782843033681',
                           titre="L'avenir en commun",editeur='',segment=''))
        with self.assertRaises(EvidenceError):parse_top200(html)
        with patch('sources.edistat.palmares',return_value=(dates,rows)):
            books=parse_top200(html,edistat=b'original',periode=dates)
            self.assertEqual((books[0]['ean'],books[-1]['rang_general']),('9782843033681',200))
            with self.assertRaises(EvidenceError):parse_top200(html,edistat=b'original',periode=[])
            rows[1],rows[2]=rows[2],rows[1]
            with self.assertRaises(EvidenceError):parse_top200(html,edistat=b'original',periode=dates)

    def test_bede_isbn(self):
        html="""Palmarès du 18/12/2026
        <article itemtype="https://schema.org/Book"><div>#3
        <img alt="One Piece - Tome 114" src="https://cdn.bede.fr/media/manga/70055.jpg"></div>
        <div itemprop="name">One Piece - Tome 114</div>
        <meta itemprop="isbn" content="9782344071137"></article>"""
        rows=parse_bede_current(html)['lignes']
        item=dict(ean='9782344071137',titre_article="L'incident de God Valley")
        self.assertEqual(classify_item(item,{},rows)[1],'One Piece - Tome 114')
        self.assertFalse(classify_item(dict(item,ean='9782344071120'),{},rows)[0])

    def test_actu_resultat(self):
        url='https://www.actuabd.com/+Betty-empoche-le-prix-Clouzot-2027+'
        raw="""<div><h1>Betty empoche le prix Clouzot 2027</h1>
        <span data-print="date">14 décembre 2026</span></div>
        <article><p>Deux mois à peine après sa sortie, l’adaptation en bande dessinée de Betty récolte le prix Clouzot 2027.</p></article>"""
        self.assertEqual(actualite(raw,url)['date'],'2026-12-14')
        self.assertIsNone(actualite(raw,url,dt.date(2026,12,16)))

    def test_reservation_limites_et_401(self):
        now=1800000000
        reserve=budget_buffer({},now,'1-1','1')
        with self.assertRaises(ValueError):budget_buffer(reserve,now,'2-1','1')
        blocked=budget_buffer(reserve,now,'1-1','1',bilan=(1,401,0))
        with self.assertRaises(ValueError):budget_buffer(blocked,now,'2-1','1')
        next_run=budget_buffer(blocked,now,'2-1','2')
        limited=budget_buffer(next_run,now,'2-1','2',bilan=(2,429,now+300))
        with self.assertRaises(ValueError):budget_buffer(limited,now,'3-1','2')
        self.assertEqual(len(budget_buffer(limited,now+301,'3-1','2')['appels']),19)
        for calls in ([now]*5,[now-86401]*585):
            with self.assertRaises(ValueError):budget_buffer(dict(appels=calls),now,'1-1','1')
        self.assertEqual(len(budget_buffer(dict(appels=[now-30*86400]*600),now,'1-1','1')['appels']),16)

    def test_file_story_et_refus_permanent(self):
        now=dt.datetime.now(dt.timezone.utc)
        due=now+dt.timedelta(days=1)
        slots=[due+dt.timedelta(hours=i) for i in range(1,11)]
        quota=dict(quota_total=100,quota_usage=2,quota_duration=86400)
        self.assertIn('PLACE_STORY_RESERVEE',controle_creneau(due,now,slots[:9],quota=quota))
        self.assertEqual(controle_creneau(due,now,slots[:9],quota=quota,story=True),[])
        self.assertIn('FILE_PLEINE',controle_creneau(due,now,slots,quota=quota,story=True))
        check=dict(incident=lire()[0]['cle'],date=now.isoformat(),proprietaire=True,
                   statut_instagram_sans_restriction=True,notification_verifiee=True,
                   canal_connecte=True,droits_confirmes=True,cle_verifiee=True)
        self.assertFalse(etat(verification=check,now=now)['suspension_locale'])
        self.assertTrue(etat(verification=check,now=due)['suspension_locale'])
        self.assertIn('REFUS_SPAM_DEFINITIF',prevol(dict(dueAt=due.isoformat(),fact_id=REFUS),
                      analyse=dict(diffusion=True),file=[],quota=quota,verification=check,now=now))

    def test_reprise_bornee_avant_echeance(self):
        from autonomie.validation import upcoming
        from autonomie.memoire import Memory
        now=dt.datetime(2026,12,21,6,tzinfo=dt.timezone.utc)
        memory=Memory(now=now)
        record=memory.data['actions']['VALIDATION@2026-12-22']=dict(module='MANGA',
            etat='ECHEC',tentatives=2,date=(now-dt.timedelta(days=1)).isoformat(),
            origine='manga_sources_hebdo.py:416')
        agenda=[('MANGA',now+dt.timedelta(days=1),'A_PREPARER',{})]
        with patch('autonomie.controle.agenda',return_value=agenda):
            self.assertEqual(len(list(upcoming(memory))),1)
            record['tentatives']=3
            self.assertFalse(list(upcoming(memory)))
