"""Préparation de dossiers hors diffusion, dans une copie de travail isolée."""
import datetime as dt
import preparation_privee as prive
from calendrier_editorial import PeriodeIndisponible,aware,reels_enabled
import hashlib
import json
from reel_review import surlignage_incomplet
from pathlib import Path
from PIL import Image,ImageOps
from .memoire import ROOT
from media_integrite import verify_pages,atomic_bytes


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def story(source,folder):
    from stories_illyadera import safe_canvas
    folder.mkdir(parents=True,exist_ok=True)
    target=folder/'story.png'
    with Image.open(source) as im:
        safe_canvas(ImageOps.exif_transpose(im)).save(target)
    verify_pages(folder,[target.name],count=1,size=(1080,1920))
    return {'parent_sha256':digest(source),'story_sha256':digest(target)}


def subjects(now,video=False):
    from anecdotes_auto.catalogue import STATE,bank,read,independent_proofs,curated_proofs
    from anecdotes_auto.reserve_privee import disponibles
    from anecdotes_auto.run import editorial_eligible
    from anecdotes_auto.stock_reutilisable import restore
    from anecdotes_auto.qualite_editoriale import score
    registry=read(STATE/'programmes.json',{})
    used={r.get('fact_id') for r in registry.values() if r.get('etat') in
          ('PROGRAMME','EN_ATTENTE','EN_ATTENTE_MAJ','EXPIRE_INCERTAIN')}
    stock=read(STATE/'stock_photos_verifiees.json',{})
    rows=[]
    for f in disponibles(bank(),used) if prive.active() else bank():
        if not editorial_eligible(f) or f['id'] in used:continue
        if prive.active() and not (independent_proofs(f) or curated_proofs(f)):continue
        assets=restore(f,STATE,stock.get(f['id'],{}),now=now)
        if not assets:continue
        licenses=[p['licence'].lower() for p in assets[1]]
        if video and not prive.active() and not all(s.startswith(('domaine public','public domain','cc0')) for s in licenses):continue
        archive=all(s.startswith(('domaine public','public domain')) for s in licenses)
        rows.append((not independent_proofs(f),video and not prive.active() and not archive,f['id'],f))
    return [r[-1] for r in sorted(rows,key=lambda r:(r[0],r[1],r[2] if video else -score(r[3])))]


def anecdote(now,day,video=False,exclude=(),*,destination=None):
    from anecdotes_auto.run import stage_fact
    from calendrier_editorial import reserved_kind
    if (ROOT/'.git').exists():raise RuntimeError('Copie isolée requise')
    if reserved_kind(day):raise ValueError('Créneau réservé à un autre format')
    if video:raise ValueError('Vidéo désactivée')
    choices=subjects(now,video)
    if prive.active():
        exclude=set(exclude)
        for previous in (ROOT/'sorties/validation').glob('*/validation.json'):
            if previous.parent.name!=day.isoformat():
                exclude.add(load_json(previous).get('sujet'))
    fact=next((x for x in choices if x['id'] not in exclude),None)
    if not fact:raise ValueError('Aucun dossier compatible disponible')
    plan=stage_fact(fact,day,'georgesatinne-design/agent-instagram-top7',now)
    folder=ROOT/plan['dossier']
    verify_pages(folder,plan['images'],count=5)
    files=[folder/name for name in plan['images']]
    out=destination or ROOT/'sorties'/'validation'/day.isoformat()
    result={'date':day.isoformat(),'sujet':fact['id'],'pages':len(files),'source':fact['url_source'],
            'empreintes':[digest(p) for p in files],
            'dossier':plan['dossier'],'story':story(files[0],out)}
    if prive.active():
        from anecdotes_auto.catalogue import fingerprint
        result.update(diffusion=False,decision='RESERVEE_AU_PROPRIETAIRE',empreinte_fait=fingerprint(fact))
    if video:
        from reels_illyadera import render,inspect_video
        from reel_review import verify_timeline
        from reel_learning import select_profile
        target=out/'reel.mp4'
        render(files,fact,target,select_profile(day,ROOT))
        timeline=json.loads((out/'montage.json').read_text())
        verify_timeline(timeline)
        if digest(out/'cover.png')!=timeline['cover_sha256'] or digest(out/'review.jpg')!=timeline['review']['contact_sheet_sha256']:
            raise ValueError('Médias du montage modifiés')
        result['reel']=dict(secondes=inspect_video(target),sha256=digest(target),
                            mots_alignes=timeline['aligned_words'],mots=timeline['total_words'],
                            plans=timeline['shots'],archives=timeline['archive_used_count'])
        from reel_review import sous_titres
        result['reel']['sous_titres']=sous_titres(timeline,out)
    from protection_instagram import auditer
    auditer(ROOT,result,files,plan['texte_public'],destination=destination)
    atomic_bytes(out/'validation.json',json.dumps(result,ensure_ascii=False,indent=2).encode())
    return result


