"""Contrat commun des carrousels. Aucun client réseau, aucune URL publique."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

from calendrier_editorial import parse_due, reserved_kind, slot_on, utc, validate_slot
from media_integrite import atomic_bytes, verify_pages
from protection_instagram import REFUS, prevol
from .validation import digest, load_json, qualifier_periode

PAGES = dict(BD=8, MANGA=8, ACTUS=6, ANECDOTE=5, COMICS_HEBDO=6)
CANAL = 'canal-simulation'
ORIGINE = 'https://medias.invalid/'


def sauver(path, value):
    atomic_bytes(path, json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode())


def identite(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def edition(root, dossier):
    """Figer les justificatifs datés avant que la prochaine édition remplace le plan."""
    root=Path(root).resolve()
    day=dt.date.fromisoformat(dossier['date'])
    kind=dossier.get('module','ANECDOTE')
    if kind!=(reserved_kind(day) or 'ANECDOTE') or dossier.get('diffusion') is not False:
        raise ValueError('CRENEAU_INCOMPATIBLE')
    if dossier.get('sujet')==REFUS or REFUS in dossier['dossier']:
        raise ValueError('REFUS_SPAM_DEFINITIF')
    folder=(root/dossier['dossier']).resolve()
    if not folder.is_relative_to(root):raise ValueError('CHEMIN_INVALIDE')
    out=root/'sorties/validation'/day.isoformat()
    snapshot=out/'edition.json'
    previous=load_json(snapshot) if snapshot.exists() else {}
    same=previous.get('pages')==dossier['empreintes']
    if kind=='ACTUS':
        dated=out/'actualites.json'
        plan=load_json(dated) if dated.exists() else (previous['plan'] if same else load_json(root/'sorties/actus_9e_art/plan.json'))
        if (plan.get('date')!=day.isoformat() or plan.get('folder')!=dossier['dossier']
                or parse_due(plan['due'])!=slot_on(day)):
            raise ValueError('ACTUS_EDITION_INCOHERENTE')
        if any(p.get('etat')=='SANS_VISUEL' for p in plan['preuves_images']):
            raise ValueError('ACTUS_MAQUETTE_PRIVEE')
        items=plan['sujets']
        urls=[item['url'] for item in items]
        if (len(items)!=5 or len(set(urls))!=5 or urls!=plan['urls']
                or [p['article'] for p in plan['preuves_images']]!=urls
                or len({p['sha256'] for p in plan['preuves_images']})!=5
                or any(not 1<=(day-dt.date.fromisoformat(i['date'])).days<=7 for i in items)):
            raise ValueError('ACTUS_SOURCES_OU_DATES')
        caption=plan['text']
        names=plan['names']
    else:
        caption=(folder/'legende_instagram.txt').read_text().strip()
        if kind=='ANECDOTE':
            names=sorted(p.name for p in folder.glob('*_anecdote.png'))
        else:
            manifest=load_json(folder/'post_manifest.json')
            if not (manifest.get('source_validated') is True and manifest.get('ready_to_stage') is True):
                raise ValueError('CLASSEMENT_NON_VALIDE')
            names=manifest['pages']
    if dossier.get('concordance')==1:
        from .concordance import verifier
        verifier(root,dossier,plan if kind=='ACTUS' else None)
    files=verify_pages(folder,names,count=PAGES[kind])
    hashes=[digest(f) for f in files]
    if hashes!=dossier['empreintes'] or len(set(hashes))!=PAGES[kind]:
        raise ValueError('PAGES_MODIFIEES')
    guard=load_json(out/'protection.json')['parent']
    from protection_instagram import normal,sha
    if (guard['empreinte']['medias']!=hashes or not caption.strip()
            or guard['empreinte']['texte']!=sha(normal(caption).encode())):
        raise ValueError('CONTROLE_PERIME')
    version=dict(date=day.isoformat(),module=kind,pages=hashes,legende=caption,
                 sujet=dossier.get('sujet'),diffusion=False)
    if kind=='ACTUS':version['plan']=plan
    if same and previous!=version:
        def stable(v):
            data={k:x for k,x in v.get('plan',{}).items() if k!='collecte'}
            # Ignorer le HTML variable uniquement après relecture du texte.
            if dossier.get('concordance')==1:
                data['sujets']=[{k:x for k,x in item.items() if k!='page_sha256'}
                                for item in data['sujets']]
            return {**v,'plan':data}
        if kind!='ACTUS' or stable(previous)!=stable(version):raise ValueError('EDITION_MODIFIEE')
    if previous!=version:sauver(snapshot,version)
    reasons=list(guard['alertes'])
    if kind=='ACTUS' and (not plan.get('collecte') or parse_due(plan['collecte']).date()!=day):
        reasons.append('ACTUS_A_RAFRAICHIR_LE_LUNDI')
    if kind=='ANECDOTE' and not corrobore(version['sujet']):
        reasons.append('CORROBORATION_INSUFFISANTE')
    if kind not in ('ACTUS','ANECDOTE'):
        qualifier_periode(dossier,day)
        if dossier['periode_a_confirmer']:reasons.append('PERIODE_'+dossier['controle_periode'])
        if kind=='MANGA' and dossier.get('genres_incertains')!=0:reasons.append('GENRE_INCERTAIN')
    return version,files,reasons


def contrat(version):
    """Format CreatePost commun aux épreuves. Les liens ne sont pas routables."""
    day=dt.date.fromisoformat(version['date'])
    kind=version['module']
    if (reserved_kind(day) or 'ANECDOTE')!=kind:raise ValueError('CRENEAU_RESERVE')
    if (len(version['pages'])!=PAGES[kind] or len(set(version['pages']))!=PAGES[kind]
            or not version['legende'].strip() or len(version['legende'])>2200):
        raise ValueError('CONTENU_INVALIDE')
    if version.get('sujet')==REFUS:raise ValueError('REFUS_SPAM_DEFINITIF')
    return dict(channelId=CANAL,text=version['legende'],dueAt=utc(slot_on(day)),
                mode='customScheduled',schedulingType='automatic',needsApproval=False,
                assets=[{'image':{'url':ORIGINE+h+'.png'}} for h in version['pages']],
                metadata={'instagram':{'type':'post','shouldShareToFeed':True}})


def memes_medias(expected,actual):
    if any('id' in a['image'] for a in expected):
        keys=[a['image']['id'] for a in expected]
        return (all(keys) and len(set(keys))==len(keys) and
                keys==[a['id'] for a in actual] and all(a['status']=='ready' for a in actual))
    return [x['source'] for x in actual]==[x['image']['url'] for x in expected]


def confirmer(payload, ident, posts, now, instagram=None):
    """Distinguer programmation, déclaration d'envoi et preuve indépendante de publication."""
    due=parse_due(payload['dueAt'])
    if not ident or not isinstance(posts,list) or not all(isinstance(p,dict) for p in posts):
        return 'INVERIFIABLE'
    matches=[p for p in posts if p.get('id')==ident]
    if not matches:return 'ECHEANCE_SANS_PREUVE' if now>=due else 'ABSENT_DE_LA_FILE'
    if len(matches)!=1:return 'AMBIGU'
    item=matches[0]
    if item.get('channelId')!=payload['channelId']:return 'DISCORDANCE'
    status=item.get('status')
    if status in ('failed','error','restricted','rejected'):
        from protection_instagram import classer
        return 'RESTRICTION' if status=='restricted' else classer(None,item.get('errorMessage') or item.get('error') or 'refus')
    try:
        if (parse_due(item['dueAt'])!=due or item['text']!=payload['text']
                or item['metadata']['type']!='post'
                or not memes_medias(payload['assets'],item['assets'])
                or not all(a['mimeType'].startswith('image/') for a in item['assets'])):
            return 'DISCORDANCE'
    except (ValueError,TypeError,KeyError,AttributeError):return 'INVERIFIABLE'
    if status=='scheduled':return 'RETARD' if due<=now else 'FILE_CONFIRMEE'
    if status!='sent' or now<due:return 'AMBIGU'
    if not instagram:return 'ENVOI_BUFFER_SEUL'
    if not isinstance(instagram,dict):return 'INVERIFIABLE'
    # Enregistrement normalisé issu d'une lecture indépendante du média Instagram.
    if not item.get('externalId') or instagram.get('id')!=item['externalId']:
        return 'INVERIFIABLE'
    try:
        if (instagram['channelId']!=payload['channelId'] or instagram['caption']!=payload['text']
                or instagram['media_type']!='CAROUSEL_ALBUM' or instagram['count']!=len(payload['assets'])
                or not due<=parse_due(instagram['timestamp'])<=now):
            return 'DISCORDANCE'
    except (KeyError,TypeError,ValueError,AttributeError):return 'INVERIFIABLE'
    return 'PUBLICATION_CONFIRMEE'


