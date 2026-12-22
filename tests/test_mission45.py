"""Quatre semaines avec horloge et fournisseurs simulés, sans aucun transport."""
import datetime as dt
import io
import json
import os
import tempfile
import unittest
from contextlib import ExitStack,redirect_stdout
from pathlib import Path
from unittest.mock import patch
from PIL import Image

import preparation_privee as prive
from anecdotes_auto import catalogue,stock_images
from autonomie import coffre,controle,suivi,validation as v
from autonomie.livraison import PAGES
from autonomie.memoire import Memory
from autonomie.veille_cycles import absences
from calendrier_editorial import PARIS,PeriodeIndisponible,slot_on
from media_integrite import verify_pages


def instant(day,hour):
    return dt.datetime.combine(day,dt.time(hour,17),PARIS).astimezone(dt.timezone.utc)


def exemple(n):
    urls=[f'https://{host}/exemple/{n}' for host in ('www.bnf.fr','www.citebd.org')]
    return dict(id=f'fiction-{n}',fait=f'Sujet fictif {n}',contexte='Test',topic=str(n),
                url_source=urls[0],preuves_documentaires=[
                    dict(url=u,assertions='Deux sources simulées pour cet essai') for u in urls])


class Mission45(unittest.TestCase):
    def test_quatre_semaines(self):
        start=dt.date(2027,3,15)
        with tempfile.TemporaryDirectory() as work,ExitStack() as stack,redirect_stdout(io.StringIO()):
            root=Path(work)/'atelier'
            store=Path(work)/'coffre'
            store.mkdir()
            root.mkdir()
            (root/coffre.MARQUE).write_bytes(b'DIFFUSION INTERDITE\n')
            (root/'originaux').mkdir()
            (root/'originaux/preuve.bin').write_bytes(b'preuve simulee')
            state=root/'anecdotes_state'
            state.mkdir()
            base=root/'sorties/validation'
            stock=state/'stock_photos_verifiees.json'
            facts=[exemple(n) for n in range(32)]
            facts.append(dict(facts[0],id='alias-meme-fait'))
            facts.append(dict(exemple(40),preuves_documentaires=[]))
            stack.enter_context(patch.dict(os.environ,{},clear=True))
            no_net=stack.enter_context(patch('requests.sessions.Session.send',side_effect=AssertionError('Réseau')))
            stack.enter_context(patch.multiple(prive,ROOT=root,_active=True))
            stack.enter_context(patch.object(v,'ROOT',root))
            stack.enter_context(patch.multiple(catalogue,STATE=state,bank=lambda:facts))
            stack.enter_context(patch.multiple(stock_images,STATE=state,STOCK=stock,bank=lambda:facts,
                                              editorial_eligible=lambda f:True))
            stack.enter_context(patch('anecdotes_auto.run.editorial_eligible',return_value=True))
            stack.enter_context(patch('anecdotes_auto.qualite_editoriale.score',return_value=50))
            def photos(fact):
                files=[];proofs=[]
                for page in (1,3,4):
                    file=state/f"{fact['id']}-{page}.png"
                    Image.new('RGB',(340,340),(page,int(fact['topic']),0)).save(file)
                    proof=dict(fact_id=fact['id'],page=page,sha256=v.digest(file),licence='CC0',
                               pertinence='Essai',url_commons=f"{fact['url_source']}/{page}")
                    suivi.ecrire(file.with_suffix('.json'),proof)
                    files.append(file);proofs.append(proof)
                return files,proofs

            def render(fact,folder,**kwargs):
                names=[]
                for n in range(5):
                    name=f'{n}.png'
                    Image.new('RGB',(1080,1350),(n,1,1)).save(Path(folder)/name)
                    names.append(name)
                return names
            stack.enter_context(patch('anecdotes_auto.visuels.render',render))
            incidents=set()
            def produire(kind,day,now,used,expected=None,**kwargs):
                if day==start and 'panne' not in incidents:
                    incidents.add('panne')
                    raise OSError('source indisponible')
                if day==start+dt.timedelta(days=9) and 'coupure' not in incidents:
                    incidents.add('coupure')
                    raise KeyboardInterrupt
                if day==start+dt.timedelta(days=17) and now<instant(day,14):
                    incidents.add('retard')
                    raise PeriodeIndisponible('source tardive')
                folder=base/day.isoformat()
                folder.mkdir(parents=True,exist_ok=True)
                result=dict(module=kind,date=day.isoformat(),pages=PAGES[kind],diffusion=False,
                            dossier=str(folder.relative_to(root)),empreintes=[],revision_protection=2)
                if kind=='ANECDOTE':
                    f=next(f for f in v.subjects(now) if f['id'] not in used)
                    result.update(sujet=f['id'],empreinte_fait=catalogue.fingerprint(f))
                elif kind=='ACTUS':
                    result['collecte']=now.isoformat()
                    suivi.ecrire(root/'sorties/actus_9e_art/plan.json',dict(sujets=[]))
                else:
                    end=day-dt.timedelta(days=day.weekday()+1)
                    if now.astimezone(PARIS).date()<=end:raise PeriodeIndisponible()
                    first=end-dt.timedelta(days=6)
                    v.verifier_nouveaute(kind,day,end.isoformat())
                    result['periode']=(f'COMICS_HEBDO_{end:%G}_W{end:%V}' if kind=='COMICS_HEBDO'
                                       else f'DU {first:%d/%m} AU {end:%d/%m/%Y}')
                    result['releve']=dict(observe_le=now.astimezone(PARIS).date().isoformat())
                    v.qualifier_periode(result,day)
                names=[]
                for i in range(PAGES[kind]):
                    name=f'{i}.png'
                    Image.new('RGB',(1080,1350),(day.day,day.month,i)).save(folder/name)
                    names.append(name)
                result['empreintes']=[v.digest(f) for f in verify_pages(folder,names,count=PAGES[kind])]
                result['story']=v.story(folder/names[0],folder)
                suivi.ecrire(folder/'validation.json',result)
                return result
            stack.enter_context(patch.object(v,'produce',produire))
            def mem(now):return Memory(state/'autonomie.json',now=now)
            # Un alias du fait réservé ne doit pas revenir dans le stock.
            suivi.ecrire(state/'programmes.json',{'test':dict(fact_id=facts[0]['id'],etat='PROGRAMME')})
            self.assertEqual(controle.reserve(instant(start,5))['faits'],31)
            suivi.ecrire(state/'programmes.json',{})
            # Dix disponibles et trois créneaux à affecter au démarrage.
            for _ in range(2):
                stock_images.preparer_stock(limit=8,now=instant(start,5),resolver=photos)
            self.assertEqual(controle.reserve(instant(start,5))['prets'],13)
            for i in range(28):
                day=start+dt.timedelta(days=i)
                for hour in (5,14):
                    now=instant(day,hour)
                    self.assertEqual(suivi.debut(root,now),hour==5)
                    if hour==5:
                        stock_images.preparer_stock(limit=8,now=now,resolver=photos)
                    try:v.cycle(mem(now),limit=3)
                    except KeyboardInterrupt:
                        # Arrêt après le checkpoint EN_COURS. Nouvelle extraction du même coffre.
                        coffre.sauvegarde(root,store)
                        root.rename(Path(work)/'avant')
                        root.mkdir()
                        coffre.restaure(root,store)
                        self.assertTrue(any(r['etat']=='EN_COURS' for r in mem(now).data['actions'].values()))
                        continue
                    suivi.cloture(root,mem(now),now,{})
                self.assertGreaterEqual(controle.reserve(now)['prets'],10)
                row=v.load_json(base/day.isoformat()/'suivi.json')
                self.assertEqual(set(row),{next(k for k in row if k!='STORY'),'STORY'})
                for slot in row.values():
                    self.assertEqual(slot['dernier']['etat'],'DOSSIER_VERIFIE',(day,slot))
                    self.assertLess(dt.datetime.fromisoformat(slot['historique'][-1]['controle']),
                                    dt.datetime.fromisoformat(slot['echeance']))
            self.assertEqual(incidents,{'panne','coupure','retard'})
            results=[v.load_json(base/(start+dt.timedelta(days=i)).isoformat()/'validation.json') for i in range(28)]
            self.assertEqual(len({r['sujet'] for r in results if 'sujet' in r}),12)
            self.assertEqual(len({r['story']['story_sha256'] for r in results}),28)
            self.assertFalse(list(base.rglob('*.mp4')))
            self.assertEqual(slot_on(start).utcoffset(),dt.timedelta(hours=1))
            self.assertEqual(slot_on(day).utcoffset(),dt.timedelta(hours=2))
            self.assertEqual(len(v.load_json(base/'cycles.json')),28)
            self.assertEqual((root/'originaux/preuve.bin').read_bytes(),b'preuve simulee')
            no_net.assert_not_called()

    def test_absence_et_retard(self):
        day=dt.date(2027,10,31)
        journal={day.isoformat():{instant(day,5).isoformat():dict(etat='TERMINE'),
                                  instant(day,14).isoformat():dict(etat='EN_COURS')}}
        self.assertEqual(absences(journal,instant(day,16)),[14])
        self.assertEqual(absences({},instant(day,16)),[5,14])