def load_json(path):
    return json.loads(path.read_text(encoding='utf8'))


def inspect_parent(kind,day,folder):
    """Les médias sont vérifiés sur disque, indépendamment du code de sortie."""
    out=ROOT/'sorties'/'validation'/day.isoformat()
    result={'date':day.isoformat(),'module':kind}
    folder=(ROOT/folder).resolve()
    if not folder.is_relative_to(ROOT):raise ValueError('Dossier hors de la copie de travail')
    if kind=='ACTUS':
        plan=load_json(folder/'plan.json')
        if plan.get('etat')!=('PREPARATION_PRIVEE' if prive.active() else 'PRET') or plan['date']!=day.isoformat():
            raise ValueError('Édition Actus indisponible')
        if len(set(plan['urls']))!=5 or len(plan['preuves_images'])!=5:
            raise ValueError('Sujets ou preuves images incomplets')
        if prive.active():
            result['collecte']=plan.get('collecte')
        result['droits_a_revoir']=sum(not p.get('licence') or p['licence']=='Droits non renseignés'
                                      for p in plan['preuves_images'])
        folder=(ROOT/plan['folder']).resolve()
        if not folder.is_relative_to(ROOT/'public_media'/'actus_9e_art'):raise ValueError('Chemin Actus invalide')
        pages=verify_pages(folder,plan['names'],count=6)
    else:
        manifest=load_json(folder/'post_manifest.json')
        if manifest.get('ready_to_stage') is not True or manifest.get('source_validated') is not True:
            raise ValueError('Contrôles du classement non satisfaits')
        module=manifest['category']
        if module=='COMICS':module+='_'+manifest['cadence']
        if module!=kind:raise ValueError('Classement incohérent')
        pages=verify_pages(folder,manifest['pages'],count=6 if kind=='COMICS_HEBDO' else 8)
        result['periode']=manifest.get('period')
        if kind.startswith('COMICS'):
            data=load_json(folder.parent/'classement_comics.json')
            result['periode']=data.get('periode_label') or data['edition']
            result['edition_source']=data['edition']
            result['date_releve']=data.get('date_releve') or data.get('date_article')
            result['glissant']=data.get('mode_interne') in ('BDFUGUE_HEBDO_30J',)
        observation=folder.parent/'observation.json'
        if kind in ('BD','MANGA') and observation.exists():result['releve']=load_json(observation)
        if kind=='MANGA':
            state=load_json(folder.parent/'ETAT.json')
            result['genres_incertains']=state['genres_incertains']
            result['mode']=state['mode_publication']
    if prive.active():result.update(diffusion=False,decision='RESERVEE_AU_PROPRIETAIRE')
    result.update(pages=len(pages),dossier=str(folder.relative_to(ROOT)),
                  empreintes=[digest(p) for p in pages],story=story(pages[0],out))
    qualifier_periode(result,day)
    if prive.active() and kind in ('BD','MANGA','COMICS_HEBDO','ACTUS'):
        from .concordance import verifier
        verifier(ROOT,result,plan if kind=='ACTUS' else None)
        result['concordance']=1
    from protection_instagram import auditer
    caption=folder/'legende_instagram.txt'
    text=plan.get('text','') if kind=='ACTUS' else (caption.read_text() if caption.is_file() else '')
    auditer(ROOT,result,pages,text)
    if kind=='ACTUS' and prive.active():
        atomic_bytes(out/'actualites.json',json.dumps(plan,ensure_ascii=False).encode())
    atomic_bytes(out/'validation.json',json.dumps(result,ensure_ascii=False,indent=2).encode())
    return result


