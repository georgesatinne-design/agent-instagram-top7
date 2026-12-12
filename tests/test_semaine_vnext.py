import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from calendrier_editorial import PARIS, slot_on, reserved_kind, validate_slot, utc
from anecdotes_auto.calendrier import eligible
from audit_buffer import category
from stories_illyadera import select
from pilotage_illyadera import inspect_runs


class CycleTests(unittest.TestCase):
    def test_semaine_avec_deuxieme_dimanche(self):
        monday=dt.date(2026,12,7)
        titles=['📰 LES 5 ACTUS DU 9e ART','TOP 7 MANGA','📚 ANECDOTE BD',
                'TOP 5 COMICS','TOP 7 BD','📚 ANECDOTE BD','TOP 7 COMICS']
        for index,title in enumerate(titles):
            day=monday+dt.timedelta(days=index)
            with self.subTest(day=day):
                due=slot_on(day)
                self.assertEqual(due.hour,17 if index==4 else 18)
                kind=category(title)
                self.assertEqual(kind,reserved_kind(day) or 'ANECDOTE')
                morning=due.replace(hour=8)
                validate_slot(kind,utc(due),now=morning)
                post=dict(id=str(index),dueAt=utc(due),text=title,status='sent',schedulingType='automatic')
                self.assertFalse(eligible(day,morning,[post])[0])
                evening=due.replace(hour=20)
                with patch('stories_illyadera.source_record',return_value=('folder','page.png')):
                    self.assertIsNotNone(select([post],day,evening))
                    for invalid in ([post,post],[None,post],[dict(post,status='scheduled')],[]):
                        self.assertIsNone(select(invalid,day,evening))

    def test_future_run_is_not_evidence(self):
        now=dt.datetime(2026,12,7,tzinfo=PARIS)
        result=inspect_runs([dict(id=1,status='completed',conclusion='success',
                                 created_at=(now+dt.timedelta(hours=1)).isoformat())],36,now)
        self.assertEqual(result['enregistrements_invalides'],1)
        self.assertTrue(result['succes_en_retard'])

    def test_reprise_lecture(self):
        import requests
        import pilotage_illyadera as pilot
        reply=Mock(status_code=200)
        reply.json.return_value={'workflow_runs':[]}
        with patch.dict('os.environ',{'GH_TOKEN':'test','GITHUB_REPOSITORY':'test/test'}), \
             patch.object(pilot,'EXPECTED',{'stories_illyadera.yml':30}),patch.object(pilot,'MANUAL',()), \
             patch.object(pilot.requests,'get',side_effect=[requests.Timeout(),reply]) as get:
            report=pilot.health()
        self.assertEqual(get.call_count,2)
        self.assertEqual(report['coordination']['etat'],'CONTROLE_REQUIS')

    def test_cache_distinct_des_preuves(self):
        from qualite_illyadera import quality_snapshot
        with tempfile.TemporaryDirectory() as td:
            state=Path(td)/'actus_state'
            state.mkdir()
            (state/'recherche_memoire.json').write_text('{}')
            (state/'2026-12-07.json').write_text('{"sujets":[null],"preuves_images":[123]}')
            rows=quality_snapshot(td)['ACTUS']
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['etat'],'A_CORRIGER')

    def test_decalage_audio(self):
        import reel_quality
        video=dict(codec_type='video',codec_name='h264',width=1080,height=1920,
                   pix_fmt='yuv420p',avg_frame_rate='30/1',duration='25',start_time='0')
        audio=dict(codec_type='audio',codec_name='aac',duration='25',start_time='1')
        with patch('reel_quality.subprocess.run',return_value=Mock(stdout=json.dumps({'streams':[video,audio]}))):
            with self.assertRaisesRegex(ValueError,'Départ'):
                reel_quality.inspect('fixture.mp4',25)

    def test_strategie_corrompue(self):
        from marketing_illyadera import action,metrics,DEFAULT
        from marketing_decisions import priorities
        from reel_learning import sample
        now=dt.datetime.now(dt.timezone.utc)
        self.assertEqual(action('ANECDOTE',{'formats':42}),DEFAULT['ANECDOTE'])
        self.assertEqual(metrics({'metrics':42}),{})
        with tempfile.TemporaryDirectory() as td:
            audit=Path(td)/'audit.json'
            audit.write_text(json.dumps({'date_utc':now.isoformat(),'coherence':[]}))
            self.assertIn('ACTUALISER_AUDIT_BUFFER',priorities({},audit,now)['actions'])
            bad=dict(version='V9_1',profile='A',edition='2026-12-01',partages_par_portee=float('nan'))
            self.assertEqual(sample([None],td,now,[bad]),[])

    def test_registre_corrompu_conserve_le_stock(self):
        from anecdotes_auto import stock_images as stock
        with tempfile.TemporaryDirectory() as td:
            state=Path(td)
            manifest=state/'stock.json'
            manifest.write_text('{"temoin":{}}')
            (state/'programmes.json').write_text('[null]')
            with patch.multiple(stock,STATE=state,STOCK=manifest):
                with self.assertRaisesRegex(ValueError,'Registre'):
                    stock.preparer_stock(limit=1)
            self.assertEqual(manifest.read_text(),'{"temoin":{}}')

    def test_deploiement_sans_programmation(self):
        workflows=Path(__file__).resolve().parents[1]/'.github'/'workflows'
        for name in ('actus_9e_art','anecdotes_bd_auto','comics_top7_auto','exemple_anecdote_9_decembre',
                     'hebdomadaire','manga_top7_collecte','reels_illyadera','renouvellement_anecdotes','stories_illyadera'):
            with self.subTest(workflow=name):
                source=(workflows/(name+'.yml')).read_text()
                self.assertIn("vars.ILLYADERA_PAUSE_PUBLICATION != '1' && github.event_name != 'push'",source)
                self.assertNotIn('\n  push:',source)
                self.assertIn('workflow_dispatch:',source)

    def test_relance_sans_fichier_et_stock_vide(self):
        from corrections_documentaires import execute
        now=dt.datetime(2026,12,7,9,tzinfo=PARIS)
        tasks=[dict(agent='ACTUS',reference='2026-12-07'),dict(agent='ANECDOTES',reference='test')]
        with tempfile.TemporaryDirectory() as td, patch('corrections_documentaires.repair_advice',return_value=tasks):
            result=execute(td,now=now,news=lambda:None,stock=lambda **kw:{'prets_en_stock':0})
            self.assertEqual([x['resultat'] for x in result],['A_REESSAYER','STOCK_VIDE'])

    def test_quota_partage_sans_rejouer_mutation(self):
        import requests
        import reseau_illyadera as net
        env={'GITHUB_ACTIONS':'true','GITHUB_REF':'refs/heads/main','BUFFER_API_KEY':'test',
             'ILLYADERA_DURABLE_JOURNAL':'1'}
        post=Mock(side_effect=[Mock(status_code=429,headers={'Retry-After':'790718'}),Mock(status_code=200)])
        with tempfile.TemporaryDirectory() as td, patch.dict('os.environ',env), \
             patch.object(net,'QUOTA',Path(td)/'quota.json'),patch('journal_publication.checkpoint') as save, \
             patch('reseau_illyadera.time.time',return_value=1000) as clock:
            def call(query):
                return net.graphql_request(post,'https://api.buffer.com',query=query,
                                           headers={'Authorization':'Bearer test'})
            self.assertEqual(call('mutation Create { createPost }').status_code,429)
            save.assert_called_once_with(net.QUOTA)
            self.assertEqual(json.loads(net.QUOTA.read_text()),{'retry_at':791719})
            with self.assertRaises(requests.HTTPError):call('query Queue { posts }')
            self.assertEqual(post.call_count,1)
            clock.return_value=791720
            self.assertEqual(call('query Queue { posts }').status_code,200)
            self.assertEqual(post.call_count,2)

    def test_couverture_fiche_isbn(self):
        import illyadera_covers as covers
        from test_illyadera_covers import FakeResponse,jpg
        book={'titre':'Romance Dawn','ean':'9782723488525'}
        url='https://actualitte.com/uploads/images/9782723488525-test.jpg'
        card={'titre':book['titre'],'url':url}
        with tempfile.TemporaryDirectory() as td, patch.object(covers,'_candidates',return_value=[]):
            reply=FakeResponse(url,jpg())
            reply.status_code=200
            get=Mock(return_value=reply)
            for invalid in [dict(card,url=url.replace(book['ean'],'9782344071120')),
                            dict(card,titre='Autre livre'),dict(card,url=url.replace('.com/','.com.example/'))]:
                self.assertFalse(covers.resolve_cover(dict(book,fiche_classement=invalid),td,get=get)['ok'])
            get.assert_not_called()
            self.assertTrue(covers.resolve_cover(dict(book,fiche_classement=card),td,get=get)['ok'])
            self.assertFalse(get.call_args.kwargs['allow_redirects'])

    def test_comics_grille_et_interruption(self):
        from comics_sources_hebdo import parse_bdfugue,CollectError
        from comics_sources_periodiques import parse_monthly_bdfugue
        cards=['<div><h3><a href="/livre-%d">Livre %d</a></h3>'
               '<img class="product-image-photo" alt="Livre %d" src="https://www.bdfugue.com/%d.jpg"></div>'
               % (i,i,i,i) for i in range(1,9)]
        html=('<main><h1>Meilleures ventes Comics</h1>30 derniers jours'
              '<section class="products-grid"><div class="grid">'+
              '<div>Promotion</div>'.join(cards)+'</div></section></main>')
        rows=parse_bdfugue(html)
        self.assertEqual([x['titre'] for x in rows],['Livre '+str(i) for i in range(1,9)])
        data=parse_monthly_bdfugue(html,as_of=dt.date(2026,12,11))
        self.assertEqual(data['periode_label'].upper(),'30 DERNIERS JOURS • RELEVÉ LE 11/12/2026')
        for broken in (html.replace('alt="Livre 2"','alt="Livre 4"'),
                       html.replace('/livre-3','/livre-2'),html.replace('30 derniers jours','7 jours')):
            with self.assertRaises(CollectError):parse_bdfugue(broken)

    def test_actualites_date_et_page_specialisee(self):
        from actus_9e_art.collecte import article,fetch,links
        url='https://www.manga-news.com/index.php/actus/2026/12/11/test'
        html="""<meta property="og:title" content="Un éditeur annonce une nouvelle série manga, 11 Décembre 2026">
        <div id="actu"><div class="actu-content"><p>Un éditeur annonce une nouvelle série manga dont le premier volume est prévu en janvier.</p></div></div>"""
        self.assertEqual(article(html,url)['date'],'2026-12-11')
        self.assertIsNone(article(html,url,dt.date(2026,12,10)))
        self.assertIsNone(article(html,url.replace('/11/','/12/')))
        session=Mock()
        response=session.get.return_value
        response.status_code=200
        response.encoding='ISO-8859-1'
        response.iter_content.return_value=[html.encode()]
        self.assertEqual(fetch(url,session),html)
        index='https://www.comicsblog.fr/news'
        page='<aside><a href="/12345-actu">DC Comics lance une nouvelle série</a></aside>'
        self.assertEqual(links(page,index),['https://www.comicsblog.fr/12345-actu'])

    def test_sous_titre_absent_exige_serie_tome_et_editeur(self):
        from sources.couvertures import match_catalog
        book={'rang':7,'titre':'Le Grimoire d’Elfie T7 : La Rivière aux étoiles','editeur':'DRAKOO'}
        ref="Le Grimoire d'Elfie - Tome 7 - Drakoo"
        card={'alt':ref,'url':'https://cdn.bede.fr/box/208x285/media/albums/71086.jpg'}
        self.assertIn(7,match_catalog([book],[card]))
        for bad in (ref.replace('7','8'),ref.replace('Drakoo','Autre'),ref.replace('Elfie','Autre')):
            self.assertFalse(match_catalog([book],[dict(card,alt=bad)]))
        self.assertFalse(match_catalog([book],[card,dict(card,url=card['url']+'2')]))
        self.assertFalse(match_catalog([book],[dict(card,url='https://example.com/image.jpg')]))
