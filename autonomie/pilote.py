"""Planification et reprise des travaux sans publication, deux fois par jour."""
import datetime as dt
import json
import time
import signal
from pathlib import Path
from .controle import agenda,load,reserve
from .memoire import Memory,ROOT,age
from .recherche import explore
from calendrier_editorial import aware

RANKINGS = ('BD','MANGA','COMICS_HEBDO')


def plan(root, now, inventory, target=10, goal=30):
    slots = list(agenda(root,now))
    goals = {}
    tasks = {}
    def task(kind, priority, limit):
        if kind not in tasks or priority>tasks[kind][0]:
            tasks[kind]=(priority,limit)
    needs=0
    for kind,due,state,_ in slots:
        key=kind+'@'+due.date().isoformat()
        goals[key]=state
        if state!='A_PREPARER':continue
        hours=(due-now).total_seconds()/3600
        if kind in RANKINGS or kind=='ACTUS':
            if hours<=96:task(kind,100-int(hours/2),4)
        if kind=='ANECDOTE':needs+=1
        if kind=='REEL' and hours<=120:task('REEL',85,1)
        if kind=='STORY' and hours<=24:task('STORY',98,1)
    if inventory is not None:
        gap=max(0,target+inventory.get('a_remplacer',0)+inventory.get('expiration_24h',0)-inventory['prets'])
        goals['PHOTOS']={'manquants':gap,'besoins_huit_jours':needs,**inventory}
        goals['DOCUMENTS']={'manquants':max(0,goal-inventory['autonomes'])}
        if 'a_remplacer' in inventory:  # file de production privée
            # Une banque de faits invendables (images manquantes) ne remplit
            # pas la réserve. Le seul objectif est le nombre de packs libres.
            goals['DOCUMENTS']={'manquants':gap}
            if gap and inventory['faits']>inventory['prets']:
                task('PHOTOS',140,min(8,gap+2))
            if gap:
                task('DOCUMENTS',145 if inventory['faits']<=inventory['prets'] else 135,4)
        else:
            if gap:task('PHOTOS',130 if inventory['prets']<needs else 80,min(8,gap+2))
            if inventory['autonomes']<goal or inventory['faits']<target:
                task('DOCUMENTS',120 if inventory['faits']<needs else 95,4)
    else:
        goals['PHOTOS']='REGISTRE_INVERIFIABLE'
    strategy=load(Path(root)/'marketing_state'/'strategie.json')
    try:
        days=(aware(now).date()-dt.date.fromisoformat(strategy['date'])).days
        formats=strategy.get('formats')
        measured=(0<=days<=7 and strategy.get('status')=='MESURES_DISPONIBLES'
                  and isinstance(formats,dict) and any(
                      isinstance(row,dict) and type(row.get('echantillon')) is int
                      and row['echantillon']>0 for row in formats.values()))
    except (ValueError,TypeError,KeyError):
        measured=False
    goals['MARKETING']='MESURES_A_CONTROLER' if measured else 'MESURES_ABSENTES_OU_ANCIENNES'
    if not measured:task('MARKETING',45,1)
    # Observer les résultats de la dernière fenêtre complète, sans changer de créneau.
    feedback=strategy.get('controle_missions')
    if isinstance(feedback,dict):
        for key,value in feedback.items():
            try:observed=dt.date.fromisoformat(key.split('@',1)[1])
            except (IndexError,ValueError):continue
            if not 0<=(aware(now).date()-observed).days<=14:continue
            kind=key.split('@')[0]
            if kind in tasks and value in ('ABSENT','DISCORDANCE','AMBIGU'):
                if 'suivi_'+kind in goals:continue
                priority,limit=tasks[kind]
                tasks[kind]=(priority+4,limit)
                goals['suivi_'+kind]='RECONTROLER_SANS_RENVOI'
    return goals,sorted(((k,*v) for k,v in tasks.items()),key=lambda row:(-row[1],row[0]))