def verifier_nouveaute(kind,day,end):
    for file in (ROOT/'sorties/validation').glob('*/validation.json'):
        if file.parent.name==day.isoformat():continue
        row=load_json(file)
        if row.get('module')==kind and row.get('periode_source') and row['periode_source'][1]>=end:
            raise PeriodeIndisponible('Édition identique ou plus récente déjà préparée')


def produce(kind,day,now,exclude=(),expected=None,*,memory=None):
    if (ROOT/'.git').exists():raise RuntimeError('Copie isolée requise pour la préparation')
    output=ROOT/'sorties'
    observation_source=None
    today=aware(now).date()
    if kind=='ANECDOTE':
        folder=output/'validation'/day.isoformat()
        if prive.active() and (folder/'validation.json').exists():
            return remplacer_anecdote(folder,now,day,exclude)
        return anecdote(now,day,video=reels_enabled() and day.weekday()==2,exclude=exclude)
    if kind=='BD':
        from surveillance_bd import probe
        from agent import run
        dest=output/'hebdomadaire'
        if prive.active() or expected:
            dest=dest/day.isoformat()/('actualise' if expected else 'initial')
        snapshot=(dest if prive.active() or expected else output)/'snapshot_bd_verifie.json'
        from sources.collecte import collect_bd
        alternative=None
        options={'collect':lambda:collect_bd(periode_attendue=expected)} if expected else {}
        if prive.active():
            from sources.collecte import bd_disponible
            from sources.edistat import relever
            from requests import RequestException
            try:raw=bd_disponible(today,output/'hebdomadaire/releves')
            except PeriodeIndisponible:raw=None
            if raw and (day-dt.date.fromisoformat(raw['fin_ventes'])).days>14:
                raw['archive_datee']=True
            if not raw or raw.get('archive_datee'):
                try:
                    raw,alternative=relever(ROOT,today,raw['fin_ventes'] if raw else '')
                    raw['limites_collecte']=['Sélection distincte du panel GfK']
                    dest=output/'hebdomadaire'/day.isoformat()/('edistat_'+raw['fin_ventes'])
                    snapshot=dest/'snapshot_bd_verifie.json'
                except (ValueError,OSError,RequestException,KeyError,RuntimeError) as exc:
                    cause=str(exc) if isinstance(exc,ValueError) else type(exc).__name__
                    if not raw:raise PeriodeIndisponible('Aucun relevé vérifiable') from exc
                    raw['limites_collecte'].append(cause[:90])
            expected=[raw['debut_ventes'],raw['fin_ventes']]
            if raw.get('archive_datee'):
                cause=PeriodeIndisponible('Archive BD datée, aucun nouveau classement')
                cause.archive_bd=dict(periode=expected,url=raw['url_source'],empreinte=raw['page_sha256'],
                                      observe_le=raw['observe_le'],limites=raw['limites_collecte'],
                                      statut='ARCHIVE_DATEE',nouveau=False)
                raise cause
            verifier_nouveaute(kind,day,expected[1])
            options={'collect':lambda:raw}
            observation_source=dict(periode=expected,url=raw['url_source'],observe_le=today.isoformat(),
                                    page_sha256=raw['page_sha256'],limites=raw['limites_collecte'])
        observation=probe(output=snapshot,now=now,**options)
        if expected and [observation['debut_ventes'],observation['fin_ventes']]!=expected:raise ValueError('Période BD indisponible')
        if not observation['nouveau']:raise ValueError('Édition BD déjà traitée')
        if alternative:
            from sources.edistat import produire as produire_bd
            produire_bd(dest,raw,alternative)
            observation_source['methode']=raw['nature_classement']
        else:
            summary=run(dest,snapshot,verified_snapshot=True)
            if not summary['dossiers']:raise ValueError('Aucun rendu BD')
        folder=dest/'BD'
    elif kind=='MANGA':
        from manga_pipeline_auto import produire
        opts={'periode_attendue':expected} if expected else {}
        if prive.active():
            from manga_sources_hebdo import dernier_releve,pub_date
            opts=dernier_releve(today)
            expected=opts['periode_attendue']
            verifier_nouveaute(kind,day,expected[1])
            opts['sortie']=output/'manga_production'/day.isoformat()
            observation_source=dict(periode=expected,url=opts['article_url'],observe_le=today.isoformat(),
                                    page_sha256=prive.conserver(opts['html_actualitte'].encode(),opts['article_url'],nature='top200'),
                                    publie_le=pub_date(opts['html_actualitte']).isoformat())
        folder=produire(skip_finalized=True,**opts)/'MANGA'
    elif kind.startswith('COMICS_'):
        from comics_pipeline_periodique import run_one
        cadence=kind.split('_')[1]
        opts={'output':output/'comics_periodique'/day.isoformat()/'initial'} if prive.active() else {}
        if expected or prive.active():
            from comics_sources_periodiques import collect_one
            data,proof=collect_one(cadence,now=now)
            if data['mode_interne']!='MDCU_HEBDO':
                atomic_bytes(output/'comics_periodique/observation_glissante.json',
                             json.dumps(dict(releve=data,preuve=proof),ensure_ascii=False).encode())
                raise PeriodeIndisponible('BDFugue ne documente pas la semaine')
            verifier_nouveaute(kind,day,data['fin_ventes'])
            if not expected:
                end=day-dt.timedelta(days=day.weekday()+1)
                expected=[(end-dt.timedelta(days=6)).isoformat(),end.isoformat()]
            check=dict(module=kind,periode=data['edition'],glissant=data['mode_interne']!='MDCU_'+cadence)
            qualifier_periode(check,day)
            if check['periode_source']!=expected:raise PeriodeIndisponible('Période comics indisponible')
            opts['prebuilt']=(data,proof)
            opts['output']=output/'comics_periodique'/day.isoformat()
        folder=run_one(cadence,now=now,skip_finalized=True,**opts)/'COMICS'
    elif kind=='ACTUS':
        from actus_9e_art.run import prepare,OUT
        prepare('georgesatinne-design/agent-instagram-top7',now=now,**(dict(memory=memory) if memory else {}))
        folder=OUT
    else:raise ValueError('Mission non reconnue')
    if observation_source:
        atomic_bytes(folder.parent/'observation.json',json.dumps(observation_source).encode())
    return inspect_parent(kind,day,folder)


