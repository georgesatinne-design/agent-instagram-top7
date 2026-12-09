"""Une story Instagram par jour à 20 h Paris, promotion du post réel.
Aucune création sans publication principale identifiée par reçu + API Buffer.
Aucun changement de date, aucune suppression de post principal.
"""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
from pathlib import Path
from PIL import Image,ImageOps
from anecdotes_auto.buffer import Buffer,CREATE,EDIT,is_story,is_automatic,parse

from audit_buffer import category
from calendrier_editorial import aware,PARIS,utc,slot_on,story_slot,validate_slot,STORY_MARGIN,STORY_CONFIRMATION_MARGIN
from media_preflight import verify_public_assets,STORY_SIZE
from media_integrite import verify_png

ROOT=Path(__file__).resolve().parent
STATE=ROOT/'stories_state'
PLAN=ROOT/'sorties'/'stories_illyadera'/'plan.json'
PUBLIC=ROOT/'public_media'/'stories_illyadera'
PREFIX='📲 STORY ILLYADERA'
# Query the exact day including the published feed; status 'sent' and automatic
# distinguishes actually published content from reminders.
QUERY="""query StoryDay($organizationId: OrganizationId!, $channelId: ChannelId!, $start: DateTime!, $end: DateTime!) {
 posts(first: 80,input:{organizationId:$organizationId,filter:{channelIds:[$channelId],status:[scheduled,sent,error,sending],dueAt:{start:$start,end:$end}}}) {
 pageInfo {hasNextPage} edges {node {id text dueAt status channelId schedulingType metadata {... on InstagramPostMetadata {type}}}}
 }
}"""
def read(p,default=None):
    return json.loads(p.read_text(encoding='utf8')) if p.is_file() else default
def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_suffix('.tmp');t.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf8');t.replace(p)
from journal_publication import checkpoint
def today_posts(buffer,day):
    start=dt.datetime.combine(day,dt.time.min,tzinfo=PARIS)
    result=buffer.call(QUERY,{'organizationId':buffer.organization(),'channelId':buffer.channel_id,'start':utc(start),'end':utc(start+dt.timedelta(days=1))}).get('posts')
    if not isinstance(result,dict) or not isinstance(result.get('edges'),list) or (result.get('pageInfo') or {}).get('hasNextPage') is not False:raise RuntimeError('Lecture du jour incomplète')
    out=[];seen=set()
    for edge in result['edges']:
        p=(edge or {}).get('node') or {}
        if (not p.get('id') or p['id'] in seen or p.get('channelId')!=buffer.channel_id
                or not p.get('dueAt') or not isinstance(p.get('text'),str)
                or p.get('status') not in ('scheduled','sent','error','sending')):
            raise RuntimeError('Lecture du jour incohérente')
        seen.add(p['id'])
        local=parse(p['dueAt']).astimezone(PARIS).date()
        if local==day:out.append({**p,'metadata':p.get('metadata'),'schedulingType':p.get('schedulingType')})
        elif local!=day+dt.timedelta(days=1) or parse(p['dueAt'])!=start+dt.timedelta(days=1):raise RuntimeError('Publication hors intervalle')
    return out
