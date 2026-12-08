"""Actualités du lundi : création -> médias publics -> confirmation Buffer.
Une seule édition à la fois, pas de création à l'aveugle après interruption.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
from PIL import Image,ImageDraw
from anecdotes_auto.visuels import font,text_fit,NIGHT,CREAM,YELLOW,PURPLE
from anecdotes_auto.buffer import Buffer,CREATE,EDIT,is_anecdote_carousel,is_story,parse
from calendrier_editorial import next_weekly,parse_due,validate_slot
from illyadera_queue import free_capacity_for_priority,read_registry,save_registry,REGISTRY
from journal_publication import checkpoint
from controle_file import final_guard
from media_preflight import verify_public_assets
from media_integrite import verify_pages
from .collecte import collect

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'sorties'/'actus_9e_art'
STATE=ROOT/'actus_state'
PREFIX='📰 LES 5 ACTUS DU 9e ART'
def read(p,default=None):
    return json.loads(p.read_text(encoding='utf8')) if p.exists() else default
def write(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8');tmp.replace(p)
from .design_news import render, VERSION as DESIGN_VERSION
def caption(items,day):
    t=PREFIX+' — '+day.strftime('%d/%m/%Y')+'\n\n'
    for i,x in enumerate(items,1):t+=f"{i}. {x['title']}\n\n"
    from marketing_illyadera import cta,tags
    if len(t)+len(cta('ACTUS'))+len(tags('ACTUS'))+4<=2200:t+=cta('ACTUS')+'\n\n'
    t+=tags('ACTUS')
    if len(t)>2200:raise ValueError('Légende trop longue')
    return t
def prepare(repo,*,now=None,buffer=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    due=next_weekly('ACTUS',now);day=parse_due(due).date()
    if (day-parse_due(now).date()).days>4:
        write(OUT/'plan.json',{'skip':True,'etat':'HORS_FENETRE','date':day.isoformat()})
        print('ACTUS HORS_FENETRE : aucune collecte ni programmation')
        return
    receipt=STATE/(day.isoformat()+'.json');old=read(receipt,{})
    # Explicit, one-time editorial correction of the first issue only.
    revision=14 if day.isoformat()=='2026-11-30' else 1
    revising=old.get('etat')=='PROGRAMME' and old.get('revision',1)<revision
    if old.get('etat')=='PROGRAMME' and not revising:write(OUT/'plan.json',{'skip':True});return
    # A persisted intent is reused exactly, never recreated with new content.
    if old.get('etat')=='EN_COURS':
        write(OUT/'plan.json',old);return
    if old.get('etat')=='EXPIRE_INCERTAIN':
        write(OUT/'plan.json',{'skip':True,'etat':'EXPIRE_INCERTAIN','date':day.isoformat()});return
    # Une retouche purement graphique ne doit jamais relancer la collecte.
    # Réutiliser les six médias déjà confirmés et préserver les cinq sujets.
    if revising and old.get('revision')==13 and old.get('design_version')=='ACTUS_NEWS_V7' and DESIGN_VERSION=='ACTUS_NEWS_V8':
        from qualite_publication import check_news_plan
        from .design_news import BG
        check_news_plan(old)
        original=ROOT/old['folder']
        verify_pages(original,old['names'],count=6)
        digest=hashlib.sha256((old['folder']+'|'+DESIGN_VERSION).encode()).hexdigest()[:18]
        folder=ROOT/'public_media'/'actus_9e_art'/day.isoformat()/digest
        folder.mkdir(parents=True,exist_ok=True)
        for i,name in enumerate(old['names']):
            with Image.open(original/name) as src:
                im=src.convert('RGB')
            if i:
                # Exact ancien emplacement de SOURCE, hors du texte et du visuel.
                ImageDraw.Draw(im).rectangle((620,1130,1030,1225),fill=BG)
            im.save(folder/name,optimize=True)
        write(folder/'preuves_images.json',old['preuves_images'])
        plan={**old,'etat':'PRET','revision':revision,'design_version':DESIGN_VERSION,
              'folder':str(folder.relative_to(ROOT)),
              'base_url':f'https://raw.githubusercontent.com/{repo}/main/{folder.relative_to(ROOT).as_posix()}/',
              'previous':{k:old[k] for k in ('id_buffer','text','due')}}
        plan.pop('confirmation_utc',None)
        check_news_plan(plan)
        verify_pages(folder,plan['names'],count=6)
        write(OUT/'plan.json',plan)
        print('ACTUS_RETOUCHE_LOCALE',day.isoformat(),'6 pages, 5 visuels conservés')
        return
    used=[u for p in STATE.glob('*.json') if not (revising and p==receipt) for u in (read(p,{}) or {}).get('urls',[])]
    from .illustrations import resolve_all,resolve
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        import requests
        session=requests.Session()
        session.headers.update({'User-Agent':'Illyadera/1.0 (editorial image verification)'})
        cache={};seen=set()
        def eligible(item):
            if item['url'] not in cache:
                try:cache[item['url']]=resolve(item,Path(tmp),session,seen)
                except RuntimeError as exc:
                    print('ACTUS_IMAGE_REFUSEE',str(exc));cache[item['url']]=None
            if cache[item['url']] is not None:print('ACTUS_IMAGE_VALIDEE',item['title'],cache[item['url']][1]['notice'])
            return cache[item['url']] is not None
        try:
            items=collect(day,used=used,session=session,eligible=eligible)
        finally:write(OUT/'diagnostic_images.json',{'date':day.isoformat(),'candidats':[{'article':u,'etat':'VALIDE' if r else 'REFUSE','preuve':r[1] if r else None} for u,r in cache.items()]})
        illustrations,proofs=resolve_all(items,Path(tmp),session=session,resolved=cache,allow_text_only=False)
        text=caption(items,day)
        # La légende ne contient aucune source ni crédit. Si une licence
        # impose une attribution publique, choisir un autre visuel en amont.
        from image_policy import caption_free
        if not all(caption_free(p) for p in proofs):
            raise RuntimeError('Visuel incompatible avec une légende sans crédits')
        digest=hashlib.sha256(json.dumps({'items':items,'design':DESIGN_VERSION,'images':proofs},sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:18]
        folder=ROOT/'public_media'/'actus_9e_art'/day.isoformat()/digest
        names=render(items,folder,day,illustrations=illustrations,proofs=proofs)
        write(folder/'preuves_images.json',proofs)
        if any(p['licence']=='CC BY-SA 4.0' for p in proofs):
            (folder/'LICENCE-IMAGES.txt').write_text('Les adaptations des photographies CC BY-SA, dont les recadrages et le montage, sont disponibles sous CC BY-SA 4.0. Notices et auteurs dans preuves_images.json. https://creativecommons.org/licenses/by-sa/4.0/\n',encoding='utf8')
    plan={'date':day.isoformat(),'due':due,'etat':'PRET','text':text,'urls':[x['url'] for x in items],
          'folder':str(folder.relative_to(ROOT)),'names':names,'base_url':f'https://raw.githubusercontent.com/{repo}/main/{folder.relative_to(ROOT).as_posix()}/'}
    plan['revision']=revision
    plan['design_version']=DESIGN_VERSION
    plan['preuves_images']=proofs
    plan['sujets']=items
    plan['editorial_version']='ACTUS_EDITORIAL_V3'
    if revising:plan['previous']={k:old[k] for k in ('id_buffer','text','due')}
    write(OUT/'plan.json',plan)
def send(*,buffer=None,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    plan=read(OUT/'plan.json',{})
    if plan.get('skip'):
        print('ACTUS AUCUN_ENVOI',plan.get('etat','EDITION_DEJA_PROGRAMMEE'))
        return
    buffer=buffer or Buffer()
    if len(plan.get('preuves_images',[]))!=5 or any(not p.get('sha256') or not p.get('image_url') or p.get('etat')=='SANS_VISUEL' for p in plan['preuves_images']):
        raise RuntimeError('Publication incomplète interdite : cinq illustrations vérifiées requises')
    if len({p['sha256'] for p in plan['preuves_images']})!=5:raise RuntimeError('Illustrations répétées')
    from qualite_publication import check_news_plan
    check_news_plan(plan)
    due=validate_slot('ACTUS',plan['due'],now=now);date=plan['date']
    path=STATE/(date+'.json');prior=read(path,{})
    posts=buffer.list_scheduled()
    same=[p for p in posts if not is_story(p) and parse_due(p['dueAt']).date().isoformat()==date]
    exact=[p for p in same if p['text'].strip()==plan['text'].strip() and parse(p['dueAt'])==parse(due)]
    previous=plan.get('previous') or {}
    visual_only=bool(previous and previous.get('text','').strip()==plan['text'].strip())
    if len(exact)==1 and len(same)==1 and not visual_only and prior.get('etat') in ('EN_COURS','PROGRAMME') and (prior.get('mutation_id_confirme') or prior.get('id_buffer') or prior.get('mutation_id_attendu'))==exact[0]['id'] and (not previous or exact[0]['id']==previous.get('id_buffer')) and (exact[0].get('metadata') or {}).get('type')=='post' and exact[0].get('schedulingType')=='automatic':
        plan.update(etat='PROGRAMME',id_buffer=exact[0]['id']);write(path,plan);checkpoint(path)
        registry=read_registry();target=registry.get(date,{})
        if target.get('id_buffer')==exact[0]['id'] and target.get('etat')=='PROGRAMME':
            target['etat']='SUPPLANTE_PAR_ACTUS';save_registry(registry)
        print('POST_PROGRAMME ACTUS',date);return
    if prior.get('etat') in ('EN_COURS','EXPIRE_INCERTAIN'):
        from reprise_formats import recover_record
        change=recover_record('ACTUS',prior,posts,now)
        if change:
            prior.update(change);write(path,prior);checkpoint(path)
            if change['etat']=='PROGRAMME':
                registry=read_registry();target=registry.get(date,{})
                if target.get('id_buffer')==change['id_buffer'] and target.get('etat')=='PROGRAMME':
                    target['etat']='SUPPLANTE_PAR_ACTUS';save_registry(registry)
        print('ACTUS_REPRISE',prior['etat']);return
    assets=[{'image':{'url':plan['base_url']+n}} for n in plan['names']]
    verify_pages(ROOT/plan['folder'],plan['names'],count=6)
    verify_public_assets(assets)
    registry=read_registry()
    target=registry.get(date,{})
    owned=(len(same)==1 and is_anecdote_carousel(same[0]) and target.get('etat')=='PROGRAMME' and
           target.get('id_buffer')==same[0]['id'] and target.get('texte_public','').strip()==same[0]['text'].strip() and
           parse(target['due_at'])==parse(due))
    # A Monday anecdote can be replaced in place (no delete, no extra capacity).
    previous=plan.get('previous') or {}
    revision_owned=(len(same)==1 and prior.get('etat')=='PROGRAMME'
        and previous.get('id_buffer')==same[0]['id']==prior.get('id_buffer')
        and previous.get('text','').strip()==same[0]['text'].strip()==prior.get('text','').strip()
        and parse(previous['due'])==parse(due)) if previous else False
    if revision_owned and ((same[0].get('metadata') or {}).get('type')!='post' or same[0].get('schedulingType')!='automatic'):raise RuntimeError('Révision non automatique')
    if previous and not revision_owned:raise RuntimeError('Révision non identifiée : aucun envoi')
    if owned or revision_owned:
        identifier=same[0]['id']
        final_guard('ACTUS',due,api_key='',channel_id='',post=None,buffer=buffer,expected_id=identifier,now=now,expected_anecdote_text=target['texte_public'] if owned else None)
        if not any(p==same[0] for p in buffer.list_scheduled()):raise RuntimeError('Post modifié')
        query=EDIT;key='editPost';payload={'id':identifier}
    elif same or previous:raise RuntimeError('Créneau occupé ou publication à réviser absente : aucune création')
    else:
        free_capacity_for_priority(due,buffer=buffer,registry=registry,now=now,priority='ACTUS')
        final_guard('ACTUS',due,api_key='',channel_id='',post=None,buffer=buffer,now=now)
        query=CREATE;key='createPost';payload={'channelId':buffer.channel_id,'needsApproval':False}
    payload.update(text=plan['text'],assets=assets,schedulingType='automatic',mode='customScheduled',dueAt=due,
                   metadata={'instagram':{'type':'post','shouldShareToFeed':True}})
    from reprise_formats import begin_mutation
    begin_mutation(plan,payload.get('id'))
    plan['mutation_operation']=key
    if owned:
        plan['anecdote_remplacee']={k:target.get(k) for k in ('id_buffer','fact_id','revision','texte_public')}
    write(path,plan)
    # Persist intent in main before contacting Buffer.
    checkpoint(path)
    from buffer_confirmation import confirmed_post
    post=confirmed_post(buffer.call(query,{'input':payload}).get(key),due,
                        expected_id=payload.get('id'))
    plan['mutation_id_confirme']=post['id'];write(path,plan);checkpoint(path)
    live=[p for p in buffer.list_scheduled() if not is_story(p) and parse_due(p['dueAt']).date().isoformat()==date]
    if (previous and post['id']!=previous['id_buffer']):raise RuntimeError('Identifiant de révision modifié')
    if len(live)!=1 or parse(live[0]['dueAt'])!=parse(due) or live[0]['id']!=post['id'] or live[0]['text'].strip()!=plan['text'].strip() or live[0].get('status')!='scheduled' or live[0].get('schedulingType')!='automatic' or (live[0].get('metadata') or {}).get('type')!='post':raise RuntimeError('Relecture Buffer non confirmée')
    plan.update(etat='PROGRAMME',id_buffer=post['id'],confirmation_utc=dt.datetime.now(dt.timezone.utc).isoformat());write(path,plan);checkpoint(path)
    if owned:
        target['etat']='SUPPLANTE_PAR_ACTUS';save_registry(registry)
    print('POST_PROGRAMME ACTUS',date,'6 pages, relecture Buffer confirmée, revision',plan.get('revision',1))
def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','send']);a=p.parse_args()
    if a.action=='prepare':prepare(os.environ['GITHUB_REPOSITORY'])
    else:send()
if __name__=='__main__':main()