def upcoming(memory):
    """Le parent fournit la Story et éventuellement la vidéo du mercredi."""
    from .controle import agenda
    from .memoire import age
    from calendrier_editorial import aware
    records=memory.data['actions']
    for kind,due,status,_ in agenda(ROOT,memory.now,past=0,future=8 if prive.active() else 5):
        if kind in ('REEL','STORY') or status!='A_PREPARER':continue
        day=due.date()
        hours=(due.astimezone(dt.timezone.utc)-memory.now.astimezone(dt.timezone.utc)).total_seconds()/3600
        video_day=reels_enabled() and day.weekday()==2
        lead=120 if kind=='ANECDOTE' and video_day else 96
        if prive.active() and kind=='ANECDOTE' and not video_day:lead=192
        if kind=='ACTUS' and prive.active():lead=42
        from calendrier_editorial import TOP_MARGIN,ANECDOTE_MARGIN
        if not (ANECDOTE_MARGIN if kind=='ANECDOTE' else TOP_MARGIN)<hours*60<=lead*60:continue
        if prive.active() and kind=='COMICS_HEBDO' and aware(memory.now).date()<day-dt.timedelta(days=day.weekday()+1):
            continue
        if prive.active() and kind in ('BD','MANGA') and hours>72:continue
        key='VALIDATION@'+day.isoformat()
        prior=records.get(key,{})
        if prior.get('etat') in ('DOSSIER_VERIFIE','REVUE_REQUISE'):
            details=prior.get('details',{})
            if kind=='ACTUS' and prive.active() and aware(memory.now).date()==day:
                from calendrier_editorial import parse_due
                collected=details.get('collecte')
                initiale=not collected and not prior.get('derniere_verification')
                if initiale or ((not collected or parse_due(collected).date()!=day)
                                and age(memory.now,prior.get('date'))>=6):
                    yield key,kind,day
                continue
            from .livraison import corrobore
            if (kind=='ANECDOTE' and details.get('sujet') and (prive.active() or (ROOT/'.preparation-privee').exists())
                    and not corrobore(details['sujet'])):
                if age(memory.now,prior.get('date'))>=6:yield key,kind,day
                continue
            if (prive.active() and kind in ('BD','MANGA') and day==aware(memory.now).date()
                    and (details.get('releve') or {}).get('observe_le')!=day.isoformat()
                    and age(memory.now,prior.get('date'))>=6):
                yield key,kind,day
                continue
            if not (prive.active() and details.get('periode_a_confirmer')
                    and details.get('periode_attendue') and prior.get('module')==kind
                    and aware(memory.now).date().isoformat()>details['periode_attendue'][1]
                    and age(memory.now,prior.get('date'))>=(6 if day==aware(memory.now).date() else 20)):
                continue
        # Réserver deux tentatives au jour J, même après une panne survenue à J-3.
        today=aware(memory.now).date()
        if prive.active() and day==today and prior.get('etat') in ('ATTENTE_SOURCE','ECHEC','EN_COURS'):
            if prior.get('essais_jour',0)<2 and (age(memory.now,prior.get('date'))>=6
                    or prior.get('incident_reprise') and not prior.get('tentatives')):
                yield key,kind,day
            continue
        if prive.active():
            # Une panne ancienne ne condamne pas un créneau encore ouvert.
            # Deux cycles réels par jour, délai minimum de six heures entre essais.
            if age(memory.now,prior.get('date'))>=6 or (prior.get('incident_reprise') and not prior.get('tentatives')):
                yield key,kind,day
            continue
        if prior.get('etat')=='ATTENTE_SOURCE' and prior.get('attentes',1)>=4:continue
        # Une seule reprise après ajout d'index, sans réinitialiser le compteur.
        corrected=(kind=='ACTUS' and prior.get('module')=='ACTUS' and
                   prior.get('etat')=='ECHEC' and prior.get('cause')=='RuntimeError' and
                   prior.get('origine') in ('collecte.py:230','collecte.py:231') and
                   prior.get('tentatives') in (1,2) and not prior.get('index_complementaires'))
        corrected=corrected or (kind=='ACTUS' and prior.get('module')=='ACTUS'
                   and prior.get('origine')=='collecte.py:323' and prior.get('cause')=='RuntimeError'
                   and prior.get('tentatives')==2 and not prior.get('collecte_v44'))
        corrected=corrected or (kind=='MANGA' and prior.get('module')=='MANGA'
                   and prior.get('origine')=='manga_sources_hebdo.py:416'
                   and prior.get('tentatives')==2)
        if prior.get('etat')=='ECHEC' and prior.get('tentatives',0)>=2 and not corrected:
            if kind!='ANECDOTE' or prior.get('stock')==memory.data['objectifs'].get('PHOTOS',{}):continue
        if age(memory.now,prior.get('date'))<6 and not (prior.get('incident_reprise') and not prior.get('tentatives')):continue
        yield key,kind,day


