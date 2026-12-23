import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
import preparation_privee as prive
from autonomie.memoire import Memory
from autonomie import validation as v
from anecdotes_auto import index_cible as index
from anecdotes_auto.decouverte import html_get
from anecdotes_auto.decouverte_directe import run
from anecdotes_auto.catalogue import write
from calendrier_editorial import slot_on

NOW=dt.datetime(2027,3,15,4,17,tzinfo=dt.timezone.utc)

class PipelineDirect(unittest.TestCase):
    def test_index_pistes_seulement(self):
        rows=[{'itemLabel':{'value':'Œuvre Exemple'},'targetLabel':{'value':'Roman Exemple'}}]
        with tempfile.TemporaryDirectory() as work:
            root=Path(work);state=root/'anecdotes_state';state.mkdir()
            memory=Memory(state/'autonomie.json',NOW)
            extractor=Mock(return_value={'pages':0,'nouveaux':0})
            queries=[]
            def search(query):
                queries.append(query)
                return [('https://www.bnf.fr/exemple','Exemple'),('https://untrusted.invalid/test','Exemple')]
            with patch.object(index,'lire_index',return_value=rows) as api:
                report=index.renouveler(memory,session=Mock(),search=search,state=state,root=root,extractor=extractor)
            api.assert_called_once()
            self.assertEqual(len(queries),2)
            self.assertTrue(all('site:' in q and '"Œuvre Exemple"' in q for q in queries))
            self.assertEqual(extractor.call_args.kwargs['targeted'],['https://www.bnf.fr/exemple'])
            self.assertEqual(extractor.call_args.kwargs['limit'],5)
            self.assertEqual(report['nouveaux_faits'],0)
            self.assertFalse((state/'decouvertes.json').exists())
            self.assertTrue((state/'index_cible.json').is_file())

    def test_recherche_sans_archivage_des_rejets(self):
        response=Mock(status_code=200,headers={'Content-Type':'text/html'},content=b'<p>Portail</p>',text='<p>Portail</p>')
        response.url='https://www.bnf.fr/exemple'
        session=Mock()
        session.get.return_value=response
        with patch.object(prive,'conserver') as archive:
            self.assertEqual(html_get(response.url,session,archive=False),'<p>Portail</p>')
            archive.assert_not_called()
            html_get(response.url,session)
            archive.assert_called_once()

    def test_prospection_ciblee_ne_relit_pas_le_coffre(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work);state=root/'anecdotes_state';state.mkdir()
            urls=['https://www.bnf.fr/exemple']
            with patch.object(prive,'_active',True),patch('anecdotes_auto.parcours.archives',side_effect=AssertionError('Archives')),                 patch('anecdotes_auto.renvois.explorer',side_effect=AssertionError('Annuaire')),                 patch.object(prive,'conserver') as archive:
                result=run(session=Mock(),now=NOW,state=state,root=root,limit=1,targeted=urls,fetch_html=lambda *args:'<p>Portail sans fait.</p>')
            self.assertEqual(result['pages'],1)
            self.assertEqual(result['nouveaux'],0)
            archive.assert_not_called()

    def test_scene_partielle_reprise_sans_recherche(self):
        from anecdotes_auto import recherche_images as photos
        from anecdotes_auto.photos_reelles import PhotosIndisponibles
        from PIL import Image
        import hashlib
        fact={'id':'fiction-scene','fait':'Fait','contexte':'Contexte','hook':'Accroche'}
        scenes=[(1,'COUVERTURE','sujet 1',('sujet 1',),('comic',)),(3,'CONTEXTE','sujet 3',('sujet 3',),('comic',)),(4,'DETAIL','sujet 4',('sujet 4',),('comic',))]
        with tempfile.TemporaryDirectory() as work:
            cache=Path(work)
            memory=Memory(cache/'memoire.json',NOW)
            calls=[]
            def results(provider,query,session,cache):
                calls.append(query)
                page=int(query[-1])
                return [{'title':query,'provider':'commons','meta_text':query+' comic','page':page}] if page==1 or len(calls)>3 else []
            def file(candidate,session,cache):
                page=candidate['page'];path=cache/(str(page)+'.jpg')
                Image.new('RGB',(400,400),(page*30,0,0)).save(path)
                meta=dict(licence='CC0 1.0',url_commons='https://commons.wikimedia.org/wiki/File:'+str(page),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
                write(path.with_suffix('.json'),meta)
                return path,meta
            def route(memory,query,must,secondary):
                return [('commons','https://commons.wikimedia.org/',query)]
            with patch.object(prive,'_active',True),patch.dict(photos.SCENES,{fact['id']:scenes}),patch.object(photos,'_cached_search',side_effect=results),patch.object(photos,'_file_from_candidate',side_effect=file),patch('autonomie.memoire.provider_plan',side_effect=route),patch.object(photos,'_phash',side_effect=lambda p:{'1':0,'3':65535,'4':4294901760}[p.stem]),patch('illyadera_image_search.anecdote_web_candidates',return_value=[]):
                with self.assertRaises(PhotosIndisponibles):photos.discover(fact,cache=cache,session=Mock(),memory=memory,budget=3)
                # Retour après interruption : on reprend les recherches sans
                # recommencer la couverture déjà contrôlée.
                calls.clear()
                def second(provider,query,session,cache):
                    calls.append(query);return [{'title':query,'provider':'commons','meta_text':query+' comic','page':int(query[-1])}]
                with patch.object(photos,'_cached_search',side_effect=second):
                    files,proofs=photos.discover(fact,cache=cache,session=Mock(),memory=memory,budget=3)
                self.assertEqual(calls,['sujet 3','sujet 4'])
                self.assertEqual([p['page'] for p in proofs],[1,3,4])

    def test_actu_poursuit_vers_image_avec_droits(self):
        from actus_9e_art import illustrations as images
        item={'url':'https://www.actuabd.com/test','title':'Héros Exemple','source':'Test'}
        unknown={'image_url':'https://www.actuabd.com/non.jpg','licence':prive.INCONNU}
        good={'image_url':'https://www.actuabd.com/oui.jpg','licence':'CC0 1.0',
              'licence_url':'https://creativecommons.org/publicdomain/zero/1.0/','credit':'Photographe'}
        with tempfile.TemporaryDirectory() as work,patch.object(prive,'_active',True),patch.object(images,'verified_archive',return_value=None),patch.object(images,'fetch',return_value='<p>Page</p>'),patch.object(images,'discover',return_value=[]),patch.object(images,'source_candidates',return_value=[unknown,good]),patch.object(images,'official_candidates',return_value=[]):
            def download(session,record,path):
                record['sha256']='a'*64
            with patch.object(images,'download',side_effect=download) as fetch,patch('actus_9e_art.recherche_memoire.get',return_value=None),patch('actus_9e_art.recherche_memoire.put'):
                _,proof=images.resolve(item,Path(work),Mock(),set(),require_rights=True)
                self.assertEqual(proof['image_url'],good['image_url'])
                self.assertEqual(fetch.call_count,1)

    def test_reutilise_classement_precedent_local_et_uniquement_bon(self):
        from autonomie.concordance import precedent_prive
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            for kind,name in [('MANGA','classement_manga.json'),('COMICS_HEBDO','classement_comics.json')]:
                folder=root/'sorties'/kind/'dossier'
                folder.mkdir(parents=True)
                data={'debut_ventes':'2027-03-08','fin_ventes':'2027-03-14','titres':[]}
                write(folder.parent/name,data)
                report={'module':kind,'periode_source':['2027-03-08','2027-03-14'],'diffusion':False,
                        'concordance':1,'dossier':folder.relative_to(root).as_posix()}
                day='2027-03-16' if kind=='MANGA' else '2027-03-18'
                path=root/'sorties/validation'/day/'validation.json'
                write(path,report)
                with patch.object(prive,'_active',True),patch('autonomie.concordance.verifier') as verify:
                    self.assertEqual(precedent_prive(root,kind,'2027-03-15'),data)
                    verify.assert_called_once()
                    self.assertIsNone(precedent_prive(root,kind,'2027-03-22'))
                    write(path,dict(report,periode_a_confirmer=True))
                    self.assertIsNone(precedent_prive(root,kind,'2027-03-15'))

    def test_veille_verifie_la_production_pas_le_code_retour(self):
        from autonomie.veille_cycles import production
        journal={}
        for i in range(3):
            day=(NOW.date()-dt.timedelta(days=i)).isoformat()
            journal[day]={day+'T05:17:00+00:00':{'etat':'TERMINE','reserve':{'prets':2},
                 'alertes':['RESERVE_INSUFFISANTE','RETARD_MANGA'] if i==0 else ['RESERVE_INSUFFISANTE']}}
        watch_time=NOW+dt.timedelta(hours=12)
        warnings,failures,stock=production(journal,watch_time)
        self.assertIn('RETARD_MANGA',failures)
        self.assertIn('RESERVE_INSUFFISANTE_3_JOURS',failures)
        self.assertEqual(stock['prets'],2)
        journal[NOW.date().isoformat()].update({'2027-03-15T14:17:00+00:00':{'etat':'TERMINE','reserve':{'prets':10},'alertes':[]}})
        self.assertFalse(production(journal,watch_time)[1])

    def test_banque_pleine_ne_bloque_pas_reserve_vide(self):
        from autonomie.pilote import plan
        with tempfile.TemporaryDirectory() as work,patch('autonomie.pilote.agenda',return_value=[]):
            inventory={'faits':100,'autonomes':100,'prets':2,'autonomes_illustres':2,'a_remplacer':0,'expiration_24h':0}
            goals,tasks=plan(Path(work),NOW,inventory)
            self.assertIn('DOCUMENTS',[kind for kind,*_ in tasks])
            self.assertIn('PHOTOS',[kind for kind,*_ in tasks])
            self.assertEqual(goals['DOCUMENTS']['manquants'],8)
            inventory['prets']=10
            _,tasks=plan(Path(work),NOW,inventory)
            self.assertNotIn('DOCUMENTS',[kind for kind,*_ in tasks])

    def test_reessais_sur_tous_les_services(self):
        with tempfile.TemporaryDirectory() as work:
            memory=Memory(Path(work)/'memoire.json',NOW)
            # Une panne d'un fournisseur avant J ne doit pas geler un
            # créneau dont la période de production est encore ouverte.
            for kind,delta in [('ACTUS',0),('MANGA',1),('ANECDOTE',2),('COMICS_HEBDO',3),('BD',4)]:
                day=NOW.date()+dt.timedelta(days=delta)
                due=slot_on(day)
                # Horloge 48 h avant échéance (<=42 pour les actus, 72 pour BD/Manga).
                memory.now=due-dt.timedelta(hours=24)
                key='VALIDATION@'+day.isoformat()
                for state in ('ECHEC','ATTENTE_SOURCE'):
                    memory.data['actions'][key]=dict(etat=state,module=kind,tentatives=9,attentes=9,date=(memory.now-dt.timedelta(hours=7)).isoformat())
                    with patch.object(prive,'_active',True),patch('autonomie.controle.agenda',return_value=[(kind,due,'A_PREPARER',{})]):
                        self.assertEqual(list(v.upcoming(memory)),[(key,kind,day)],(kind,state))
                memory.data['actions'][key]['date']=(memory.now-dt.timedelta(hours=1)).isoformat()
                with patch.object(prive,'_active',True),patch('autonomie.controle.agenda',return_value=[(kind,due,'A_PREPARER',{})]):
                    self.assertFalse(list(v.upcoming(memory)))

if __name__=='__main__':unittest.main()
