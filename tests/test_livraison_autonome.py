import datetime as dt
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from autonomie.epreuve_livraison import simulation, FileFictive, eprouver
from autonomie.livraison import contrat, digest, confirmer, rapprocher_intention, identite, CANAL
from protection_instagram import REFUS
from calendrier_editorial import parse_due


class Livraison(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.files=[]
        for i in range(8):
            f=self.root/f'{i}.png'
            f.write_bytes(bytes([i]))
            self.files.append(f)
        self.version=dict(module='ANECDOTE',date='2026-12-19',sujet='test',
                          pages=list(map(digest,self.files[:5])),legende='Un récit original')
        self.body=contrat(self.version)
        self.now=parse_due(self.body['dueAt'])-dt.timedelta(hours=3)
        self.quota=dict(quota_total=100,quota_usage=0,quota_duration=86400)

    def test_quatre_formats_sans_reseau(self):
        with patch('requests.sessions.Session.request',side_effect=AssertionError('Réseau interdit')):
            for kind,day,n in [('BD',18,8),('MANGA',15,8),('ACTUS',14,6),('ANECDOTE',19,5)]:
                with self.subTest(kind=kind):
                    v=dict(self.version,module=kind,date=f'2026-12-{day}',pages=list(map(digest,self.files[:n])))
                    result=simulation(v,self.files[:n])
                    self.assertEqual(result['programmation'],'FILE_CONFIRMEE')
                    self.assertEqual(result['retard'],'RETARD')
                    self.assertEqual(result['envoi'],'ENVOI_BUFFER_SEUL')
                    self.assertEqual(result['instagram'],'PUBLICATION_CONFIRMEE')
                    self.assertEqual(result['mutations_fictives'],1)

    def test_incidents_et_reprise_sans_deuxieme_creation(self):
        for incident,expected in [('spam','SPAM'),('restriction','RESTRICTION'),('media','MEDIA'),
                                  ('temporaire','TEMPORAIRE'),('coupure','CONNEXION'),
                                  ('ambigu','AMBIGU'),('heure','AMBIGU'),('permutation','AMBIGU')]:
            with self.subTest(incident=incident):
                outcome=simulation(self.version,self.files[:5],incident)
                self.assertEqual(outcome['programmation'],expected)
                self.assertEqual(outcome['mutations_fictives'],1)
                self.assertIn(outcome['reprise'],('RECONCILIATION_SEULE','SUSPENSION'))
                if incident=='coupure':self.assertEqual(outcome['rapprochement'],'FILE_CONFIRMEE')
                if incident=='permutation':self.assertEqual(outcome['rapprochement'],'DISCORDANCE')

    def test_suspension_globale_entre_deux_creneaux(self):
        q=FileFictive('spam')
        self.assertEqual(eprouver(self.version,self.files[:5],q,self.root,self.now,quota=self.quota),'SPAM')
        other=dict(self.version,date='2026-12-20')
        self.assertEqual(eprouver(other,self.files[:5],q,self.root,self.now,quota=self.quota),'SUSPENSION')
        self.assertEqual(q.appels,1)

    def test_absence_de_quota_file_incomplete_et_dates_interdites(self):
        q=FileFictive()
        self.assertEqual(eprouver(self.version,self.files[:5],q,self.root,self.now),'QUOTA_META_INCONNU')
        self.assertEqual(eprouver(self.version,self.files[:5],q,self.root,self.now,operations=None,quota=self.quota),'FILE_INCONNUE')
        with self.assertRaises(ValueError):eprouver(self.version,self.files[:5],q,self.root,self.now+dt.timedelta(days=1))
        with self.assertRaises(ValueError):contrat(dict(self.version,date='2026-12-14'))
        with self.assertRaises(ValueError):contrat(dict(self.version,sujet=REFUS))
        self.assertEqual(q.appels,0)
        self.assertEqual(simulation(self.version,self.files[:5],'pagination')['mutations_fictives'],0)

    def test_relecture_stricte(self):
        q=FileFictive()
        eprouver(self.version,self.files[:5],q,self.root,self.now,quota=self.quota)
        post=q.posts[0]
        record=dict(empreinte=identite(self.body),id=post['id'])
        def state(posts):return rapprocher_intention(self.body,record,posts,self.now)[0]
        self.assertEqual(state([post,post]),'AMBIGU')
        self.assertEqual(state([dict(post,text='autre texte')]),'DISCORDANCE')
        self.assertEqual(state([]),'ABSENT_DE_LA_FILE')
        self.assertEqual(state(None),'FILE_INCOMPLETE')
        later=self.now+dt.timedelta(days=1)
        self.assertEqual(confirmer(self.body,post['id'],[],later),'ECHEANCE_SANS_PREUVE')
        post.update(status='sent',externalId='x')
        self.assertEqual(confirmer(self.body,post['id'],[post],later,{'id':'y'}),'INVERIFIABLE')
        self.assertEqual(confirmer(self.body,post['id'],[post],later,{'id':'x','channelId':'autre'}),'DISCORDANCE')
        post.update(status='failed',errorMessage='Instagram flagged this post as potential spam')
        self.assertEqual(confirmer(self.body,post['id'],[post],later),'SPAM')

    def test_revision_meme_creneau_et_file_occupee(self):
        q=FileFictive()
        def send(v):
            return eprouver(v,self.files[:5],q,self.root,self.now,quota=self.quota)
        self.assertEqual(send(self.version),'FILE_CONFIRMEE')
        self.assertEqual(send(dict(self.version,legende='Autre')),'RECONCILIATION_SEULE')
        other=dict(self.version,date='2026-12-20')
        self.assertEqual(send(other),'DOUBLON_TEXTE')
        q.posts[0]['dueAt']=contrat(other)['dueAt']
        self.assertEqual(send(dict(other,legende='Autre')),'DOUBLON_CRENEAU')
        self.assertEqual(q.appels,1)

    def test_actualites_dernier_controle_du_lundi(self):
        from autonomie.validation import upcoming
        from autonomie.memoire import Memory
        now=dt.datetime.fromisoformat('2026-12-14T06:17:00+00:00')
        due=dt.datetime.fromisoformat('2026-12-14T17:00:00+00:00')
        m=Memory(self.root/'memoire.json',now=now)
        record=dict(etat='DOSSIER_VERIFIE',date=(now-dt.timedelta(days=1)).isoformat(),
                    module='ACTUS',details={'collecte':(now-dt.timedelta(days=1)).isoformat()})
        m.data['actions']['VALIDATION@2026-12-14']=record
        with patch('preparation_privee.active',return_value=True),patch('autonomie.controle.agenda',
                return_value=[('ACTUS',due,'A_PREPARER',{})]):
            self.assertEqual(len(list(upcoming(m))),1)
            record['details']['collecte']=now.isoformat()
            self.assertFalse(list(upcoming(m)))