def prioriser_dossiers(jobs, records, limit):
    """Réserver la première place à l'échéance proche, puis favoriser les
    dossiers encore non essayés plutôt que deux reprises du même cycle.
    Le budget global et les délais de sécurité restent inchangés."""
    ordered=sorted(jobs,key=lambda job:(job[2],job[1]!='ACTUS'))
    if limit<=0 or not ordered:return []
    selected=[ordered.pop(0)]
    while ordered and len(selected)<limit:
        used={job[1] for job in selected}
        def priority(job):
            prior=records.get(job[0],{})
            retry=prior.get('etat') in ('ECHEC','ATTENTE_SOURCE','EN_COURS')
            return (retry,job[1] in used,job[2],job[1]!='ACTUS')
        chosen=min(ordered,key=priority)
        ordered.remove(chosen)
        selected.append(chosen)
    return selected


def cycle(memory,limit=2,seconds=540):
    import time
    from .pilote import bounded,TaskTimeout
    from .memoire import age
    if (ROOT/'.git').exists():raise RuntimeError('Exécution dans une copie sans dépôt uniquement')
    records=memory.data['actions']
    deadline=time.monotonic()+seconds
    used={r.get('details',{}).get('sujet') for k,r in records.items()
          if k.startswith('VALIDATION@') and isinstance(r.get('details'),dict) and age(memory.now,r.get('date'))<168}
    pending=prioriser_dossiers(upcoming(memory),records,limit)
    for index,(key,kind,day) in enumerate(pending):
        remaining=deadline-time.monotonic()
        if remaining<30:break
        prior=records.get(key,{})
        refresh=prior.get('details',{}).get('periode_attendue') if prior.get('etat')=='REVUE_REQUISE' else None
        entry={'etat':'EN_COURS','module':kind,'date':memory.now.isoformat(),
               'tentatives':prior.get('tentatives',0)+1,
               'stock':memory.data['objectifs'].get('PHOTOS',{}) if kind=='ANECDOTE' else None,
               'reprise':prior.get('etat') in ('EN_COURS','ECHEC')}
        if day==aware(memory.now).date():entry['essais_jour']=prior.get('essais_jour',0)+1
        if kind=='ACTUS':entry.update(index_complementaires=True,collecte_v44=True)
        if prior.get('incident_reprise'):entry['incident_reprise']=prior['incident_reprise']
        preserve=refresh or (prior.get('details') and prior.get('etat') in ('DOSSIER_VERIFIE','REVUE_REQUISE'))
        if preserve:
            records[key]=dict(prior,date=entry['date'],tentatives=entry['tentatives'])
        else:
            records[key]=entry
        memory.save()
        try:
            def construire(k,n):
                if k=='ACTUS' and prive.active():return produce(k,day,memory.now,used,memory=memory)
                if refresh:return produce(k,day,memory.now,used,refresh)
                return produce(k,day,memory.now,used)
            # Préserver au moins 90 s par autre dossier sélectionné en atelier.
            # Ne jamais donner toute la fenêtre à une source lente.
            share=max(30,remaining-90*(len(pending)-index-1)) if prive.active() else remaining
            result=bounded(construire,kind,1,share,max_seconds=360)
            if preserve:
                memory.data.setdefault('historique_atelier',{}).setdefault(key,[]).append(prior)
                records[key]=entry
            if result.get('sujet'):used.add(result['sujet'])
            review=any(result.get(k) for k in ('glissant','genres_incertains','periode_a_confirmer','droits_a_revoir'))
            reel=result.get('reel')
            if reel and surlignage_incomplet(reel):
                review=True
            entry.pop('incident_reprise',None)
            entry.update(etat='REVUE_REQUISE' if review else 'DOSSIER_VERIFIE',details=result)
            if kind=='ACTUS':
                from .memoire import valid
                from anecdotes_auto.decouverte import editorial_priority
                for item in load_json(ROOT/'sorties/actus_9e_art/plan.json').get('sujets',[]):
                    url=item.get('url')
                    if valid('DOCUMENTS',url):
                        weight=editorial_priority(item.get('title',''),url)
                        if weight:memory.remember('DOCUMENTS',url,url,weight)
        except PeriodeIndisponible as exc:
            if hasattr(exc,'archive_bd'):
                records[key]['archive_bd']=exc.archive_bd
                print('ARCHIVE_BD_SANS_NOUVEAUTE',*exc.archive_bd['periode'],flush=True)
            entry.update(etat='ATTENTE_SOURCE',tentatives=prior.get('tentatives',0),
                         cause=type(exc).__name__)
            if prior.get('etat')=='ATTENTE_SOURCE':
                entry['attentes']=prior.get('attentes',1)+1
            if preserve:
                records[key].update(derniere_verification={'cause':'ATTENTE_SOURCE'},
                                    tentatives=entry['tentatives'])
        except (TaskTimeout,Exception) as exc:
            import traceback
            frame=traceback.extract_tb(exc.__traceback__)[-1]
            entry.update(etat='ECHEC',cause=type(exc).__name__,
                         origine=f'{Path(frame.filename).name}:{frame.lineno}')
            if preserve:
                records[key]['derniere_verification']=dict(cause=entry['cause'],origine=entry['origine'])
        memory.save()
        print('VALIDATION',key,kind,entry['etat'],entry.get('cause',''),flush=True)

    from .controle import coordonner
    coordonner(memory,ROOT)
    memory.save()