def inventory_ok(stock):
    return (isinstance(stock,dict) and stock.get('prets',0)>=max(1,stock.get('besoins_huit_jours',0))
            and stock.get('autonomes_illustres',0)>=stock.get('besoins_huit_jours',0))


def eligible(record, now):
    # Même cycle ou interruption récente : ne pas lancer une seconde copie.
    status=record.get('etat')
    hours=age(now,record.get('date'))
    attempts=record.get('echecs')
    if type(attempts) is not int:attempts=0
    if status=='EN_COURS':return hours>=2
    if status=='ECHEC':return hours>=min(24,2**min(max(attempts,1),5))
    return hours>=6


class TaskTimeout(BaseException):
    # Ne pas laisser un adaptateur qui intercepte Exception avaler le délai.
    pass


def bounded(worker, kind, n, remaining, *, max_seconds=None):
    def expired(signum,frame):
        raise TaskTimeout()
    # Point d'entrée Linux du job Actions, processus principal uniquement.
    limit={'PHOTOS':480,'DOCUMENTS':270,'STORY':30,'REEL':30,'MARKETING':30}.get(kind,80)
    if max_seconds is not None:limit=max_seconds
    previous=signal.signal(signal.SIGALRM,expired)
    try:
        signal.setitimer(signal.ITIMER_REAL,max(0.01,min(limit,remaining)))
        return worker(kind,n)
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        signal.signal(signal.SIGALRM,previous)


def execute(memory,tasks,worker,*,budget=20,seconds=1100,clock=time.monotonic,limits=None):
    deadline=clock()+seconds
    actions=memory.data['actions']
    seen=set()
    for kind,priority,limit in tasks:
        if budget<=0 or clock()>=deadline:break
        rec=actions.get(kind,{})
        if kind in seen or not eligible(rec,memory.now):continue
        seen.add(kind)
        n=min(limit,budget)
        budget-=n
        failures=rec.get('echecs',0)
        if type(failures) is not int:failures=0
        current=dict(etat='EN_COURS',date=memory.now.isoformat(),priorite=priority,
                     limite=n,reprise=rec.get('etat') in ('EN_COURS','ECHEC'))
        actions[kind]=current
        memory.save()
        try:
            status,details=bounded(worker,kind,n,deadline-clock(),max_seconds=limits[kind]) if limits and kind in limits else bounded(worker,kind,n,deadline-clock())
            if status not in ('PISTES','PREPARATION_VERIFIEE','INSUFFISANT','ATTENTE_SOURCE','RELEVE_GLISSANT'):
                raise ValueError('Résultat non vérifiable')
            current.update(etat=status,details=details,echecs=0)
            if current['reprise'] and status not in ('INSUFFISANT','ATTENTE_SOURCE'):
                current['reprise_verifiee']=dict(cause=rec.get('cause',rec.get('etat')),echecs=failures)
                memory.data.setdefault('historique_atelier',{}).setdefault(kind,[]).append(dict(current))
        except (TaskTimeout,Exception) as exc:
            # Isolation des modules, sans journaliser de réponse, clé ou légende.
            current.update(etat='ECHEC',cause=type(exc).__name__,echecs=min(6,failures+1))
        memory.save()
    return actions