def superviser(memory, root, *, epreuves=False):
    """Un seul arbitrage par créneau. Aucun reçu simulé ne rejoint les reçus opérationnels."""
    import preparation_privee as prive
    from .controle import agenda
    if not prive.active() or root!=prive.ROOT:raise RuntimeError('Atelier isolé requis')
    report={}
    for kind,due,state,receipt in agenda(root,memory.now,past=2,future=8):
        if kind not in PAGES:continue
        day=due.date().isoformat()
        file=root/'sorties/validation'/day/'validation.json'
        row=report[day]=dict(module=kind,creneau=utc(due),etat=state,diffusion=False,renvoi=False)
        if state=='RECU_LOCAL':
            row['etat']='RECU_A_RECONCILIER'
            continue
        if memory.data.get('actions',{}).get('VALIDATION@'+day,{}).get('incident_reprise'):
            row['etat']='DOSSIER_A_REPARER'
            continue
        archive=memory.data.get('actions',{}).get('VALIDATION@'+day,{}).get('archive_bd')
        if kind=='BD' and archive:
            row.update(etat='ARCHIVE_DATEE',periode=archive.get('periode'),nouveau=False)
            continue
        if not file.exists():
            if state=='A_PREPARER' and (due-memory.now)<=dt.timedelta(days=1):
                row['etat']='DOSSIER_MANQUANT'
            continue
        try:
            dossier=load_json(file)
            if dossier['date']!=day:raise ValueError('DATE_INVALIDE')
            version,files,reasons=edition(root,dossier)
            payload=contrat(version)
            if state!='A_PREPARER':reasons.append(state)
            try:validate_slot(kind,due,now=memory.now)
            except ValueError:reasons.append('MARGE_DEPASSEE')
            row.update(edition=identite(version),pages=len(files),controle=reasons,
                       verrous=prevol(payload,now=memory.now)+['MEDIAS_PRIVES','TRANSPORT_DESACTIVE'])
            if state=='A_PREPARER':
                row['etat']='REVUE_REQUISE' if set(reasons)-{'TRANSPARENCE_A_VERIFIER'} else 'DOSSIER_CONTROLE'
                if epreuves and row['etat']=='DOSSIER_CONTROLE':
                    from .epreuve_livraison import simulation,native
                    record=file.parent/'epreuve_hors_ligne.json'
                    result=load_json(record) if record.exists() else {}
                    if result.get('edition')!=row['edition'] or not result.get('native') or result.get('simulation') is not True:
                        result=simulation(version,files)
                        result.update(native=native(version,files),edition=row['edition'],diffusion=False)
                        sauver(record,result)
                    row['epreuve_hors_ligne']=('VALIDE' if result.get('instagram')=='PUBLICATION_CONFIRMEE'
                         and result['native']['file']=='FILE_CONFIRMEE' and result['native']['instagram']=='PUBLICATION_CONFIRMEE'
                         and result.get('mutations_fictives')==1 else 'ECHEC')
        except (ValueError,KeyError,TypeError,OSError,RuntimeError,AttributeError) as error:
            row.update(etat='DOSSIER_INVERIFIABLE',incident=type(error).__name__)
            if isinstance(error,ValueError) and str(error).replace('_','').isalpha() and str(error).isupper():
                row['cause']=str(error)[:65]
                if row['cause']=='ACTUS_MAQUETTE_PRIVEE':
                    row['etat']='REVUE_REQUISE'
    # Une seule file dans l'ordre des créneaux, sans remplacer un Top manquant.
    memory.data['objectifs']['livraison']=report
    memory.save()
    return report


