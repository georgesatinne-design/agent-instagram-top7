"""Lecture indépendante des reçus. Une réservation n'est pas une diffusion."""
import datetime as dt
import json
from reel_review import surlignage_incomplet
from pathlib import Path
from calendrier_editorial import aware, parse_due, reserved_kind, slot_on, PARIS
from historique_editions import edition_key
from audit_buffer import category
from anecdotes_auto.buffer import is_story


def load(path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf8'))
        return value if isinstance(value,dict) else {}
    except (ValueError,OSError):
        return {}


def receipts(root):
    root = Path(root)
    for folder in ('buffer_receipts','manga_buffer_receipts','comics_buffer_receipts'):
        for path in (root/folder).glob('*.json'):
            r = load(path)
            if r.get('statut') != 'POST_PROGRAMME':
                continue
            try:
                kind,_ = edition_key(r['edition'])
                due = parse_due(r['date_programmee_utc'])
                if kind == reserved_kind(due.date()) and due == slot_on(due.date()):
                    yield kind,due,r
            except (TypeError,KeyError,AttributeError,ValueError):
                continue
    for kind,folder in [('ANECDOTE','anecdotes_state'),('ACTUS','actus_state'),
                        ('REEL','reels_state'),('STORY','stories_state')]:
        rows = (load(root/folder/'programmes.json').items() if kind=='ANECDOTE' else
                ((p.stem,load(p)) for p in (root/folder).glob('????-??-??.json')))
        for key,r in rows:
            if not isinstance(r,dict) or r.get('etat')!='PROGRAMME':
                continue
            try:
                day = dt.date.fromisoformat(key)
                due = parse_due(r.get('due_at') if kind=='ANECDOTE' else r.get('due'))
                if r.get('date',key)!=key or due.date()!=day:
                    continue
                if kind=='STORY':
                    if due!=dt.datetime.combine(day,dt.time(20),PARIS):continue
                elif due!=slot_on(day):continue
                if kind=='REEL' and day.weekday()!=2:continue
                if kind=='ACTUS' and reserved_kind(day)!='ACTUS':continue
                yield kind,due,r
            except (AttributeError,ValueError,TypeError):
                continue


def agenda(root,now,past=1,future=8,*,archives=False):
    today = aware(now).date()
    index = {}
    for kind,due,record in receipts(root):
        if isinstance(record.get('id_buffer'),str) and record['id_buffer'].strip():
            index.setdefault((kind,due.date()),[]).append(record)
    for i in range(-past,future+1):
        day = today+dt.timedelta(days=i)
        primary = reserved_kind(day) or 'ANECDOTE'
        existing=load(Path(root)/'sorties/validation'/day.isoformat()/'validation.json') if primary=='ANECDOTE' else {}
        occupied=existing.get('module') not in (None,primary)
        # Lire les reçus vidéo historiques uniquement lors du rapprochement.
        historique=archives and ('REEL',day) in index
        for kind in [primary,'STORY']+(['REEL'] if historique else []):
            due = dt.datetime.combine(day,dt.time(20),PARIS) if kind=='STORY' else slot_on(day)
            rows = index.get((kind,day),[])
            evidence = rows[0] if len(rows)==1 else {}
            state = 'RECU_LOCAL' if evidence else ('CONFLIT' if rows else 'A_PREPARER')
            if not rows and due<=now:state='ECHEANCE_SANS_RECU'
            if occupied and not rows and due>now:state='CONFLIT'
            if kind==primary and primary!='ANECDOTE' and index.get(('ANECDOTE',day)):
                # Même créneau réservé par un remplacement. Ne jamais préparer un doublon.
                state='CONFLIT'
            if evidence and kind in ('STORY','REEL'):
                parent = index.get((primary,day),[])
                parent_id = evidence.get('id_post_principal' if kind=='STORY' else 'id_buffer')
                if len(parent)!=1 or parent[0]['id_buffer']!=parent_id:
                    state='CONFLIT'
            if day.isoformat()=='2026-12-07' and kind in ('ANECDOTE','STORY') and (kind=='ANECDOTE' or not evidence):
                state='REFUS_SPAM_PARENT'
            yield kind,due,state,evidence


def check_sent(root,sent,now):
    from protection_instagram import rapprocher
    sent=list(sent)
    rapprocher(sent,path=Path(root)/'anecdotes_state/protection_instagram.json')
    """Entrée issue exclusivement de la requête marketing filtrée sur sent."""
    by_id = {}
    by_slot = {}
    for p in sent:
        if isinstance(p,dict) and isinstance(p.get('id'),str):
            by_id.setdefault(p['id'],[]).append(p)
            try:
                key=(parse_due(p['dueAt']),is_story(p))
                by_slot.setdefault(key,[]).append(p['id'])
            except (TypeError,KeyError,AttributeError,ValueError):
                continue
    results = {}
    for kind,due,state,record in agenda(root,now,past=14,future=0,archives=True):
        if now-due < dt.timedelta(hours=3):continue
        key = kind+'@'+due.date().isoformat()
        if state!='RECU_LOCAL':
            results[key]=state
            continue
        if len(by_slot.get((due,kind=='STORY'),[]))>1:
            results[key]='AMBIGU'
            continue
        rows=by_id.get(record['id_buffer'],[])
        if len(rows)!=1:
            results[key]='ABSENT' if not rows else 'AMBIGU'
            continue
        p=rows[0]
        try:
            text=p['text'].strip()
            media=(p.get('metadata') or {}).get('type')
            match=(p.get('status','sent')=='sent' and parse_due(p['dueAt'])==due
                   and media in ('post','reel','reels','story') and bool(text))
            if kind=='STORY':
                match=match and is_story(p) and text==record['text'].strip()
            elif kind=='REEL':
                match=match and media in ('reel','reels') and text==record['text'].strip()
            else:
                expected=record.get('texte_public') or record.get('text')
                match=match and category(text)==kind and (not expected or text==expected.strip())
                if media in ('reel','reels'):
                    reel=load(Path(root)/'reels_state'/(due.date().isoformat()+'.json'))
                    match=match and kind=='ANECDOTE' and reel.get('etat')=='PROGRAMME' and reel.get('id_buffer')==p['id']
                else:match=match and media=='post'
            results[key]='ENVOI_BUFFER_CONFIRME' if match else 'DISCORDANCE'
        except (ValueError,TypeError,AttributeError,KeyError):
            results[key]='INVERIFIABLE'
    return results


def reserve(now):
    from anecdotes_auto.catalogue import STATE,bank,independent_proofs,read
    from anecdotes_auto.run import editorial_eligible
    from anecdotes_auto.stock_reutilisable import restore
    registry=read(STATE/'programmes.json',{})
    manifest=read(STATE/'stock_photos_verifiees.json',{})
    if not isinstance(registry,dict) or not isinstance(manifest,dict) or not all(
            isinstance(r,dict) for r in registry.values()):
        raise ValueError('Registre inutilisable')
    used={r.get('fact_id') for r in registry.values() if r.get('etat') in
          ('PROGRAMME','EN_ATTENTE','EN_ATTENTE_MAJ','EXPIRE_INCERTAIN')}
    facts=bank()
    import preparation_privee as prive
    if prive.active():
        from anecdotes_auto.reserve_privee import disponibles,besoins
        facts=list(disponibles(facts,used))
    else:
        facts=[f for f in facts if editorial_eligible(f) and f['id'] not in used]
    ready=[f for f in facts if restore(f,STATE,manifest.get(f['id'],{}),now=now)]
    extra={}
    if prive.active():
        from anecdotes_auto.catalogue import CONFIG
        from anecdotes_auto.stock_reutilisable import droits_documentes
        total=len(ready)
        ready=[f for f in ready if droits_documentes([m['preuve'] for m in manifest[f['id']]['medias']])]
        extra['en_revue_droits']=total-len(ready)
        horizon=dt.timedelta(days=CONFIG.get('stock_validite_jours',21)-1)
        extra['a_remplacer']=besoins(now)
        extra['expiration_24h']=sum(now-dt.datetime.fromisoformat(manifest[f['id']]['date_controle'])>=horizon for f in ready)
    return dict(prets=len(ready), faits=len(facts),**extra,
                autonomes=sum(independent_proofs(f) for f in facts),
                autonomes_illustres=sum(independent_proofs(f) for f in ready))


def coordonner(memory, root):
    """Rapproche les preuves de préparation du calendrier sans fabriquer de reçu."""
    from .memoire import age
    import re
    objectifs=memory.data['objectifs']
    actions=memory.data['actions']
    from marketing_croissance import FORMATS
    plans=FORMATS
    def digest(value):
        return isinstance(value,str) and bool(re.fullmatch('[0-9a-f]{64}',value))
    from protection_instagram import etat
    objectifs['protection_instagram']=etat()
    supervision={}
    for kind,due,state,_ in agenda(root,memory.now,past=14,future=8):
        day=due.date().isoformat()
        key=kind+'@'+day
        parent=reserved_kind(due.date()) or 'ANECDOTE'
        record=actions.get('VALIDATION@'+day,{})
        row={'calendrier':state,'parent':parent,'indicateur':plans[kind][0]}
        supervision[key]=row
        if state=='REFUS_SPAM_PARENT':
            row.update(controle='REFUS_SPAM_PARENT',diffusion=False)
            continue
        if state in ('CONFLIT','RECU_LOCAL'):
            row['controle']='RECONCILIATION_REQUISE_SANS_RENVOI'
            continue
        if record.get('module')!=parent or age(memory.now,record.get('date'))>168:continue
        d=record.get('details',{})
        row['controle']=record.get('etat')
        if row['controle'] in ('ECHEC','ATTENTE_SOURCE'):
            row.update(diffusion=False,cause=record.get('cause',row['controle']),
                       tentatives=record.get('tentatives',0))
            earliest=dt.datetime.fromisoformat(record['date'])+dt.timedelta(hours=6)
            if (max(memory.now,earliest)<due and record.get('attentes',0)<4
                    and (row['controle']=='ATTENTE_SOURCE' or row['tentatives']<2)):
                row['nouvel_essai_possible_des']=earliest.isoformat()
        if row['controle'] not in ('DOSSIER_VERIFIE','REVUE_REQUISE'):continue
        if not isinstance(d,dict):
            row['controle']='PREUVE_INCOMPLETE'
            continue
        hashes=d.get('empreintes',[])
        if (d.get('date')!=day or not isinstance(hashes,list) or len(hashes)!=d.get('pages')
            or not hashes or not all(map(digest,hashes)) or len(set(hashes))!=len(hashes)):
            row['controle']='PREUVE_INCOMPLETE'
            continue
        if kind=='STORY':
            story=d.get('story',{})
            if not isinstance(story,dict) or story.get('parent_sha256')!=hashes[0] or not digest(story.get('story_sha256')):
                row['controle']='PREUVE_INCOMPLETE'
                continue
        if kind=='REEL' and (not isinstance(d.get('reel'),dict) or not digest(d['reel'].get('sha256'))):
            row['controle']='PREUVE_INCOMPLETE'
            continue
        row['simulation']=True
        row['diffusion']=False
        row['alertes_protection']=d.get('protection',{}).get(kind.lower() if kind in ('REEL','STORY') else 'parent',[])
        row['revue']=[k for k in ('glissant','droits_a_revoir','genres_incertains','periode_a_confirmer') if d.get(k)]
        if set(row['alertes_protection'])-{'TRANSPARENCE_A_VERIFIER'}:
            row['revue'].append('protection_instagram')
            row['controle']='REVUE_REQUISE'
        if kind=='REEL' and d['reel'].get('mots_alignes')!=d['reel'].get('mots'):
            track=d['reel'].get('sous_titres',{})
            row['revue'].append('surlignage' if track.get('texte_complet') else 'sous_titres')
            row['controle']='REVUE_REQUISE'
    objectifs['supervision']=supervision
    return supervision