def media_inputs(kind,now):
    """Contrôles préalables, en lecture seule. Pas de faux objet Buffer."""
    from .controle import receipts
    from PIL import Image,ImageOps
    from calendrier_editorial import reserved_kind
    from stories_illyadera import original_media,safe_canvas
    day=aware(now).date()
    if kind=='REEL':
        from reels_illyadera import next_wednesday,source_files,scene_script
        from anecdotes_auto.catalogue import bank,fingerprint
        from anecdotes_auto.run import editorial_eligible
        day=next_wednesday(now)
    parent=reserved_kind(day) or 'ANECDOTE'
    rows=[r for k,d,r in receipts(ROOT) if k==parent and d.date()==day and r.get('id_buffer')]
    if len(rows)!=1:return 'ATTENTE_SOURCE',{'parent':parent,'date':day.isoformat()}
    r=rows[0]
    if kind=='REEL':
        fact=next((x for x in bank() if x['id']==r.get('fact_id')),None)
        if not fact or not editorial_eligible(fact) or fingerprint(fact)!=r.get('empreinte_fait'):
            raise ValueError('Anecdote modifiée')
        pages=source_files(r)
        script=scene_script(fact)
        if len(pages)!=5 or len(script)!=5 or not all(script):raise ValueError('Source incomplète')
        return 'PREPARATION_VERIFIEE',{'pages':5,'phrases':5,'date':day.isoformat()}
    if parent=='ANECDOTE':source=r['dossier'],r['images'][0]
    elif parent=='ACTUS':source=r['folder'],r['names'][0]
    else:
        from stories_illyadera import source_record
        # Un reçu sans texte exige une confirmation par le workflow habituel.
        if not r.get('texte_public'):return 'ATTENTE_SOURCE',{'parent':parent}
        source=source_record({'text':r['texte_public'],'id':r['id_buffer'],'dueAt':r['date_programmee_utc']},day)
        if not source:return 'ATTENTE_SOURCE',{'parent':parent}
    with Image.open(original_media(source)) as im:
        canvas=safe_canvas(ImageOps.exif_transpose(im))
        if canvas.size!=(1080,1920):raise ValueError('Format story')
    return 'PREPARATION_VERIFIEE',{'format':'1080x1920','parent':parent,'date':day.isoformat()}