def rapprocher_intention(payload,registre,posts,now,instagram=None):
    """Relecture seule après perte du reçu ou arrêt du processus. Aucun renvoi."""
    if registre.get('empreinte')!=identite(payload):return 'REVISION_DIFFERENTE',None
    if not isinstance(posts,list):return 'FILE_INCOMPLETE',None
    due=parse_due(payload['dueAt'])
    candidates=[]
    for item in posts:
        if not isinstance(item,dict) or not item.get('channelId'):return 'INVERIFIABLE',None
        if item['channelId']!=payload['channelId']:continue
        try:
            if parse_due(item['dueAt'])==due:candidates.append(item)
        except (ValueError,TypeError,KeyError,AttributeError):return 'INVERIFIABLE',None
    if len(candidates)>1:return 'AMBIGU',None
    if not candidates:return ('ECHEANCE_SANS_PREUVE' if now>=due else 'ABSENT_DE_LA_FILE'),None
    ident=candidates[0].get('id')
    if not ident or registre.get('id',ident)!=ident:return 'DISCORDANCE',None
    outcome=confirmer(payload,ident,posts,now,instagram)
    if outcome not in ('FILE_CONFIRMEE','ENVOI_BUFFER_SEUL','PUBLICATION_CONFIRMEE','RETARD'):
        return outcome,None
    return outcome,ident


def corrobore(key):
    from anecdotes_auto.catalogue import bank,independent_proofs,curated_proofs
    from anecdotes_auto.run import editorial_eligible
    if not key or key==REFUS:return False
    return any(f['id']==key and editorial_eligible(f) and (independent_proofs(f) or curated_proofs(f))
               for f in bank())