def source_record(post,day):
    k=category(post.get('text',''));d=day.isoformat();pid=post['id']
    if k=='ANECDOTE':
        r=(read(ROOT/'anecdotes_state'/'programmes.json',{}) or {}).get(d,{})
        if r.get('etat')!='PROGRAMME' or r.get('id_buffer')!=pid or r.get('texte_public','').strip()!=post['text'].strip():return None
        return r['dossier'],r['images'][0]
    if k=='ACTUS':
        r=read(ROOT/'actus_state'/(d+'.json'),{}) or {}
        if r.get('etat')!='PROGRAMME' or r.get('id_buffer')!=pid or r.get('text','').strip()!=post['text'].strip():return None
        return r['folder'],r['names'][0]
    roots={'BD':'buffer_receipts','MANGA':'manga_buffer_receipts','COMICS_HEBDO':'comics_buffer_receipts','COMICS_MENSUEL':'comics_buffer_receipts'}
    if k not in roots:return None
    for file in (ROOT/roots[k]).glob('*.json'):
        r=read(file,{})
        if r.get('statut')!='POST_PROGRAMME' or r.get('id_buffer')!=pid or not r.get('date_programmee_utc') or parse(r['date_programmee_utc'])!=parse(post['dueAt']):continue
        folder=ROOT/'public_media'/r['edition']
        if k=='BD':choices=[folder/'BD']
        elif k=='MANGA':
            version=r.get('version_contenu')
            if version is None:choices=[folder/'MANGA']
            elif version in ('manga_sans_sources_v1','manga_sans_sources_v2','manga_sans_sources_v3'):
                choices=[folder/version.replace('manga_','MANGA_',1)]
            else:return None
        else:choices=sorted(folder.glob('COMICS_*'))
        # If multiple revisions cannot be resolved, use the actual caption
        # without copying an unverified old visual.
        if len(choices)!=1:return ('','')
        recaps=sorted(choices[0].glob('*recap*.png'))
        images=recaps or sorted(choices[0].glob('*.png'))
        if not images:return ('','')
        return choices[0].relative_to(ROOT).as_posix(),images[-1 if recaps else 0].name
    return None
def select(posts,day,now):
    main=[p for p in posts if not is_story(p) and category(p.get('text',''))!='AUTRE' and parse(p['dueAt']).astimezone(PARIS)==slot_on(day)]
    if len(main)!=1:return None
    p=main[0]
    if now>=slot_on(day)+dt.timedelta(minutes=STORY_CONFIRMATION_MARGIN):
        if p.get('status')!='sent' or p.get('schedulingType')!='automatic':return None
    elif p.get('status') not in ('scheduled','sent') or not is_automatic(p):return None
    r=source_record(p,day)
    return (p,r) if r is not None else None
def title(post):
    k=category(post['text'])
    if k=='ANECDOTE':
        lines=[x.strip() for x in post['text'].splitlines() if x.strip()]
        return ('ANECDOTE DU 9e ART',lines[1] if len(lines)>1 else 'Le savais-tu ?')
    if k=='ACTUS':return ('LES 5 ACTUS DU 9e ART','Cinq informations à découvrir')
    return ({'BD':'TOP 7 BD','MANGA':'TOP 7 MANGA','COMICS_HEBDO':'TOP 5 COMICS','COMICS_MENSUEL':'TOP 7 COMICS'}[k],'Les meilleures ventes')
def original_media(source):
    # Source verified; adaptation only scales and centres the original.
    if not source[0] or not source[1]:raise RuntimeError('Visuel original non identifié')
    src=(ROOT/source[0]/source[1]).resolve()
    if not src.is_relative_to((ROOT/'public_media').resolve()):raise ValueError('Média hors dépôt')
    with Image.open(src) as img:
        if img.format not in ('PNG','JPEG') or not 0.75<=img.width/img.height<=1.91:
            raise ValueError('Format original incompatible')
    if src.stat().st_size>8_000_000:raise ValueError('Original trop volumineux')
    return src
