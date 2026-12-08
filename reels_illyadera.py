"""Convertit une anecdote du mercredi en Réel, sans créer ni supprimer de post.
Voix française locale, images déjà validées, sous-titres intégrés, MP4 public
immuable. Si une étape échoue, le carrousel demeure le repli éditorial.
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, math, os, re, subprocess, tempfile, textwrap, time, wave
from pathlib import Path
import requests
from PIL import Image,ImageDraw,ImageOps
from anecdotes_auto.buffer import Buffer,EDIT,is_story,is_anecdote,parse
from anecdotes_auto.catalogue import bank,fingerprint
from anecdotes_auto.storytelling import story
from anecdotes_auto.run import editorial_eligible
from anecdotes_auto.visuels import font,text_fit,NIGHT,CREAM,YELLOW
from calendrier_editorial import aware,slot_on,PARIS,next_reel_day,validate_slot,REEL_DAY
from stories_illyadera import read,write,checkpoint
ROOT=Path(__file__).resolve().parent
REG=ROOT/'anecdotes_state'/'programmes.json'
STATE=ROOT/'reels_state'
PUBLIC=ROOT/'public_media'/'reels_illyadera'
PLAN=ROOT/'sorties'/'reels_illyadera'/'plan.json'
VERSION='REEL_FR_MOTION_STUDIO_V9_1'
VOICE_MODEL='fr_FR-siwis-medium'
MODEL_REVISION='49a0d23f04e055f1766e5ad15ea2d121a90fa17a'
VOICE_PATH=Path(os.environ.get('ILLYADERA_VOICE_MODEL','/tmp/illyadera-voice/fr_FR-siwis-medium.onnx'))
def run(*args):
    return subprocess.run([str(x) for x in args],check=True,capture_output=True,timeout=120).stdout
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def kind(p):return (p.get('metadata') or {}).get('type')
def next_wednesday(now):
    return next_reel_day(now)
def exact_post(posts,record,day):
    due=slot_on(day)
    same=[p for p in posts if not is_story(p) and parse(p['dueAt']).astimezone(PARIS).date()==day]
    if len(same)!=1:return None
    p=same[0]
    if (p.get('id')!=record.get('id_buffer') or p.get('text','').strip()!=record.get('texte_public','').strip()
        or parse(p['dueAt'])!=parse(record['due_at']) or parse(p['dueAt']).astimezone(PARIS)!=due
        or not is_anecdote(p) or p.get('status')!='scheduled' or kind(p) not in ('post','reel','reels')
        or ('schedulingType' in p and p['schedulingType']!='automatic')):
        return None
    return p
def source_files(record):
    folder=(ROOT/record['dossier']).resolve()
    if not folder.is_relative_to((ROOT/'public_media'/'anecdotes_bd').resolve()):raise ValueError('Dossier non autorisé')
    names=record.get('images') or []
    if len(names)!=5 or len(set(names))!=5:raise ValueError('Cinq pages originales requises')
    files=[]
    for name in names:
        p=(folder/name).resolve()
        if p.parent!=folder:raise ValueError('Chemin interdit')
        with Image.open(p) as im:
            if im.format!='PNG' or im.size!=(1080,1350):raise ValueError('Page source invalide')
        files.append(p)
    return files
def chunks(text):
    # Split on complete thoughts, not arbitrary line length. Preserve punctuation.
    text=re.sub(r'\s+',' ',text).strip()
    phrases=re.split(r'(?<=[.!?;:])\s+',text)
    result=[]
    for phrase in phrases:
        if len(phrase)<=125:result.append(phrase);continue
        clauses=re.split(r'(?<=,)\s+',phrase)
        group=''
        for clause in clauses:
            if group and len(group+' '+clause)>125:
                result.extend(textwrap.wrap(group,width=125,break_long_words=False,break_on_hyphens=False));group=clause
            else:group=(group+' '+clause).strip()
        if group:result.extend(textwrap.wrap(group,width=125,break_long_words=False,break_on_hyphens=False))
    return [x for x in result if x]
# Spoken forms do not alter the actual facts or displayed subtitles.
PRONUNCIATION={'Krazy Kat':'Krézi Kat','Ignatz':'Ignats','George Herriman':'Djordj Hèrimane','Offisa Pup':'Offissa Peup'}
def spoken(text):
    for original,pronunciation in PRONUNCIATION.items():text=re.sub(re.escape(original),pronunciation,text,flags=re.I)
    return text
def load_voice():
    from piper import PiperVoice
    if not VOICE_PATH.is_file() or not VOICE_PATH.with_suffix('.onnx.json').is_file():
        raise RuntimeError('Modèle neuronal absent; aucun recours à la voix robotique')
    return PiperVoice.load(str(VOICE_PATH),use_cuda=False)
def synthesize(voice,text,dest,*,scene=0):
    from piper import SynthesisConfig
    from reel_editorial import speech_settings
    with wave.open(str(dest),'wb') as f:
        voice.synthesize_wav(spoken(text),f,syn_config=SynthesisConfig(**speech_settings(text,scene)))
    with wave.open(str(dest),'rb') as f:
        rate=f.getframerate();n=f.getnframes();raw=f.readframes(n)
        if f.getsampwidth()!=2 or rate<16000 or n/rate<.45:raise RuntimeError('Voix neuronale vide ou invalide')
    import array
    samples=array.array('h',raw)
    rms=math.sqrt(sum(v*v for v in samples)/len(samples))
    if rms<100 or max(abs(v) for v in samples)<500:raise RuntimeError('Voix neuronale inaudible')
    return n/rate

def scene_script(fact):
    from reel_editorial import build
    return build(fact,story(fact))
def canvas(src,subtitle):
    im=Image.new('RGB',(1080,1920),NIGHT)
    with Image.open(src) as raw:art=ImageOps.contain(raw.convert('RGB'),(870,1088))
    im.paste(art,((1080-art.width)//2,236))
    d=ImageDraw.Draw(im)
    d.text((540,153),'ILLYADERA',font=font(38),fill=YELLOW,anchor='mm')
    d.rounded_rectangle((104,1360,976,1660),radius=30,fill='#1B1422')
    text_fit(d,subtitle,(140,1400,800,216),size=49,min_size=34,max_lines=5,color=CREAM,align='center')
    return im
def inspect_video(path):
    p=json.loads(run('ffprobe','-v','error','-show_streams','-show_format','-of','json',path))
    video=[s for s in p['streams'] if s['codec_type']=='video'];audio=[s for s in p['streams'] if s['codec_type']=='audio']
    dur=float(p['format']['duration'])
    if len(video)!=1 or len(audio)!=1 or (video[0]['width'],video[0]['height'])!=(1080,1920) or video[0]['codec_name']!='h264' or audio[0]['codec_name']!='aac' or not 18<=dur<=60 or not 10000<path.stat().st_size<35_000_000:raise RuntimeError('Vidéo hors spécification')
    return round(dur,2)
def render(files,fact,dest,profile='A'):
    from reel_studio import render_video
    return render_video(files,fact,dest,root=ROOT,lines=scene_script(fact),voice=load_voice(),synthesize=synthesize,run=run,inspect=inspect_video,profile=profile)
def prepare(repo,buffer=None,now=None):
    now=aware(now);day=next_wednesday(now);key=day.isoformat()
    buffer=buffer or Buffer();record=(read(REG,{}) or {}).get(key,{})
    old=read(STATE/(key+'.json'),{}) or {}
    if record.get('etat')!='PROGRAMME':
        write(PLAN,{'skip':'Aucune anecdote du mercredi validée','date':key});return
    post=exact_post(buffer.list_scheduled(),record,day)
    if not post:write(PLAN,{'skip':'Carrousel du mercredi non identifié','date':key});return
    if old.get('etat')=='EN_COURS':
        from reprise_formats import recover_record
        change=recover_record('REEL',old,[post],now,video_sources=lambda pid:video_sources(buffer,pid))
        if change:
            old.update(change);path=STATE/(key+'.json');write(path,old);checkpoint(path)
        write(PLAN,{'skip':'Réel en réconciliation ou déjà confirmé','date':key});return
    if old.get('etat')=='EXPIRE_INCERTAIN':
        write(PLAN,{'skip':'Intention précédente non confirmée','date':key});return
    if kind(post) in ('reel','reels'):
        if old.get('id_buffer')!=post['id'] or old.get('etat') not in ('PROGRAMME','REFUSE_REEL_CONSERVE'):
            raise RuntimeError('Réel existant non confirmé par notre reçu')
        if old.get('version')==VERSION and old.get('etat')=='PROGRAMME':
            write(PLAN,{'skip':'Réel neuronal déjà présent','date':key});return
        # Révision autorisée du Réel exact déjà programmé, même identifiant et date.
    fact=next((x for x in bank() if x['id']==record.get('fact_id')),None)
    if not fact or not editorial_eligible(fact) or fingerprint(fact)!=record.get('empreinte_fait'):raise RuntimeError('Fait non éligible ou modifié')
    files=source_files(record)
    from reel_learning import select_profile
    profile=select_profile(day,ROOT)
    revision=hashlib.sha256((VERSION+'|'+profile+'|'+post['id']+'|'+json.dumps(scene_script(fact),ensure_ascii=False)+'|'+','.join(sha(p) for p in files)).encode()).hexdigest()[:18]
    dest=PUBLIC/key/revision/'reel.mp4'
    duration=inspect_video(dest) if dest.is_file() and (dest.parent/'montage.json').is_file() and (dest.parent/'cover.png').is_file() and (dest.parent/'review.jpg').is_file() else render(files,fact,dest,profile)
    plan={'date':key,'due':post['dueAt'],'id_buffer':post['id'],'text':post['text'],'fact_id':fact['id'],
          'record_revision':record['revision'],'revision':revision,'file':dest.relative_to(ROOT).as_posix(),
          'sha256':sha(dest),'duration':duration,'url':f'https://raw.githubusercontent.com/{repo}/main/{dest.relative_to(ROOT).as_posix()}','etat':'PRET','version':VERSION}
    plan['type_avant']=kind(post)
    if kind(post) in ('reel','reels'):plan['ancienne_revision']=old.get('revision')
    plan['voix']=VOICE_MODEL;plan['model_revision']=MODEL_REVISION
    montage=json.loads((dest.parent/'montage.json').read_text(encoding='utf8'))
    plan['montage']={k:montage[k] for k in ('version','fps','shots','archive_count','audio','subtitle_alignment','profile','universe','narration','first_reveal_s','aligned_words','total_words','alignment_error','thumbnail_offset_ms','cover_sha256','layers','quality','archive_used_count','transitions','video_archives','direction','review')}
    write(PLAN,plan);print('REEL_PRET',key,fact['id'],duration,'s',dest.stat().st_size,'octets')
def verify_remote(plan):
    from urllib.parse import urlparse
    url=plan['url'];p=urlparse(url)
    if p.scheme!='https' or p.hostname!='raw.githubusercontent.com' or not p.path.endswith('/reel.mp4'):raise ValueError('URL vidéo non autorisée')
    for i in range(4):
        try:
            with requests.get(url,stream=True,timeout=25,allow_redirects=False) as r:
                if r.status_code==200:
                    h=hashlib.sha256();n=0
                    for chunk in r.iter_content(131072):
                        n+=len(chunk)
                        if n>35_000_000:raise RuntimeError('Vidéo distante trop grande')
                        h.update(chunk)
                    if h.hexdigest()==plan['sha256']:return
        except requests.RequestException:pass
        if i<3:time.sleep(5)
    raise RuntimeError('Vidéo publique non vérifiée : aucune édition')
def video_sources(buffer,pid):
    query="""query ReelAssets($org: OrganizationId!, $channel: ChannelId!) {
      posts(first:80,input:{organizationId:$org,filter:{status:[scheduled],channelIds:[$channel]}}){
      pageInfo{hasNextPage} edges{node{id assets{source mimeType}}}
      }}"""
    result=buffer.call(query,{'org':buffer.organization(),'channel':buffer.channel_id}).get('posts')
    if not isinstance(result,dict) or (result.get('pageInfo') or {}).get('hasNextPage') is not False:raise RuntimeError('Médias Buffer non vérifiables')
    found=[e['node'] for e in result['edges'] if e['node']['id']==pid]
    if len(found)!=1:raise RuntimeError('Réel non retrouvé')
    return [a['source'] for a in found[0]['assets'] if a.get('mimeType','').startswith('video/') and a.get('source')]
def send(buffer=None,now=None):
    now=aware(now);plan=read(PLAN,{})
    if plan.get('skip'):print('REEL_SKIP',plan['date'],plan['skip']);return
    day=dt.date.fromisoformat(plan['date']);path=STATE/(plan['date']+'.json')
    if day.weekday()!=REEL_DAY or parse(plan['due']).astimezone(PARIS).date()!=day:raise RuntimeError('Créneau incohérent')
    validate_slot('REEL',plan['due'],now=now)
    record=(read(REG,{}) or {}).get(plan['date'],{})
    if record.get('revision')!=plan['record_revision'] or record.get('id_buffer')!=plan['id_buffer'] or record.get('etat')!='PROGRAMME':raise RuntimeError('Registre modifié')
    buffer=buffer or Buffer();q=buffer.list_scheduled();post=exact_post(q,record,day)
    if not post or kind(post)!=plan.get('type_avant') or post['id']!=plan['id_buffer'] or post['text']!=plan['text'] or len(q)>10:raise RuntimeError('Post modifié ou file non conforme')
    previous=read(path,{}) or {}
    if previous.get('etat') in ('EN_COURS','EXPIRE_INCERTAIN'):
        raise RuntimeError('Intention précédente non réconciliée : aucun renvoi')
    if kind(post) in ('reel','reels') and (previous.get('revision')!=plan.get('ancienne_revision') or previous.get('id_buffer')!=post['id'] or previous.get('etat') not in ('PROGRAMME','REFUSE_REEL_CONSERVE')):raise RuntimeError('Réel précédent non confirmé')
    dest=ROOT/plan['file']
    if sha(dest)!=plan['sha256']:raise RuntimeError('Vidéo modifiée')
    inspect_video(dest)
    from reel_quality import inspect as inspect_av
    inspect_av(dest,plan['duration']);verify_remote(plan)
    cover=dest.parent/'cover.png'
    if sha(cover)!=plan['montage']['cover_sha256']:raise RuntimeError('Couverture modifiée')
    with Image.open(cover) as im:
        if im.size!=(1080,1920):raise RuntimeError('Couverture hors gabarit')
    from reel_review import verify_timeline
    timeline=json.loads((dest.parent/'montage.json').read_text(encoding='utf8'))
    verify_timeline(timeline)
    if sha(dest.parent/'review.jpg')!=plan['montage']['review']['contact_sheet_sha256']:raise RuntimeError('Planche de contrôle modifiée')
    offset=plan['montage']['thumbnail_offset_ms']
    if not 0<=offset<400:raise RuntimeError('Miniature hors séquence couverture')
    if buffer.list_scheduled()!=q:raise RuntimeError('File modifiée')
    before=video_sources(buffer,post['id'])
    plan['sources_avant']=before
    from reprise_formats import begin_mutation
    begin_mutation(plan,post['id']);write(path,plan);checkpoint(path)
    payload={'id':post['id'],'text':post['text'],'assets':[{'video':{'url':plan['url'],'metadata':{'thumbnailOffset':offset}}}],
             'metadata':{'instagram':{'type':'reel','shouldShareToFeed':True}},'schedulingType':'automatic','mode':'customScheduled','dueAt':plan['due']}
    result=buffer.call(EDIT,{'input':payload}).get('editPost') or {}
    if result.get('message'):
        # Explicit rejection can be retried; ambiguous failures remain EN_COURS.
        fresh=exact_post(buffer.list_scheduled(),record,day)
        if fresh and kind(fresh)==plan['type_avant'] and video_sources(buffer,post['id'])==before:
            previous['etat']='REFUSE_REEL_CONSERVE' if kind(fresh) in ('reel','reels') else 'REFUSE_CARROUSEL_CONSERVE'
            write(path,previous if previous.get('id_buffer') else plan|{'etat':'REFUSE_CARROUSEL_CONSERVE'});checkpoint(path)
        raise RuntimeError('Buffer refuse le Réel: '+str(result['message'])[:180])
    from buffer_confirmation import confirmed_post
    saved=confirmed_post(result,plan['due'],expected_id=post['id'])
    plan['mutation_id_confirme']=saved['id'];write(path,plan);checkpoint(path)
    live=exact_post(buffer.list_scheduled(),record,day)
    if not live or kind(live) not in ('reel','reels'):raise RuntimeError('Type Réel non confirmé')
    for _ in range(12):
        try:after=video_sources(buffer,post['id'])
        except Exception:after=[]
        if len(after)==1 and after!=before:break
        time.sleep(5)
    else:raise RuntimeError('Nouveau média non confirmé par Buffer')
    plan.update(etat='PROGRAMME',confirmation_utc=now.isoformat(),source_buffer=after[0]);write(path,plan);checkpoint(path)
    print('REEL_PROGRAMME',day,post['id'],plan['duration'],'s','type reel vérifié, même créneau')
def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','send']);a=p.parse_args()
    if a.action=='prepare':prepare(os.environ['GITHUB_REPOSITORY'])
    else:send()
if __name__=='__main__':main()