def perform(memory,kind,n):
    now=memory.now
    if kind in ('STORY','REEL'):return media_inputs(kind,now)
    if kind=='MARKETING':
        from marketing_croissance import plan_growth
        strategy=load(ROOT/'marketing_state'/'strategie.json')
        plans=plan_growth(strategy)
        # La veille publique ne remplace jamais les métriques du compte.
        from marketing_veille import SOURCES,observe
        import requests
        rows=list(SOURCES.items())
        name,(url,domain)=rows[now.date().toordinal()%len(rows)]
        shared=watch_leads(memory,strategy)
        if not shared:
            with requests.Session() as session:
                row=observe(session,name,url,domain)
            shared=watch_leads(memory,{'veille':{'date':now.date().isoformat(),'sources':[row]}})
        return 'ATTENTE_SOURCE',{'indicateurs':len(plans['par_format']),'liens_partages':shared}
    if kind=='REPRISE_ARCHIVES':
        from anecdotes_auto.stock_images import preparer_stock,reprises_archives
        from anecdotes_auto.archives_institutionnelles import resolve
        keys=reprises_archives(now)
        before=reserve(now)
        if keys:preparer_stock(limit=n,now=now,resolver=resolve,reprises=keys)
        after=reserve(dt.datetime.now(dt.timezone.utc))
        return ('PREPARATION_VERIFIEE' if after['prets']>before['prets'] else 'INSUFFISANT'),after
    if kind=='PHOTOS':
        from anecdotes_auto.stock_images import preparer_stock
        from anecdotes_auto.recherche_images import resolve_avance
        report=preparer_stock(limit=n,now=now,resolver=lambda f:resolve_avance(f,memory=memory))
        # Relecture des fichiers et empreintes après nettoyage, sans se fier au rapport.
        checked=reserve(dt.datetime.now(dt.timezone.utc))
        if checked['prets']!=report['prets_en_stock']:raise ValueError('Réserve incohérente')
        return ('PREPARATION_VERIFIEE' if checked['prets']>=report['stock_cible'] else 'INSUFFISANT'),checked
    if kind=='DOCUMENTS':
        from anecdotes_auto.decouverte import discover
        from anecdotes_auto.catalogue import STATE
        before=reserve(now)
        import preparation_privee as prive
        if prive.active():
            from anecdotes_auto.index_cible import renouveler
            report=renouveler(memory)
        else:report=discover(limit=n,now=now)
        if not report.get('rapport_reutilise'):
            visits=load(STATE/'collecte_directe_etat.json').get('visites',{})
            for url,row in visits.items():
                if isinstance(row,dict) and row.get('date')==now.isoformat():
                    outcome='-' if row.get('erreur') else ('+' if row.get('candidat') else '0')
                    memory.observe(kind,url,outcome)
        from anecdotes_auto.reserve_privee import completer
        creations=[] if prive.active() else completer(now)
        after=reserve(now)
        delta=after['autonomes']-before['autonomes']
        evidence={'creations_inedites':creations,'faits_verifies_supplementaires':delta,'autonomes':after['autonomes']}
        if delta>0:return 'PREPARATION_VERIFIEE',evidence
        if prive.active():
            evidence['recherche_ciblee']=report
            return 'INSUFFISANT',evidence
        # Nouveaux chemins après absence de corroboration, jamais promotion d'une piste.
        from .recherche import seek_confirmation,seek_relations
        from actus_9e_art.web_images import search_pages
        import requests
        from anecdotes_auto.preuves_persistantes import load_pending
        pending={}
        for filename in ('preuves_directes_candidates.json','preuves_candidates.json'):
            pending.update(load_pending(load(STATE/filename),now))
        cold=not pending and n>=3 and report.get('decouverte_directe',{}).get('candidats')==0
        if (pending and n>=2) or cold:
            with requests.Session() as session:
                def search(query):return search_pages(session,query)
                if pending:
                    evidence['recoupement']={}
                    evidence['pistes_ciblees']=seek_confirmation(memory,pending,search,evidence['recoupement'])
                else:
                    from .recherche import suivre_indice
                    visits=load(STATE/'collecte_directe_etat.json').get('visites',{})
                    n_links=suivre_indice(memory,visits,search)
                    evidence['methode']='NOMS_CROISES' if n_links is not None else 'EXPLORATION'
                    evidence['pistes_ciblees']=seek_relations(memory,search) if n_links is None else n_links
            n-=2
        evidence.update(explore(memory,kind,min(n,3)))
        evidence['pistes']+=evidence.get('pistes_ciblees',0)
    else:
        if kind.startswith('COMICS_') and n>=3:
            from .recherche import fallback_comics
            evidence=explore(memory,kind,n-2)
            if not evidence['pistes']:
                evidence['secours']=fallback_comics(memory,kind)
                if evidence['secours']['statut']=='RELEVE_LU':
                    return 'RELEVE_GLISSANT',evidence
        else:
            evidence=explore(memory,kind,n)
    return ('PISTES' if evidence['pistes'] else 'INSUFFISANT'),evidence


def watch_leads(memory,strategy):
    watch=strategy.get('veille')
    if not isinstance(watch,dict):return 0
    try:day=dt.date.fromisoformat(watch['date'])
    except (ValueError,TypeError,KeyError):return 0
    if not 0<=(memory.now.date()-day).days<=2:return 0
    count=0
    from .memoire import valid
    from urllib.parse import urlparse
    for row in watch.get('sources',[]) if isinstance(watch.get('sources'),list) else []:
        if not isinstance(row,dict) or row.get('etat')!='OBSERVE' or not valid('ACTUS',row.get('url')):continue
        origin=row['url']
        for u in row.get('liens',[])[:6] if isinstance(row.get('liens'),list) else []:
            if valid('ACTUS',u) and urlparse(origin).hostname==urlparse(u).hostname:
                memory.remember('ACTUS',u,origin,2)
                count+=1
    return count