def qualifier_periode(result, day):
    """Comparer la période affichée au créneau sans convertir un relevé glissant."""
    import re
    from datetime import date, timedelta
    kind = result.get('module')
    if kind not in ('BD','MANGA','COMICS_HEBDO'):
        return
    end = day - timedelta(days=day.weekday()+1)
    start = end - timedelta(days=6)
    result['periode_attendue'] = [start.isoformat(),end.isoformat()]
    label = result.get('periode') or ''
    match = re.fullmatch(r'DU (\d\d)/(\d\d) AU (\d\d)/(\d\d)/(\d{4})',label.upper())
    source = None
    if match and not result.get('glissant'):
        d,m,j,n,y = map(int,match.groups())
        try:
            source = [date(y-int(m>n),m,d).isoformat(),date(y,n,j).isoformat()]
        except ValueError:
            pass
    if kind.startswith('COMICS') and not result.get('glissant'):
        label=result.get('edition_source') or label
        try:
            year,week = re.fullmatch(r'COMICS_HEBDO_(\d{4})_W(\d{2})',label).groups()
            first = date.fromisocalendar(int(year),int(week),1)
            last = first + timedelta(days=6)
            source = [first.isoformat(),last.isoformat()]
        except (AttributeError,ValueError):
            pass
    obs=result.get('releve')
    if kind in ('BD','MANGA') and source and obs and obs.get('periode')==source:
        observed=date.fromisoformat(obs['observe_le'])
        first,last=map(date.fromisoformat,source)
        if (first.weekday()==0 and (last-first).days==6 and last<observed<=day
                and (day-last).days<=14
                and (kind!='MANGA' or last<date.fromisoformat(obs['publie_le'])<=observed)):
            result['periode_calendaire']=result['periode_attendue']
            result['periode_attendue']=source
    result['periode_source'] = source
    result['periode_a_confirmer'] = source != result['periode_attendue']
    result['controle_periode'] = ('GLISSANTE' if result.get('glissant') else
        'NON_DOCUMENTEE' if not source else 'DECALAGE' if result['periode_a_confirmer'] else 'CONFORME')


