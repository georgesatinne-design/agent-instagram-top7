import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image

from autonomie.medias_buffer import fichier, reception, rapprocher, lecture_meta, suivi
from autonomie.livraison import digest, identite
from autonomie.epreuve_livraison import native
from calendrier_editorial import semaine_close, PeriodeIndisponible


class LivraisonPrivee(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime(2026,12,14,6,17,tzinfo=dt.timezone.utc)
        self.due=self.now.isoformat()
        self.body=dict(channelId='canal',dueAt=self.due,text='Un récit',assets=[
            dict(image=dict(id=i)) for i in ('a','b')])
        self.post=dict(id='test',channelId='canal',status='sent',dueAt=self.due,
            sentAt=self.due,metadata=dict(type='post'),text='Un récit',
            externalLink='https://www.instagram.com/p/Test/',
            assets=[dict(id=i,mimeType='image/png',status='ready') for i in ('a','b')])
        self.result=dict(pageInfo=dict(hasNextPage=False),edges=[dict(node=self.post)])
        self.media=dict(id='12',caption='Un récit',media_type='CAROUSEL_ALBUM',timestamp=self.due,
            permalink=self.post['externalLink'],children=dict(data=[
                dict(id=i,media_type='IMAGE') for i in ('1','2')]))

    def check(self,lectures=(),code=200):
        pages=[(suivi('org','canal',self.due),code,dict(data=dict(posts=self.result)))]
        return rapprocher(self.body,dict(empreinte=identite(self.body)),'org',pages,self.now,'42',lectures)

    @patch('requests.sessions.Session.send',side_effect=AssertionError('Réseau interdit'))
    def test_octets(self,send):
        with tempfile.TemporaryDirectory() as td:
            paths=[Path(td)/f'{i}.png' for i in range(5)]
            for i,path in enumerate(paths):Image.new('RGB',(1080,1350),(i,0,0)).save(path)
            version=dict(date='2026-12-19',module='ANECDOTE',legende='Test',pages=list(map(digest,paths)))
            self.assertEqual(native(version,paths)['instagram'],'PUBLICATION_CONFIRMEE')
            request=fichier(paths[0],digest(paths[0]),'org')
            self.assertNotIn('Authorization',request.headers)
            self.assertNotIn(td,str(request.headers))
            with self.assertRaises(ValueError):fichier(paths[1],digest(paths[0]),'org')
            with self.assertRaisesRegex(ValueError,'MEDIA_NON_PRET'):reception(201,{'status':'pending'},request)
            send.assert_not_called()

    def test_relecture(self):
        self.assertEqual(self.check(),'ENVOI_BUFFER_SEUL')
        self.assertEqual(self.check(code=429),'QUOTA')
        self.result['pageInfo']=dict(hasNextPage=True,endCursor='suite')
        self.assertEqual(self.check(),'FILE_INCOMPLETE')
        self.result['pageInfo']=dict(hasNextPage=False)
        self.post['assets'].reverse()
        self.assertEqual(self.check(),'DISCORDANCE')
        self.post.update(status='error',error=dict(message='Instagram flagged this post as potential spam.'))
        self.assertEqual(self.check(),'SPAM')
        self.result['edges']*=2
        self.assertEqual(self.check(),'AMBIGU')

    def test_meta(self):
        page=dict(data=[self.media])
        self.assertEqual(self.check([(lecture_meta('43'),page)]),'LECTURE_META_INVERIFIABLE')
        pages=[(lecture_meta('42'),dict(data=[],paging=dict(next='ignore',cursors=dict(after='abc')))),
               (lecture_meta('42','abc'),page)]
        self.assertEqual(self.check(pages),'PUBLICATION_CONFIRMEE')
        self.media['caption']='autre'
        self.assertEqual(self.check(pages),'DISCORDANCE')
        self.media['permalink']='https://example.org/p/Test/'
        self.assertEqual(self.check(pages),'MEDIA_NON_OBSERVE')

    def test_releve_bd(self):
        from sources.collecte import collect_bd
        week=semaine_close(dt.date(2026,12,18))
        self.assertEqual(week,['2026-12-07','2026-12-13'])
        def article(html,url):
            return dict(debut_ventes=week[0],fin_ventes=week[1] if url=='bon' else '2026-12-06')
        with patch('sources.collecte.bdzoom_urls',return_value=['ancien','bon']),patch('sources.collecte.parse_bdzoom',article):
            self.assertEqual(collect_bd(fetcher=str,periode_attendue=week)['fin_ventes'],week[1])
            with self.assertRaises(PeriodeIndisponible):collect_bd(fetcher=str,periode_attendue=['x','y'])

    @patch('autonomie.validation.prive.active',return_value=True)
    def test_lundi(self,private):
        from autonomie.validation import upcoming
        from autonomie.memoire import Memory
        with tempfile.TemporaryDirectory() as td:
            m=Memory(Path(td)/'etat.json',now=self.now)
            d=self.now.replace(hour=17)
            row=dict(etat='DOSSIER_VERIFIE',date=self.due,details={})
            m.data['actions']['VALIDATION@2026-12-14']=row
            with patch('autonomie.controle.agenda',return_value=[('ACTUS',d,'A_PREPARER',{})]):
                self.assertEqual(len(list(upcoming(m))),1)
                row['details']['collecte']=self.due
                self.assertFalse(list(upcoming(m)))

    def test_recu_sans_repetition(self):
        from autonomie.medias_buffer import accuser
        spam=accuser(self.body,200,dict(errors=[dict(message='potential spam')]))
        self.assertEqual(rapprocher(self.body,spam,'org',[],self.now,'42'),'SPAM')
        self.assertFalse(spam['renvoi'])
        self.assertEqual(accuser(self.body,None,None,erreur=TimeoutError())['etat'],'CONNEXION')
        self.assertEqual(accuser(self.body,200,dict(data={}))['etat'],'AMBIGU')

    def test_collection_et_rayon_concordants(self):
        from manga_rayons import rubrique
        html="""<table><tr><th>EAN13</th><td>9782344074398</td></tr>
        <tr><th>Éditeur</th><td>Glénat</td></tr><tr><th>Collection</th><td>Tchô !</td></tr></table>
        <ul class="breadcrumb"><li>Accueil</li><li>Livres</li><li>BD</li><li>BD jeunesse</li><li>Titre</li></ul>"""
        def classify(raw):return rubrique(raw,'9782344074398','https://www.librairiedialogues.fr/livre/test')
        self.assertEqual(classify(html)['statut'],'NON_MANGA')
        self.assertIsNone(classify(html.replace('Tchô !','Autre')))
        self.assertIsNone(classify(html.replace('9782344074398','9782344058817')))
        self.assertIsNone(classify(html+html.replace('>BD<','>Mangas<')))
