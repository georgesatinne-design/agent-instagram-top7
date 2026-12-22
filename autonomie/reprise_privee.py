"""Reconstituer la supervision des médias effectivement restaurés."""
import datetime as dt
import json
from reel_review import surlignage_incomplet
from .validation import ROOT, digest, load_json
from .controle import coordonner, reserve
from calendrier_editorial import reserved_kind
import preparation_privee as prive


def reprendre(m,*,depuis=None):
    if not prive.active():
        raise RuntimeError('Atelier privé requis')
    actions = m.data['actions']
    base=ROOT/'sorties/validation'
    paths=set(base.glob('*/validation.json'))
    for key,action in actions.items():
        if key.startswith('VALIDATION@') and action.get('etat') in ('DOSSIER_VERIFIE','REVUE_REQUISE'):
            paths.add(base/dt.date.fromisoformat(key.split('@')[1]).isoformat()/'validation.json')
    for path in sorted(paths):
        day = dt.date.fromisoformat(path.parent.name)
        if depuis and day<depuis:continue
        key = 'VALIDATION@'+day.isoformat()
        try:
            _dossier(m,path,day)
        except (ValueError,TypeError,KeyError,OSError,RuntimeError,AttributeError,IndexError) as error:
            previous=actions.get(key,{})
            cause=str(error)
            if not (cause.isupper() and cause.replace('_','').isalpha()):
                cause=type(error).__name__
            if not previous.get('incident_reprise'):
                if previous:m.data.setdefault('historique_atelier',{}).setdefault(key,[]).append(previous)
                actions[key]=dict(etat='ECHEC',module=reserved_kind(day) or 'ANECDOTE',
                                  tentatives=0,incident_reprise=cause[:64],date=m.now.isoformat())
            print('REPRISE_DOSSIER_INVALIDE',day.isoformat(),cause[:64],flush=True)
    from anecdotes_auto.reserve_privee import reprendre as restaurer_creations
    m.data['objectifs']['creations_restaurees']=dict(ids=restaurer_creations(m.now))
    inventory = reserve(m.now)
    m.data['objectifs']['PHOTOS'] = dict(inventory,manquants=max(0,10-inventory['prets']))
    m.data['objectifs']['DOCUMENTS'] = dict(manquants=max(0,30-inventory['autonomes']))
    coordonner(m,ROOT)
    m.save()
    print('REPRISE_PRIVEE',inventory)


def _dossier(m,path,day):
    actions=m.data['actions']
    result = load_json(path)
    module = result.get('module','ANECDOTE')
    # Un ancien dossier mensuel demeure archivé, sans devenir une anecdote à réparer.
    if module=='COMICS_MENSUEL' and result.get('date')==day.isoformat():
        actions.pop('VALIDATION@'+day.isoformat(),None)
        return
    folder = (ROOT/result['dossier']).resolve()
    if (result.get('diffusion') is not False or result['date']!=day.isoformat()
            or module!=(reserved_kind(day) or 'ANECDOTE') or not folder.is_relative_to(ROOT)):
        raise ValueError('Dossier incohérent')
    hashes = result['empreintes']
    story = result['story']
    from .livraison import PAGES
    files={digest(f):f for f in folder.glob('*.png') if not f.is_symlink()}
    if (not hashes or len(set(hashes))!=result['pages'] or len(hashes)!=PAGES[module]
            or not set(hashes).issubset(files) or story['parent_sha256']!=hashes[0]):
        raise ValueError('PAGES_INCOMPLETES')
    if result.get('concordance')==1:
        from .concordance import verifier
        plan=load_json(path.parent/'actualites.json') if module=='ACTUS' else None
        verifier(ROOT,result,plan)
    image=path.parent/'story.png'
    if image.is_symlink():raise ValueError('STORY_LIEN_INVALIDE')
    if not image.is_file() or digest(image)!=story['story_sha256']:
        from tempfile import TemporaryDirectory
        from .validation import story as regenerer
        from media_integrite import atomic_bytes
        # N'accepter que les mêmes octets que la version historiquement vérifiée.
        with TemporaryDirectory() as work:
            from pathlib import Path
            if regenerer(files[hashes[0]],Path(work))!=story:
                raise ValueError('STORY_DIVERGENTE')
            atomic_bytes(image,(Path(work)/'story.png').read_bytes())
        if digest(image)!=story['story_sha256']:raise ValueError('STORY_ALTEREE')
        actions['REPARATION_STORY@'+day.isoformat()]=dict(
            etat='RESTAUREE',date=m.now.isoformat(),methode='REGENERATION_PARENT_VERIFIE',
            empreinte=story['story_sha256'])
    reel = result.get('reel')
    if reel and digest(path.parent/'reel.mp4')!=reel['sha256']:
        raise ValueError('Reel altéré')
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
    review = any(result.get(k) for k in ('glissant','genres_incertains','periode_a_confirmer','droits_a_revoir'))
    if reel and surlignage_incomplet(reel):
        review = True
    key = 'VALIDATION@'+day.isoformat()
    history = actions.get(key,{})
    if history.get('details')!=result or history.get('incident_reprise'):
        m.data.setdefault('historique_atelier',{}).setdefault(key,[]).append(history)
        actions[key] = dict(module=module,details=result,date=m.now.isoformat(),
                            etat='REVUE_REQUISE' if review else 'DOSSIER_VERIFIE',
                            tentatives=history.get('tentatives',0))