def remplacer_anecdote(folder,now,day,exclude):
    # Préparer à côté du dossier actif pour que l'échec du rendu ne le détruise pas.
    import shutil,tempfile
    from .livraison import corrobore
    from .controle import agenda
    previous=load_json(folder/'validation.json')
    if (previous.get('diffusion') is not False or corrobore(previous.get('sujet'))
            or not any(k=='ANECDOTE' and due.date()==day and state=='A_PREPARER'
                       for k,due,state,_ in agenda(ROOT,now,past=0,future=8))):
        raise ValueError('Remplacement non autorisé')
    old=(ROOT/previous['dossier']).resolve()
    if not old.is_relative_to(ROOT/'public_media/anecdotes_bd'):raise ValueError('Dossier hors atelier')
    revision=digest(folder/'validation.json')[:20]
    archive=ROOT/'sorties/anecdotes_bd/archives'/day.isoformat()/revision
    archive.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as td:
        staged=Path(td)/'edition'
        result=anecdote(now,day,video=reels_enabled() and day.weekday()==2,exclude=exclude,destination=staged)
        if not corrobore(result['sujet']):raise ValueError('Preuves insuffisantes')
        if set(result['protection']['parent'])-{'TRANSPARENCE_A_VERIFIER'}:
            raise ValueError('Contrôle éditorial nécessaire')
        shutil.copytree(old,archive/'pages',dirs_exist_ok=True)
        if (archive/'validation').exists():raise ValueError('Archive déjà présente')
        folder.rename(archive/'validation')
        try:staged.rename(folder)
        except BaseException:
            (archive/'validation').rename(folder)
            raise
        return result