STORY_VERSION='CONTAIN_SAFE_V3'
def safe_canvas(image):
    # 80px minimum lateral margin and 200px vertical safety zone.
    # Never crop, stretch, add text or upscale.
    original=image.convert('RGB')
    scale=min(1,920/original.width,1520/original.height)
    size=(max(1,int(original.width*scale)),max(1,int(original.height*scale)))
    original=original.resize(size,Image.Resampling.LANCZOS) if size!=original.size else original
    canvas=Image.new('RGB',(1080,1920),'#181818')
    canvas.paste(original,((1080-size[0])//2,(1920-size[1])//2))
    return canvas
def adapted_media(source,day,digest):
    src=original_media(source)
    dest=PUBLIC/day.isoformat()/digest/'story.png'
    dest.parent.mkdir(parents=True,exist_ok=True)
    with Image.open(src) as im:canvas=safe_canvas(ImageOps.exif_transpose(im))
    canvas.save(dest,optimize=True)
    return dest
def revision_for(post,source):
    src=original_media(source)
    return hashlib.sha256((STORY_VERSION+'|'+post['id']+'|'+post['text']+'|'+str(source)).encode()+src.read_bytes()).hexdigest()[:18]
def principal_failed(posts,record,day,now):
    """Annulation seulement après preuve d'absence ou d'erreur, pas de simple doute."""
    identity=record.get('id_post_principal')
    if record.get('etat')!='PROGRAMME' or not identity or now<slot_on(day)+dt.timedelta(minutes=STORY_CONFIRMATION_MARGIN):
        return False
    matches=[p for p in posts if p.get('id')==identity]
    if len(matches)>1:return False
    if not matches:
        # A replacement or unexpected main post makes the situation ambiguous.
        return not any(not is_story(p) and parse(p['dueAt']).astimezone(PARIS)==slot_on(day) for p in posts)
    return not is_story(matches[0]) and matches[0].get('status')=='error'

def prepare(repo,*,buffer=None,now=None):
    now=aware(now);day=now.date();due=utc(story_slot(day))
    if parse(due)<=now+dt.timedelta(minutes=STORY_MARGIN):write(PLAN,{'skip':'créneau trop proche'});return
    buffer=buffer or Buffer();posts=today_posts(buffer,day);candidate=select(posts,day,now)
    rec=read(STATE/(day.isoformat()+'.json'),{}) or {}
    if not candidate:
        write(PLAN,{'skip':'aucun post principal confirmé','date':day.isoformat(),'cancel':principal_failed(posts,rec,day,now)});return
    post,source=candidate
    digest=revision_for(post,source)
    if rec.get('etat')=='PROGRAMME' and rec.get('revision')==digest:
        if any(is_story(p) and p['id']==rec.get('id_buffer') and p['status']=='scheduled' and parse(p['dueAt'])==parse(due) for p in posts):
            write(PLAN,{'skip':'story déjà confirmée'});print('STORY_DEJA_PROGRAMMEE',day);return
        if any(p['id']==rec.get('id_buffer') and p['status']=='sent' for p in posts):
            write(PLAN,{'skip':'story déjà publiée'});return
        raise RuntimeError('Story antérieure absente : pas de doublon')
    if rec.get('etat')=='EN_COURS':
        from reprise_formats import recover_record
        change=recover_record('STORY',rec,posts,now)
        if change:
            rec.update(change);path=STATE/(day.isoformat()+'.json');write(path,rec);checkpoint(path)
            write(PLAN,{'skip':'story réconciliée'});return
        write(PLAN,{'skip':'confirmation story différée'});return
    if rec.get('etat') in ('ANNULATION_EN_COURS','EXPIRE_INCERTAIN'):
        write(PLAN,{'skip':'story incertaine : aucun doublon'});return
    dest=adapted_media(source,day,digest)
    text=PREFIX+' — '+day.isoformat()+' — '+title(post)[0]+' — image entière'
    plan={'date':day.isoformat(),'due':due,'etat':'PRET','id_post_principal':post['id'],'revision':digest,'text':text,
          'file':dest.relative_to(ROOT).as_posix(),'url':f'https://raw.githubusercontent.com/{repo}/main/{dest.relative_to(ROOT).as_posix()}'}
    if rec.get('etat')=='PROGRAMME':
        live=[p for p in posts if is_story(p) and p['id']==rec.get('id_buffer') and p['status']=='scheduled']
        if live:plan['previous']={k:rec[k] for k in ('id_buffer','text','due')}
        elif any(is_story(p) for p in posts):raise RuntimeError('Autre story déjà présente')
    write(PLAN,plan)
def send(*,buffer=None,now=None):
    now=aware(now);plan=read(PLAN,{})
    if plan.get('skip'):
        if plan.get('cancel') and plan.get('date')==now.date().isoformat():
            path=STATE/(plan['date']+'.json');r=read(path,{})
            buffer=buffer or Buffer()
            if principal_failed(today_posts(buffer,now.date()),r,now.date(),now):
                q=buffer.list_scheduled()
                matching=[p for p in q if is_story(p) and is_automatic(p) and p['id']==r.get('id_buffer') and parse(p['dueAt'])==parse(r['due']) and p['text'] in ('',r['text'])]
                if len(matching)==1 and parse(r['due'])>now+dt.timedelta(minutes=STORY_MARGIN):
                    if buffer.list_scheduled()!=q:raise RuntimeError('File modifiée avant annulation story')
                    r['etat']='ANNULATION_EN_COURS';write(path,r);checkpoint(path)
                    buffer.delete_own(matching[0]['id']);r['etat']='ANNULE_POST_PRINCIPAL_NON_CONFIRME';write(path,r);checkpoint(path)
        print('STORY_SKIP',plan['skip']);return
    buffer=buffer or Buffer()
    day=dt.date.fromisoformat(plan['date']);due=plan['due'];path=STATE/(plan['date']+'.json')
    if day!=now.date() or parse(due)<=now+dt.timedelta(minutes=STORY_MARGIN):raise RuntimeError('Créneau story expiré')
    validate_slot('STORY',due,now=now)
    current=today_posts(buffer,day);candidate=select(current,day,now)
    if not candidate or candidate[0]['id']!=plan['id_post_principal']:raise RuntimeError('Post principal modifié')
    post,source=candidate
    revision=revision_for(post,source)
    if revision!=plan['revision']:raise RuntimeError('Contenu principal modifié')
    prior=read(path,{}) or {};queue=buffer.list_scheduled()
    stories=[p for p in queue if is_story(p) and parse(p['dueAt']).astimezone(PARIS).date()==day]
    # Real story metadata is mandatory; no duplicates even if text is stripped.
    if prior.get('etat') in ('EN_COURS','ANNULATION_EN_COURS','EXPIRE_INCERTAIN'):
        from reprise_formats import recover_record
        change=recover_record('STORY',prior,queue,now)
        if change:
            prior.update(change);write(path,prior);checkpoint(path)
        print('STORY_REPRISE',prior['etat']);return
    assets=[{'image':{'url':plan['url']}}]
    src=PUBLIC/day.isoformat()/revision/'story.png'
    if src.relative_to(ROOT).as_posix()!=plan['file']:raise RuntimeError('Visuel source modifié')
    verify_png(src.parent,src.name,size=(1080,1920))
    verify_public_assets(assets,size=STORY_SIZE)
    previous=plan.get('previous')
    if previous:
        owned=[p for p in stories if is_automatic(p) and p['id']==previous['id_buffer'] and parse(p['dueAt'])==parse(previous['due']) and p['text'] in ('',previous['text'])]
        if len(stories)!=1 or len(owned)!=1:raise RuntimeError('Story à modifier non identifiée')
        payload={'id':owned[0]['id']};query=EDIT;key='editPost'
    else:
        if stories:raise RuntimeError('Une story existe déjà aujourd’hui')
        if len(queue)>=10:print('STORY_SKIP plafond gratuit, réessai après le post');return
        payload={'channelId':buffer.channel_id,'needsApproval':False};query=CREATE;key='createPost'
    payload.update(text=plan['text'],assets=assets,mode='customScheduled',dueAt=due,schedulingType='automatic',metadata={'instagram':{'type':'story','shouldShareToFeed':False}})
    if buffer.list_scheduled()!=queue:raise RuntimeError('File modifiée pendant le contrôle')
    from reprise_formats import begin_mutation
    begin_mutation(plan,payload.get('id'));write(path,plan);checkpoint(path)
    from buffer_confirmation import confirmed_post
    saved=confirmed_post(buffer.call(query,{'input':payload}).get(key),due,
                         expected_id=payload.get('id'))
    plan['mutation_id_confirme']=saved['id'];write(path,plan);checkpoint(path)
    live=[p for p in buffer.list_scheduled() if p['id']==saved['id'] and is_story(p) and is_automatic(p) and parse(p['dueAt'])==parse(due)]
    if len(live)!=1 or live[0]['text'] not in ('',plan['text']):raise RuntimeError('Story non confirmée par relecture Buffer')
    plan.update(etat='PROGRAMME',id_buffer=saved['id'],confirmation_utc=dt.datetime.now(dt.timezone.utc).isoformat());write(path,plan);checkpoint(path)
    print('STORY_PROGRAMMEE',day,'20h Paris','original',plan['file'],'type story vérifié dans Buffer')
def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','send']);a=p.parse_args()
    if a.action=='prepare':prepare(os.environ['GITHUB_REPOSITORY'])
    else:send()
if __name__=='__main__':main()
