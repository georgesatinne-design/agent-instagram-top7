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
        self.assertFalse(any(k.endswith('@2026-12-13') for k in goals))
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
            self.assertEqual(check_sent(self.root,[p,dict(p,id='autre')],NOW)[key],'AMBIGU')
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

    def test_reel_interrompu_lecture_seule(self):
        import hashlib
        import reels_illyadera as reel
        day=dt.date(2026,12,16)
        due=utc(slot_on(day))
        text='📚 ANECDOTE DU 9e ART — Exemple'
        record=dict(etat='PROGRAMME',revision='rev',fact_id='fait-test',id_buffer='id',
                    due_at=due,texte_public=text)
        filename='public_media/reels_illyadera/2026-12-16/ver/reel.mp4'
        video=self.root/filename
        video.parent.mkdir(parents=True)
        video.write_bytes(b'empreinte-test')
        url='https://raw.githubusercontent.com/a/b/main/'+filename
        intent=dict(etat='EN_COURS',id_buffer='id',text=text,record_revision='rev',fact_id='fait-test',
                    due=due,url=url,file=filename,sources_avant=[],sha256=hashlib.sha256(video.read_bytes()).hexdigest())
        post=dict(id='id',metadata={'type':'reel'},dueAt=due,status='scheduled',text=text,channelId='c')
        client=Mock(channel_id='c')
        client.list_scheduled.return_value=[post]
        node=dict(post,assets=[dict(source=url,mimeType='video/mp4')])
        client.call.return_value={'posts':{'pageInfo':{'hasNextPage':False},'edges':[{'node':node}]}}
        state=self.root/'reels_state'
        receipt=state/(day.isoformat()+'.json')
        plan=self.root/'plan.json'
        with patch.multiple(reel,ROOT=self.root,STATE=state,REG=self.root/'reg.json',PLAN=plan),patch.object(reel,'checkpoint'):
            reel.write(reel.REG,{day.isoformat():record})
            reel.write(receipt,intent)
            reel.prepare('a/b',client,NOW)
            self.assertEqual(reel.read(receipt)['etat'],'PROGRAMME')
            self.assertTrue(reel.read(plan)['skip'])
            reel.write(receipt,intent)
            node['assets'][0]['source']='https://example.org/different.mp4'
            with self.assertRaises(RuntimeError):reel.prepare('a/b',client,NOW)
            self.assertEqual(reel.read(receipt)['etat'],'EN_COURS')
        self.assertEqual(client.call.call_count,2)
        for call in client.call.call_args_list:
            self.assertTrue(call.args[0].startswith('query '))

    def test_visuel_ancien_ne_valide_pas_retouche(self):
        from autonomie.reprise import verify_assets
        post=dict(id='abc',channelId='c',text='Identique',dueAt=NOW.isoformat(),
                  status='scheduled',metadata={'type':'story'})
        client=Mock(channel_id='c')
        old=dict(post,assets=[dict(source='https://example.org/1',mimeType='image/png')])
        client.call.return_value={'posts':{'pageInfo':{'hasNextPage':False},'edges':[{'node':old}]}}
        with self.assertRaises(RuntimeError):verify_assets(client,post,['https://example.org/2'],'story')
        self.assertTrue(verify_assets(client,post,['https://example.org/1'],'story'))
        client.call.return_value['posts']['pageInfo']['hasNextPage']=True
        with self.assertRaises(RuntimeError):verify_assets(client,post,['https://example.org/1'],'story')

    def test_piste_par_nom_autre_institution(self):
        from anecdotes_auto.decouverte_directe import extract
        from autonomie.recherche import seek_confirmation
        page="""<main><p>The comic character Hero Example was named after Model Example.</p>
        <p>Hero Example, created by Writer Example, first appeared in 1938.</p></main>"""
        f=extract(page,URL,NOW)[0]
        other='https://www.citebd.org/hero-example'
        search=Mock(return_value=[(URL,'Hero Example'),(other,'Hero Example'),
            ('https://example.com/hero','Hero Example'),('https://www.citebd.org/autre','Autre')])
        self.assertEqual(seek_confirmation(self.mem,{f['id']:[f]},search),1)
        self.assertEqual(self.mem.leads('DOCUMENTS'),[other])
        search.assert_called_once()
        contradictory=page.replace('</main>','<p>Hero Example first appeared in 1940.</p></main>')
        self.assertEqual(extract(contradictory,URL,NOW),[])

    def test_pas_de_confusion_releve_et_mois(self):
        from autonomie.pilote import perform
        result={'statut':'RELEVE_LU','fenetre':'30_JOURS_GLISSANTS','periode_calendaire_confirmee':False}
        with patch('autonomie.pilote.explore',return_value={'pistes':0}),patch('autonomie.recherche.fallback_comics',return_value=result):
            status,details=perform(self.mem,'COMICS_HEBDO',4)
        self.assertEqual(status,'RELEVE_GLISSANT')
        self.assertFalse(details['secours']['periode_calendaire_confirmee'])

    def test_declencheurs_et_dependance_mercredi(self):
        from autonomie.dependances import inspect,reel_needed
        from pilotage_illyadera import EXPECTED
        workflow=inspect(Path(__file__).resolve().parents[1])
        self.assertTrue(all(workflow[k]['declenchement']=='PLANIFIE' for k in EXPECTED))
        self.assertEqual(inspect(self.root)['stories_illyadera.yml']['declenchement'],'DECLENCHEUR_MANQUANT')
        path=self.root/'anecdotes_state'/'programmes.json'
        path.parent.mkdir()
        with self.assertRaises(ValueError):reel_needed(self.root,NOW)
        path.write_text('{"2026-12-16":{"etat":"EN_ATTENTE"}}')
        self.assertFalse(reel_needed(self.root,NOW))
        path.write_text('{"2026-12-16":{"etat":"PROGRAMME"}}')
        self.assertTrue(reel_needed(self.root,NOW))

    def test_apprentissage_et_cadence(self):
        from autonomie.pilote import plan
        inventory=dict(prets=12,faits=40,autonomes=35)
        _,baseline=plan(self.root,NOW,inventory)
        strategy=self.root/'marketing_state'/'strategie.json'
        strategy.parent.mkdir()
        strategy.write_text(json.dumps({'controle_missions':{'MANGA@2026-12-08':'DISCORDANCE',
                            'MANGA@2026-12-01':'ABSENT','ACTUS@2025-01-01':'ABSENT'}}))
        goals,adjusted=plan(self.root,NOW,inventory)
        self.assertIn('suivi_MANGA',goals)
        self.assertNotIn('suivi_ACTUS',goals)
        prior={k:p for k,p,n in baseline}
        current={k:p for k,p,n in adjusted}
        self.assertEqual(current['MANGA']-prior['MANGA'],4)
        self.assertNotIn('PHOTOS',current)
        self.assertNotIn('DOCUMENTS',current)

    def test_semaine_complete_et_degradation_sans_republication(self):
        from calendrier_editorial import PARIS,reserved_kind
        from collections import Counter
        ranks={
            'BD':('buffer_receipts','BD_2026-12-06','TOP 7 BD'),
            'MANGA':('manga_buffer_receipts','MANGA_2026-12-06','TOP 7 MANGA'),
            'COMICS_HEBDO':('comics_buffer_receipts','COMICS_HEBDO_2026_W49','TOP 5 COMICS'),
            }
        def save(folder,name,value):
            d=self.root/folder
            d.mkdir(exist_ok=True)
            (d/(name+'.json')).write_text(json.dumps(value))
        posts=[];book={};goals=[]
        for i in range(7):
            day=dt.date(2026,12,7)+dt.timedelta(days=i)
            kind=reserved_kind(day) or 'ANECDOTE'
            due=utc(slot_on(day));date=day.isoformat()
            g,_=plan(self.root,dt.datetime.combine(day,dt.time(6),PARIS),
                     dict(prets=0,faits=0,autonomes=0))
            if i==6:
                self.assertEqual(kind,'REPOS')
                self.assertFalse(any(key.endswith('@'+date) for key in g))
                from calendrier_editorial import validate_slot
                with self.assertRaises(ValueError):validate_slot('ANECDOTE',due,check_margin=False)
                continue
            self.assertEqual(g[kind+'@'+date],'A_PREPARER')
            pid='p'+str(i)
            base=dict(id_buffer=pid,etat='PROGRAMME',date=date,due=due)
            media='post'
            if kind in ranks:
                folder,edition,text=ranks[kind]
                save(folder,edition,dict(statut='POST_PROGRAMME',id_buffer=pid,
                                         edition=edition,date_programmee_utc=due))
            elif kind=='ANECDOTE':
                text='📚 ANECDOTE DU 9e ART — test'
                book[date]=dict(base,due_at=due,texte_public=text)
                save('anecdotes_state','programmes',book)
                if day.weekday()==2:
                    media='reel'
                    save('reels_state',date,dict(base,text=text))
                    goals.append('REEL@'+date)
            else:
                text='📰 LES 5 ACTUS DU 9e ART'
                save('actus_state',date,dict(base,text=text))
            goals.append(kind+'@'+date)
            posts.append(dict(id=pid,text=text,dueAt=due,metadata=dict(type=media),status='sent'))
            sid='s'+str(i)
            due=utc(dt.datetime.combine(day,dt.time(20),PARIS))
            save('stories_state',date,dict(date=date,due=due,id_buffer=sid,id_post_principal=pid,
                                           etat='PROGRAMME',text='Story'))
            posts.append(dict(id=sid,text='Story',dueAt=due,metadata=dict(type='story'),status='sent'))
            goals.append('STORY@'+date)
        now=dt.datetime(2026,12,14,6,tzinfo=PARIS)
        for rows,expected in [(posts,13),(posts[:-1],12),(posts+[posts[1]],12),([],0)]:
            with patch('requests.sessions.Session.request',side_effect=AssertionError('Réseau interdit')):
                report=check_sent(self.root,rows,now)
            counted=Counter(report[k] for k in goals)
            self.assertEqual(counted['ENVOI_BUFFER_CONFIRME'],expected)

    def test_metriques_sans_echantillon(self):
        strategy=self.root/'marketing_state'/'strategie.json'
        strategy.parent.mkdir()
        for n in (0,-1,None,True,4):
            strategy.write_text(json.dumps({'status':'MESURES_DISPONIBLES','date':NOW.date().isoformat(),
                                            'formats':{'BD':{'echantillon':n}}}))
            _,tasks=plan(self.root,NOW,None)
            self.assertEqual('MARKETING' in {x[0] for x in tasks},n!=4)
