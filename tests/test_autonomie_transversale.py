import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock
import requests

from autonomie.memoire import Memory,provider_plan
from autonomie.pilote import execute,plan
from autonomie.recherche import explore
from autonomie.controle import agenda,check_sent
from calendrier_editorial import slot_on,utc
from sources.collecte import collect_bd,SourceError

NOW=dt.datetime(2026,12,12,8,tzinfo=dt.timezone.utc)
BD='https://www.bdzoom.com/123/zoom-sur-les-meilleures-ventes-de-bd-du-9-decembre-2026/'
URL='https://www.bnf.fr/fr/histoire-de-la-bande-dessinee'


class Autonomie(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.file=self.root/'memoire.json'
        self.mem=Memory(self.file,NOW)

    def test_expiration_et_provenance(self):
        for u in (URL,'https://evil.invalid/x','https://user@www.bnf.fr/x',URL+'?token=a'):
            self.mem.remember('DOCUMENTS',u,URL)
        self.mem.save()
        self.assertEqual(Memory(self.file,NOW).leads('DOCUMENTS'),[URL])
        self.assertEqual(Memory(self.file,NOW+dt.timedelta(days=5)).leads('DOCUMENTS'),[])
        self.assertEqual(Memory(self.file,NOW-dt.timedelta(days=1)).leads('DOCUMENTS'),[])

    def test_strategie_apres_echec(self):
        for _ in range(3):self.mem.observe('PHOTOS','https://commons.wikimedia.org/','-')
        self.mem.save()
        options=list(provider_plan(Memory(self.file,NOW),'original',['auteur'],['portrait']))
        self.assertEqual(options[-1][0],'commons')
        self.assertEqual(options[-1][2],'auteur portrait')
        self.assertEqual(options[0][2],'original')

    def test_recherche_rubrique_sans_debordement(self):
        start='https://www.bnf.fr/'
        calls=[]
        def fetch(u):
            calls.append(u)
            if u==start:
                return '<nav><a href="https://evil.invalid/archives/">Hors domaine</a><a href="/archives/">Archives</a></nav>'
            return '<main><a href="'+URL+'">Histoire de la bande dessinée</a></main>'
        with patch('autonomie.recherche.indexes',return_value=[start]):
            result=explore(self.mem,'DOCUMENTS',3,fetch)
        self.assertEqual(calls,[start,start+'archives/'])
        self.assertEqual(result['pistes'],1)
        self.assertEqual(self.mem.leads('DOCUMENTS'),[URL])

    def test_source_muette_et_quota(self):
        fetch=Mock(side_effect=requests.Timeout())
        result=explore(self.mem,'ACTUS',2,fetch)
        self.assertEqual(fetch.call_count,2)
        self.assertEqual(result['pistes'],0)

    def test_index_bd_indisponible_relire_article(self):
        self.mem.remember('BD',BD,BD,6)
        fetch=Mock(side_effect=[requests.Timeout(),'aucun classement'])
        with patch('autonomie.memoire.Memory',return_value=self.mem):
            with self.assertRaises((SourceError,ValueError)):collect_bd(fetcher=fetch)
        self.assertEqual(fetch.call_args.args[0],BD)

    def test_refus_non_contourne(self):
        self.mem.remember('BD',BD,BD)
        fetch=Mock(side_effect=requests.HTTPError(response=Mock(status_code=429)))
        with patch('autonomie.memoire.Memory',return_value=self.mem):
            with self.assertRaises(requests.HTTPError):collect_bd(fetcher=fetch)
        self.assertEqual(fetch.call_count,1)

    def test_interruption_et_reprise_bornee(self):
        tasks=[('BD',95,2),('BD',95,2),('MANGA',20,2)]
        with self.assertRaises(KeyboardInterrupt):
            execute(self.mem,tasks,Mock(side_effect=KeyboardInterrupt()))
        loaded=Memory(self.file,NOW)
        self.assertEqual(loaded.data['actions']['BD']['etat'],'EN_COURS')
        worker=Mock(return_value=('INSUFFISANT',{}))
        execute(loaded,tasks,worker)
        worker.assert_called_once_with('MANGA',2)
        loaded=Memory(self.file,NOW+dt.timedelta(hours=3))
        execute(loaded,tasks,worker,budget=1)
        worker.assert_called_with('BD',1)
        self.assertTrue(loaded.data['actions']['BD']['reprise'])

    def test_isoler_echec_et_faux_succes(self):
        jobs=[('BD',2,1),('MANGA',1,1)]
        rows=execute(self.mem,jobs,Mock(side_effect=[RuntimeError('secret'),('OK',{})]))
        self.assertEqual([x['etat'] for x in rows.values()],['ECHEC','ECHEC'])
        self.assertNotIn('secret',self.file.read_text())

    def test_echeance_manquee_stock_vide(self):
        goals,tasks=plan(self.root,NOW,dict(prets=0,faits=0,autonomes=0))
        self.assertEqual(goals['BD@2026-12-11'],'ECHEANCE_SANS_RECU')
        self.assertEqual(tasks[0][0],'PHOTOS')
        self.assertIn('COMICS_MENSUEL',[t[0] for t in tasks])
        self.assertNotIn('BD',[t[0] for t in tasks])
        self.assertFalse(any('send' in t[0].lower() for t in tasks))

    def test_recu_ne_prouve_pas_diffusion(self):
        day=NOW.date()-dt.timedelta(days=1)
        path=self.root/'buffer_receipts';path.mkdir()
        r=dict(statut='POST_PROGRAMME',id_buffer='abc',date_programmee_utc=utc(slot_on(day)),edition='BD_2026-12-06')
        (path/'bd.json').write_text(json.dumps(r))
        key='BD@'+day.isoformat()
        self.assertEqual(check_sent(self.root,[],NOW)[key],'ABSENT')
        p=dict(id='abc',metadata={'type':'post'},text='publication',dueAt=r['date_programmee_utc'])
        with patch('autonomie.controle.category',return_value='BD'):
            self.assertEqual(check_sent(self.root,[p],NOW)[key],'ENVOI_BUFFER_CONFIRME')
            self.assertEqual(check_sent(self.root,[p,p],NOW)[key],'AMBIGU')
            self.assertEqual(check_sent(self.root,[dict(p,status='scheduled')],NOW)[key],'DISCORDANCE')

    def test_memoire_corrompue(self):
        for value in ('[','[]','{"sources":{"x":1},"liens":{"x":false}}'):
            self.file.write_text(value)
            self.assertEqual(Memory(self.file,NOW).leads('BD'),[])

    def test_journal_recharge_apres_plusieurs_taches(self):
        jobs=[('BD',5,1),('MANGA',4,1),('PHOTOS',3,1)]
        with patch('autonomie.pilote.bounded',side_effect=[
                ('PISTES',{'pistes':3}),requests.Timeout(),('INSUFFISANT',{})]):
            execute(self.mem,jobs,Mock())
        restarted=Memory(self.file,NOW)
        self.assertEqual({k:v['etat'] for k,v in restarted.data['actions'].items()},
                         {'BD':'PISTES','MANGA':'ECHEC','PHOTOS':'INSUFFISANT'})
        worker=Mock()
        execute(restarted,jobs,worker)
        worker.assert_not_called()

    def test_depassement_de_temps_et_priorite_suivante(self):
        from autonomie.pilote import TaskTimeout
        worker=Mock(side_effect=[TaskTimeout(),('PISTES',{'pistes':1})])
        execute(self.mem,[('DOCUMENTS',30,1),('ACTUS',10,1)],worker)
        results=Memory(self.file,NOW).data['actions']
        self.assertEqual(results['DOCUMENTS']['cause'],'TaskTimeout')
        self.assertEqual(results['ACTUS']['etat'],'PISTES')

    def test_veille_partagee_perimee_ou_non_autorisee(self):
        from autonomie.pilote import watch_leads
        u='https://www.actuabd.com/Actualite-verte'
        watch={'date':NOW.date().isoformat(),'sources':[{
            'etat':'OBSERVE','url':'https://www.actuabd.com/','liens':[u,URL]}]}
        self.assertEqual(watch_leads(self.mem,{'veille':watch}),1)
        self.assertEqual(self.mem.leads('ACTUS'),[u])
        watch['date']='2026-01-01'
        self.assertEqual(watch_leads(self.mem,{'veille':watch}),0)
