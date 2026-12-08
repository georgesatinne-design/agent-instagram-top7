"""Réconciliation automatique, lecture seule côté Buffer.

Les éditions confirmées exactement reconstruisent un reçu. Une édition non
confirmable après son échéance est classée sans renvoi : les éditions suivantes
continuent et l'agent anecdotes peut occuper les créneaux libres.
"""
import datetime as dt
import json
from pathlib import Path
from collections import Counter
from calendrier_editorial import parse_due,validate_slot
from historique_editions import edition_key
from intentions_tops import fingerprint
from journal_publication import reconcile_intents,reconcile_anecdotes
from audit_buffer import category,report
from anecdotes_auto.buffer import is_story

def read_json(path):
    return json.loads(path.read_text(encoding='utf8')) if path.is_file() else {}

def save_json(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    tmp.replace(path)

def reconcile_tops(intents,posts,*,root,now):
    root=Path(root);counts=Counter()
    if not isinstance(intents,dict):raise ValueError('Journal Tops illisible')
    # Les intentions concurrentes de même catégorie, créneau et légende
    # ne permettent pas d'attribuer un même post à deux éditions.
    claims=Counter()
    for edition,intent in intents.items():
        try:
            kind,_=edition_key(edition)
            if intent.get('etat')!='EXPIRE_INCERTAIN':
                claims[(kind,parse_due(intent['due_at']),intent['empreinte_texte'])]+=1
        except (KeyError,ValueError,TypeError,AttributeError):continue
    for edition,intent in intents.items():
        try:
            kind,_=edition_key(edition)
            if not isinstance(intent,dict):raise ValueError('Intention illisible')
            if intent.get('etat')=='EXPIRE_INCERTAIN':continue
            due=parse_due(intent['due_at'])
            digest=intent['empreinte_texte']
            if not isinstance(digest,str) or len(digest)!=64 or any(ch not in '0123456789abcdef' for ch in digest):raise ValueError('Empreinte invalide')
            if intent.get('edition',edition)!=edition:raise ValueError('Edition incohérente')
        except (KeyError,ValueError,TypeError,AttributeError):
            counts['intentions_invalides']+=1;continue
        if intent.get('etat')=='EXPIRE_INCERTAIN':continue
        receipt_dir={'BD':'buffer_receipts','MANGA':'manga_buffer_receipts',
                      'COMICS_HEBDO':'comics_buffer_receipts','COMICS_MENSUEL':'comics_buffer_receipts'}[kind]
        path=root/receipt_dir/(edition+'.json')
        try:
            prior=read_json(path)
            if not isinstance(prior,dict) or prior.get('edition',edition)!=edition:raise ValueError('Reçu incohérent')
        except (ValueError,TypeError):
            counts['recus_invalides']+=1;continue
        if prior.get('statut')=='POST_PROGRAMME':
            # Existing authoritative receipt is never rewritten.
            counts['recu_existant']+=1;continue
        if claims[(kind,due,digest)]!=1:
            counts['ambigus']+=1;continue
        matches=[p for p in posts if p.get('id') and p.get('status')=='scheduled' and not is_story(p) and ('metadata' not in p or (p.get('metadata') or {}).get('type')=='post')
                 and ('schedulingType' not in p or p['schedulingType']=='automatic') and category(p.get('text',''))==kind
                 and parse_due(p['dueAt'])==due and fingerprint(p['text'])==intent.get('empreinte_texte')
                 and (not intent.get('id_buffer') or p.get('id')==intent['id_buffer'])]
        if len(matches)==1:
            p=matches[0]
            try:
                validate_slot(kind,p['dueAt'],now=now,check_margin=False)
                meta=intent.get('recu') or {}
                if not isinstance(meta,dict):raise ValueError('Métadonnées invalides')
            except (ValueError,TypeError,KeyError,RuntimeError):
                counts['intentions_invalides']+=1;continue
            rec={'statut':'POST_PROGRAMME','publication':'QUEUE_BUFFER','action':'RECU_RECONSTRUIT_AUTO',
                 'edition':edition,'id_buffer':p['id'],'status_buffer':'scheduled',
                 'date_programmee_utc':p['dueAt'],'pages':6 if kind=='COMICS_HEBDO' else 8}
            if kind=='BD':
                if meta.get('empreinte_classement'):rec['empreinte_classement']=meta['empreinte_classement']
            elif kind=='MANGA':
                rec['version_contenu']=meta.get('version_contenu','manga_sans_sources_v1')
            else:
                rec.update(cadence=kind.removeprefix('COMICS_'),
                           version_contenu=meta.get('version_contenu','comics_top5_top7_2026_v1'),
                           texte_public=p['text'])
            save_json(path,rec)
            intent.update(etat='CONFIRME',id_buffer=p['id'])
            counts['reconstitues']+=1
        elif len(matches)>1:counts['ambigus']+=1
        elif due<=now:
            intent['etat']='EXPIRE_INCERTAIN'
            counts['expires_sans_renvoi']+=1
        else:counts['en_attente']+=1
    return dict(counts)

def run(*,root=Path('.'),buffer=None,now=None):
    from anecdotes_auto.buffer import Buffer
    root=Path(root);now=now or dt.datetime.now(dt.timezone.utc)
    buffer=buffer if buffer is not None else Buffer()
    from buffer_budget import BufferCooldown
    try:posts=buffer.list_scheduled()
    except BufferCooldown as exc:
        path=root/'marketing_state'/'coherence_buffer.json'
        try:
            previous=read_json(path)
            last=(previous.get('derniere_lecture_confirmee_utc') if previous.get('etat')=='DIFFERE_QUOTA_BUFFER' else previous.get('date_utc'))
        except (OSError,ValueError,TypeError,AttributeError):last=None
        from qualite_illyadera import quality_snapshot,repair_advice
        quality=quality_snapshot(root)
        result={'etat':'DIFFERE_QUOTA_BUFFER','date_utc':now.isoformat(),
                'derniere_lecture_confirmee_utc':last,'raison':str(exc),
                'coherence':{'etat':'LECTURE_NON_EFFECTUEE'},
                'diffusion':{'etat':'ACCES_NON_CONFIRME','alertes':None},
                'qualite_editoriale':quality,'corrections_documentaires':repair_advice(quality)}
        save_json(path,result)
        return result
    # Validate all dates and queue shape before touching any state.
    result=report(posts)
    result['etat']='LECTURE_EFFECTUEE'
    path=root/'anecdotes_state'/'intentions_tops.json'
    intents=read_json(path)
    old=json.dumps(intents,sort_keys=True)
    result['reconciliation_tops']=reconcile_tops(intents,posts,root=root,now=now)
    if json.dumps(intents,sort_keys=True)!=old:save_json(path,intents)
    registry_path=root/'anecdotes_state'/'programmes.json'
    registry=read_json(registry_path)
    repaired=reconcile_intents(registry,posts,now)
    recovered=reconcile_anecdotes(registry,posts,now)
    if repaired or recovered:save_json(registry_path,registry)
    result['reconciliation_liberations']=len(repaired)
    result['reconciliation_anecdotes']=len(recovered)
    result['anecdotes_envoi_incertain']=sum(bool(r.get('intention_envoi')) for r in registry.values() if isinstance(r,dict))
    from reprise_formats import reconcile_formats,reconcile_actus_registry
    from reels_illyadera import video_sources
    result['reconciliation_formats']=reconcile_formats(root,posts,now,video_sources=lambda pid:video_sources(buffer,pid),read=read_json,write=save_json)
    superseded=reconcile_actus_registry(registry,root,posts,read=read_json)
    if superseded:save_json(registry_path,registry)
    result['anecdotes_supplantees_reconciliees']=len(superseded)
    from audit_coherence import audit_receipts
    result['coherence']=audit_receipts(root,posts,now)
    from qualite_illyadera import quality_snapshot,repair_advice
    result['qualite_editoriale']=quality_snapshot(root)
    result['corrections_documentaires']=repair_advice(result['qualite_editoriale'])
    # Independent history read: a failure must not invalidate a successful
    # queue reconciliation or be presented as evidence of delivery.
    from publication_delivery import audit as audit_delivery
    try:result['diffusion']=audit_delivery(root,buffer,now)
    except Exception as exc:
        result['diffusion']={'etat':'ACCES_NON_CONFIRME','raison':type(exc).__name__,'alertes':None}
    result['date_utc']=now.isoformat()
    save_json(root/'marketing_state'/'coherence_buffer.json',result)
    return result

def main():
    try:result=run()
    except Exception as exc:
        from buffer_budget import BufferCooldown
        if isinstance(exc,BufferCooldown):print('Réconciliation différée : '+str(exc))
        else:print('Réconciliation non effectuée : '+type(exc).__name__)
        raise SystemExit(1) from None
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
