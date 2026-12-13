"""Reconstituer la supervision des médias effectivement restaurés."""
import datetime as dt
import json
from reel_review import surlignage_incomplet
from .validation import ROOT, digest, load_json
from .controle import coordonner, reserve
from calendrier_editorial import reserved_kind
import preparation_privee as prive


def reprendre(m):
    if not prive.active():
        raise RuntimeError('Atelier privé requis')
    actions = m.data['actions']
    for path in (ROOT/'sorties/validation').glob('*/validation.json'):
        day = dt.date.fromisoformat(path.parent.name)
        key = 'VALIDATION@'+day.isoformat()
        if reserved_kind(day)=='REPOS':
            # Les médias historiques restent dans le coffre, hors des objectifs actifs.
            actions.pop(key,None)
            continue
        result = load_json(path)
        module = result.get('module','ANECDOTE')
        folder = (ROOT/result['dossier']).resolve()
        if (result.get('diffusion') is not False or result['date']!=day.isoformat()
                or module!=(reserved_kind(day) or 'ANECDOTE') or not folder.is_relative_to(ROOT)):
            raise ValueError('Dossier incohérent')
        hashes = result['empreintes']
        story = result['story']
        if (not hashes or len(set(hashes))!=result['pages'] or len(hashes)!=result['pages']
                or not set(hashes).issubset({digest(p) for p in folder.glob('*.png') if not p.is_symlink()})
                or story['parent_sha256']!=hashes[0]
                or digest(path.parent/'story.png')!=story['story_sha256']):
            raise ValueError('Pages ou Story incomplètes')
        reel = result.get('reel')
        if reel and digest(path.parent/'reel.mp4')!=reel['sha256']:
            raise ValueError('Reel altéré')
        if day.weekday()==2 and module=='ANECDOTE' and not reel:
            raise ValueError('Reel manquant')
        from .validation import qualifier_periode
        from media_integrite import atomic_bytes
        qualifier_periode(result,day)
        if reel and (path.parent/'montage.json').is_file():
            from reel_review import sous_titres
            reel['sous_titres']=sous_titres(load_json(path.parent/'montage.json'),path.parent)
        if not (path.parent/'protection.json').exists() or result.get('revision_protection')!=2:
            from protection_instagram import auditer
            from media_integrite import atomic_bytes
            files={digest(f):f for f in folder.glob('*.png') if not f.is_symlink()}
            caption=folder/'legende_instagram.txt'
            text=caption.read_text() if caption.is_file() else ''
            if module=='ACTUS':
                snapshot=path.parent/'edition.json'
                dated=path.parent/'actualites.json'
                plan=(load_json(dated) if dated.exists() else load_json(snapshot)['plan']
                      if snapshot.is_file() else load_json(ROOT/'sorties/actus_9e_art/plan.json'))
                if plan.get('date')==result['date']:text=plan['text']
            auditer(ROOT,result,[files[h] for h in hashes],text)
        if result!=load_json(path):
            atomic_bytes(path,json.dumps(result,ensure_ascii=False,indent=2).encode())
        review = any(result.get(k) for k in ('glissant','genres_incertains','periode_a_confirmer'))
        if reel and surlignage_incomplet(reel):
            review = True
        key = 'VALIDATION@'+day.isoformat()
        history = actions.get(key,{})
        if history.get('details')!=result:
            m.data.setdefault('historique_atelier',{}).setdefault(key,[]).append(history)
            actions[key] = dict(module=module,details=result,date=m.now.isoformat(),
                                etat='REVUE_REQUISE' if review else 'DOSSIER_VERIFIE',
                                tentatives=history.get('tentatives',0))
    from anecdotes_auto.reserve_privee import reprendre as restaurer_creations
    m.data['objectifs']['creations_restaurees']=dict(ids=restaurer_creations(m.now))
    inventory = reserve(m.now)
    m.data['objectifs']['PHOTOS'] = dict(inventory,manquants=max(0,10-inventory['prets']))
    m.data['objectifs']['DOCUMENTS'] = dict(manquants=max(0,30-inventory['autonomes']))
    coordonner(m,ROOT)
    m.save()
    print('REPRISE_PRIVEE',inventory)
