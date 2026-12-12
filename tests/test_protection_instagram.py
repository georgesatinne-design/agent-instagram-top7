from datetime import datetime,timedelta,timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
import requests
from PIL import Image
import protection_instagram as guard


class Protection(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'incidents.json'

    def test_spam_200_et_suspension_globale(self):
        response=Mock(status_code=200)
        response.json.return_value={'data':{'createPost':{'message':'Instagram flagged this post as potential spam. Please edit the content and try again.'}}}
        action=Mock(return_value=response)
        for key in ('A','A','B'):
            with self.assertRaises(RuntimeError):guard.surveiller(action,key,path=self.path)
        action.assert_called_once()
        self.assertEqual(guard.lire(self.path)[0]['cause'],'SPAM')
        self.assertEqual(guard.etat(self.path)['compte'],'INCONNU')
        self.assertNotIn('Instagram flagged',self.path.read_text())

    def test_restriction(self):
        error={'errors':[{'message':'Your Instagram account is temporarily restricted'}]}
        cause=guard.analyser_reponse(200,error)
        guard.consigner(cause,'test',path=self.path)
        self.assertEqual(guard.etat(self.path)['compte'],'RESTRICTION_SIGNALEE')
        self.assertFalse(guard.etat(self.path)['diffusion'])

    def test_erreurs_et_ambiguite(self):
        for code,data,cause in [(429,{},'QUOTA'),(503,{},'TEMPORAIRE'),(200,{},'AMBIGU'),
            (200,{'data':{'createPost':{'post':{'id':'x'}}}},'AMBIGU'),
            (400,{'errors':[{'message':'unsupported format'}]},'MEDIA'),(401,{},'AUTHENTIFICATION')]:
            self.assertEqual(guard.analyser_reponse(code,data),cause)
        action=Mock(side_effect=requests.ConnectionError('rupture'))
        with self.assertRaises(requests.ConnectionError):guard.surveiller(action,'slot',path=self.path)
        with self.assertRaises(RuntimeError):guard.surveiller(action,'slot',path=self.path)
        action.assert_called_once()

    def test_fenetre_glissante_et_rattrapage(self):
        now=datetime.now(timezone.utc)
        due=now+timedelta(hours=1)
        limits=dict(quota_total=100,quota_usage=2,quota_duration=86400)
        self.assertEqual(guard.controle_creneau(due,now,[],quota=limits),[])
        self.assertIn('LIMITE_BUFFER_24H',guard.controle_creneau(due,now,[due+timedelta(minutes=i) for i in range(1,51)],quota=limits))
        self.assertIn('DOUBLON_CRENEAU',guard.controle_creneau(due,now,[due],quota=limits))
        self.assertIn('RATTRAPAGE_INTERDIT',guard.controle_creneau(due,now,[],quota=limits,lot=2))
        self.assertIn('LIMITE_META',guard.controle_creneau(due,now,[],quota=dict(limits,quota_usage=100)))
        self.assertIn('QUOTA_META_INCONNU',guard.controle_creneau(due,now,[]))

    def test_doublons_et_transparence(self):
        path=self.path.with_suffix('.png')
        Image.new('RGB',(1080,1350)).save(path)
        caption='Un récit avec des preuves. @inconnu https://exemple.fr #A #B #C #D #E #F'
        old=guard.empreinte(caption,[path])
        r=guard.verifier(caption,[path],[old],kind='BD',location='Paris')
        for reason in ('LEGENDE_IDENTIQUE','DOUBLON_INTEGRAL','MENTION_OU_LIEN_A_VERIFIER',
                       'LIMITE_LEGENDE','HASHTAG_A_JUSTIFIER','TRANSPARENCE_A_VERIFIER','LOCALISATION_A_VERIFIER'):
            self.assertIn(reason,r['alertes'])
        path.write_bytes(b'corrompu')
        self.assertIn('MEDIA_ILLISIBLE',guard.verifier('Texte',[path],[],kind='BD')['alertes'])

    def test_dore_et_aucun_appel(self):
        from anecdotes_auto.run import get_registry,editorial_eligible
        from reseau_illyadera import graphql_request
        self.assertFalse(editorial_eligible({'id':guard.REFUS}))
        self.assertEqual(get_registry()[guard.DATE_REFUS]['etat'],'REFUS_SPAM')
        with patch('requests.sessions.Session.send') as send:
            for post in (requests.post, requests.Session().post):
                with self.assertRaises(requests.RequestException):
                    graphql_request(post,'https://api.buffer.com',query='mutation Fake { createPost }')
            send.assert_not_called()

    def test_refus_differe_et_journal_persistant(self):
        rows=[{'status':'failed','id':'simule','errorMessage':'potential spam'}]
        guard.rapprocher(rows,path=self.path)
        guard.rapprocher(rows,path=self.path)
        self.assertEqual(len(guard.lire(self.path)),1)
        self.assertFalse(guard.lire(self.path)[0]['renvoi'])
        self.assertNotIn('simule',self.path.read_text())
        self.path.write_text('{')
        self.assertIn('JOURNAL_INVALIDE',guard.etat(self.path)['motifs'])

    def test_transport_simule_sans_repetition(self):
        from reseau_illyadera import graphql_request
        response=Mock(status_code=503)
        response.json.return_value={}
        post=Mock(return_value=response)
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                graphql_request(post,'url',query='mutation Fake { createPost }',
                                json={'variables':{'input':{'text':'test'}}},journal_incidents=self.path)
        self.assertEqual(post.call_count,1)
        self.assertEqual(guard.lire(self.path)[0]['cause'],'TEMPORAIRE')

    def test_import_persistant_sans_message(self):
        rows=[dict(status='failed',id='identifiant',errorMessage='potential spam')]
        for _ in range(2):guard.rapprocher(rows,path=self.path)
        self.assertEqual(len(guard.lire(self.path)),1)
        self.assertNotIn('identifiant',self.path.read_text())
        self.assertEqual(guard.analyser_reponse(200,{'errors':['potential spam']}),'SPAM')
        self.assertEqual(guard.classer('429'),'QUOTA')
        self.assertEqual(guard.classer(403,'Account may be restricted'),'AMBIGU')

    def test_periodes(self):
        from autonomie.validation import qualifier_periode
        for kind,label,rolling,expected in [
                ('BD','DU 28/12 AU 03/01/2027',False,'CONFORME'),
                ('MANGA','DU 21/12 AU 27/12/2026',False,'DECALAGE'),
                ('COMICS_HEBDO','COMICS_HEBDO_2026_W53',False,'CONFORME'),
                ('COMICS_MENSUEL','COMICS_MENSUEL_2026_12',False,'CONFORME'),
                ('COMICS_HEBDO','COMICS_HEBDO_2026_W53',True,'GLISSANTE')]:
            result=dict(module=kind,periode=label,glissant=rolling)
            qualifier_periode(result,datetime(2027,1,7).date())
            self.assertEqual(result['controle_periode'],expected)

    def test_rangs_et_hashtags(self):
        caption='\n'.join(f'#{i} Titre {i}' for i in range(1,8))+'\n#BD #9eArt'
        def reasons(text):
            return guard.verifier(text,[],[],kind='BD')['alertes']
        self.assertNotIn('LIMITE_LEGENDE',reasons(caption))
        self.assertNotIn('HASHTAG_A_JUSTIFIER',reasons(caption))
        self.assertIn('LIMITE_LEGENDE',reasons(caption+' #a #b #c #d'))

    def test_releve_apres_cloture_et_conservation(self):
        from autonomie.validation import upcoming,cycle
        from autonomie.memoire import Memory
        now=datetime(2026,12,14,9,tzinfo=timezone.utc)
        due=now+timedelta(days=1)
        m=Memory(self.path,now=now)
        key='VALIDATION@2026-12-15'
        details=dict(periode_a_confirmer=True,periode_attendue=['2026-12-07','2026-12-13'])
        m.data['actions'][key]=dict(etat='REVUE_REQUISE',module='MANGA',details=details,
                                    date=(now-timedelta(days=2)).isoformat())
        with patch('autonomie.controle.agenda',return_value=[('MANGA',due,'A_PREPARER',{})]), \
             patch('preparation_privee.active',return_value=True),patch('autonomie.validation.ROOT',self.path.parent), \
             patch('autonomie.controle.coordonner'),patch('autonomie.validation.produce',side_effect=ValueError('indisponible')):
            m.now=now-timedelta(days=1)
            self.assertFalse(list(upcoming(m)))
            m.now=now
            self.assertEqual(len(list(upcoming(m))),1)
            cycle(m)
            self.assertEqual(m.data['actions'][key]['details'],details)
            self.assertIn('derniere_verification',m.data['actions'][key])
            self.assertFalse(list(upcoming(m)))