def cycle(*,reserve_only=False):
    from anecdotes_auto.catalogue import CONFIG
    now=dt.datetime.now(dt.timezone.utc)
    mem=Memory(now=now)
    watch_leads(mem,load(ROOT/'marketing_state'/'strategie.json'))
    def inspect():
        try:inventory=reserve(dt.datetime.now(dt.timezone.utc))
        except (ValueError,OSError,KeyError,AttributeError,TypeError):inventory=None
        return plan(ROOT,now,inventory,CONFIG.get('stock_cible',10))
    goals,tasks=inspect()
    import preparation_privee as prive
    # Une veille courte entre deux éditions. La rédaction reste dans sa fenêtre.
    if prive.active():
        # En atelier, la Story dépend du parent local. Aucun suivi de comptes.
        tasks=[t for t in tasks if t[0] not in ('MARKETING','STORY','REEL')]
    if prive.active() and not reserve_only and not any(k=='ACTUS' for k,_,_ in tasks):
        tasks.append(('ACTUS',40,4))
    mem.data['objectifs']=goals
    # Garder une part pour les modules secondaires en cas de réserve épuisée.
    tasks=[(kind,priority,min(limit,3) if kind in ('BD','MANGA') else limit)
           for kind,priority,limit in tasks]
    from .controle import coordonner
    supervision=coordonner(mem,ROOT)
    from anecdotes_auto.stock_images import reprises_archives
    if any(t[0]=='PHOTOS' for t in tasks) and reprises_archives(now):
        tasks.insert(0,('REPRISE_ARCHIVES',135,1))
    # Réaffecter le budget des parents déjà contrôlés, sans changer les reçus.
    def utile(kind):
        if kind=='MARKETING':
            return age(mem.now,mem.data['actions'].get(kind,{}).get('date'))>=24*3
        if kind=='DOCUMENTS':
            recent=mem.data['actions'].get(kind,{})
            reserve_ok=inventory_ok(goals.get('PHOTOS')) and not (prive.active() and goals['PHOTOS'].get('manquants',0))
            if reserve_ok and recent.get('etat')=='INSUFFISANT' and age(mem.now,recent.get('date'))<48:return False
        if kind not in (*RANKINGS,'ACTUS','STORY','REEL'):return True
        if kind in (*RANKINGS,'ACTUS'):
            if kind=='ACTUS' and prive.active():
                return not mem.leads(kind,12)
            horizon=42 if kind=='ACTUS' else 72
            if not any(k==kind and state=='A_PREPARER' and 0<(due-now).total_seconds()<=3600*horizon
                       for k,due,state,_ in agenda(ROOT,now)):return False
            if mem.leads(kind,12):return False
        rows=[v for k,v in supervision.items() if k.startswith(kind+'@') and v['calendrier']=='A_PREPARER']
        return not rows or not rows[0].get('simulation')
    # Le cycle privé dispose de 1080 s, dont 540 pour les dossiers et une marge de sauvegarde.
    if reserve_only:
        tasks=[t for t in tasks if t[0] in ('PHOTOS','DOCUMENTS','REPRISE_ARCHIVES')]
    # Les deux files ont une enveloppe distincte. Même plafond global.
    limits={'PHOTOS':210,'DOCUMENTS':210,'REPRISE_ARCHIVES':30} if prive.active() else None
    execute(mem,[t for t in tasks if utile(t[0])],lambda kind,n:perform(mem,kind,n),budget=28,
            seconds=450 if prive.active() else 1100,limits=limits)
    mem.data['objectifs']=inspect()[0]
    coordonner(mem,ROOT)
    mem.save()
    print('AUTONOMIE',json.dumps(mem.data['objectifs'],ensure_ascii=False))
    if mem.data['objectifs']['PHOTOS']=='REGISTRE_INVERIFIABLE' or any(
            r.get('etat')=='ECHEC' and r.get('date')==now.isoformat() for r in mem.data['actions'].values()):
        raise SystemExit(1)


if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--dossiers']:
        from .validation import cycle as prepare
        prepare(Memory())
    elif not sys.argv[1:]:cycle()
    else:raise SystemExit('Option de pilotage inconnue')
