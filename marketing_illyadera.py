"""Agent marketing transversal, sans API payante ni mutation Buffer.

Read actual sent-post metrics, compare only mature comparable posts, choose
bounded editorial CTA policies. Never fabricate missing data; never change
calendar, prices, rankings, sources or images on the basis of engagement.
Raw metrics are ephemeral; only aggregate non-sensitive recommendations persist.
"""
from __future__ import annotations
import argparse,datetime as dt,json,math,statistics,re,unicodedata
from pathlib import Path
from collections import defaultdict
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parent
STATE=ROOT/'marketing_state'/'strategie.json'
KINDS=('BD','MANGA','COMICS_HEBDO','COMICS_MENSUEL','ACTUS','ANECDOTE','REEL','STORY')
DEFAULT={'BD':'save','MANGA':'comment','COMICS_HEBDO':'comment','COMICS_MENSUEL':'save','ACTUS':'share','ANECDOTE':'comment','REEL':'share','STORY':'comment'}
CTA={
 'BD':{'save':'Garde ce classement pour ta prochaine visite en librairie.','share':'Partage ce classement avec un lecteur de BD.','comment':'Quel album de ce classement as-tu envie de lire ?'},
 'MANGA':{'save':'Garde ce classement pour ta prochaine lecture.','share':'Partage ce classement avec un fan de manga.','comment':'Quel manga de ce classement recommandes-tu ?'},
 'COMICS_HEBDO':{'save':'Garde cette sélection pour ta prochaine lecture.','share':'Partage ces titres avec un fan de comics.','comment':'Quel comics de ce classement as-tu lu ?'},
 'COMICS_MENSUEL':{'save':'Garde ce classement pour ta prochaine visite en librairie.','share':'Partage ce bilan avec un fan de comics.','comment':'Quel comics de ce mois as-tu préféré ?'},
 'ACTUS':{'save':'Garde ces cinq infos pour retrouver les sources.','share':'Partage cette sélection avec un passionné du 9e art.','comment':'Laquelle de ces cinq actualités te semble la plus marquante ?'},
 'ANECDOTE':{'save':'Garde cette anecdote pour la raconter plus tard.','share':'Partage cette anecdote avec un passionné du 9e art.'},
}
CTA['REEL']=CTA['ANECDOTE']
CTA['STORY']={}
TAGS={'BD':['BandeDessinee','BD','9eArt','LectureBD'],
'MANGA':['Manga','MangaFrance','LectureManga','9eArt'],
'COMICS_HEBDO':['Comics','ComicsFrance','LectureComics','9eArt'],
'COMICS_MENSUEL':['Comics','ComicsFrance','LectureComics','9eArt'],
'ACTUS':['ActualitesBD','BandeDessinee','Manga','Comics','9eArt'],
'ANECDOTE':['BandeDessinee','BD','9eArt','PassionBD']}
TAGS['REEL']=TAGS['ANECDOTE']
TAGS['STORY']=[]
QUERY="""query Marketing($org: OrganizationId!, $channel: ChannelId!, $cursor: String) {
 posts(first:50,after:$cursor,input:{organizationId:$org,filter:{status:[sent],channelIds:[$channel]}}){
 edges{node{id text dueAt channelId metadata{... on InstagramPostMetadata{type}} metrics{type name value unit} metricsUpdatedAt}}
 pageInfo{hasNextPage endCursor}
 }}"""
def read_policy():
    try:
        p=json.loads(STATE.read_text(encoding='utf8'))
        age=(dt.datetime.now(ZoneInfo('Europe/Paris')).date()-dt.date.fromisoformat(p['date'])).days
        return p if 0<=age<=14 and p.get('status')=='MESURES_DISPONIBLES' else {}
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return {}
def action(kind,policy=None):
    p=read_policy() if policy is None else policy
    formats=p.get('formats') if isinstance(p,dict) else None
    rule=formats.get(kind) if isinstance(formats,dict) else None
    chosen=rule.get('cta') if isinstance(rule,dict) else None
    return chosen if chosen in ('save','share','comment') else DEFAULT[kind]
def cta(kind,question=None,policy=None):
    a=action(kind,policy)
    if a=='comment' and question:return question
    return CTA[kind].get(a,question or 'Tu connaissais cette histoire ?')
def tags(kind,topic=None):
    out=list(TAGS[kind])
    if kind in ('ANECDOTE','REEL'):out=['BandeDessinee','9eArt']
    if topic:
        tag=re.sub(r'[^\w]','',str(topic),flags=re.UNICODE)
        if 3<=len(tag)<=28 and tag.lower() not in {x.lower() for x in out}:out=out[:4]+[tag]
    return ' '.join('#'+t for t in out[:5])
def key(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(s).lower()) if not unicodedata.combining(c) and c.isalnum())
def metrics(post):
    aliases={'reach':'reach','accountsreached':'reach','portee':'reach','impressions':'views','views':'views','likes':'likes','likecount':'likes','comments':'comment','commentcount':'comment','shares':'share','sharecount':'share','saves':'save','saved':'save','savecount':'save','savedcount':'save','follows':'follows','followersgained':'follows','followscount':'follows','nonfollowersreach':'nonfollowers_reach','nonfollowerreach':'nonfollowers_reach','sends':'sends','sendcount':'sends','profilevisits':'profile_visits','plays':'plays','averagetimewatched':'watch_time','averagewatchtime':'watch_time','avgwatchtime':'watch_time','averagetimewatched':'watch_time','viewthroughrate':'completion'}
    out={};conflicting=set()
    items=post.get('metrics')
    if not isinstance(items,list):return {}
    for item in items:
        if not isinstance(item,dict):continue
        k=aliases.get(key(item.get('type',''))) or aliases.get(key(item.get('name','')))
        if not k or isinstance(item.get('value'),bool):continue
        if k not in ('watch_time','completion') and key(item.get('unit') or '') in ('percent','percentage','ratio','seconds','milliseconds'):continue
        try:v=float(item.get('value'))
        except (ValueError,TypeError):continue
        if math.isfinite(v) and v>=0:
            if k in out and out[k]!=v:conflicting.add(k)
            out[k]=v
    return {k:v for k,v in out.items() if k not in conflicting}
def classify(post):
    from audit_buffer import category
    metadata=post.get('metadata') or {}
    kind=str(metadata.get('type') or '').lower() if isinstance(metadata,dict) else ''
    if kind=='story':return 'STORY'
    k=category(post['text'] if isinstance(post.get('text'),str) else '')
    if kind in ('reel','reels'):return 'REEL' if k=='ANECDOTE' else 'AUTRE'
    return k
def summarize(posts,now):
    from marketing_experiences import evaluate,variant,assignment,START
    groups=defaultdict(list);seen=set();experiment=[];mature_experiment=[]
    cohorts=defaultdict(lambda: defaultdict(list))
    for post in posts:
        if not isinstance(post,dict) or not isinstance(post.get('id'),str) or not post['id'] or post['id'] in seen:continue
        if post.get('status') and post['status']!='sent':continue
        from protection_instagram import refus_id
        if refus_id(post['id']):continue
        seen.add(post['id']);k=classify(post)
        if k not in KINDS:continue
        try:
            date=dt.datetime.fromisoformat(post['dueAt'].replace('Z','+00:00'))
            age=(now-date).total_seconds()/86400
        except (ValueError,TypeError,KeyError,AttributeError):continue
        m=metrics(post)
        local_day=date.astimezone(ZoneInfo('Europe/Paris')).date()
        if 3<=age<=56 and local_day>=START and k=='ANECDOTE' and m.get('reach',0)>0 and 'share' in m:
            arm=variant(post.get('text'))
            if arm and arm==assignment(local_day):
                experiment.append((arm,m['share']/m['reach']))
                if 14<=age<=28:mature_experiment.append((arm,m['share']/m['reach']))
        if 2<=age<=28 and m:
            groups[k].append(m)
            cohorts[k]['2_14j' if age<14 else '14_28j'].append(m)
    formats={}
    for k in KINDS:
        rows=groups[k];counts={};rates={}
        for metric in ('likes','save','share','comment','sends','follows','profile_visits','nonfollowers_reach'):
            ratios=[m[metric]/m['reach'] for m in rows if metric in m and m.get('reach',0)>0]
            counts[metric]=len(ratios)
            if len(ratios)>=4:rates[metric]=round(statistics.median(ratios),5)
        for metric in ('reach','views','plays','watch_time','completion'):
            counts[metric]=sum(metric in m for m in rows)
        age_groups={}
        for bucket,observations in cohorts[k].items():
            reach=[m['reach'] for m in observations if m.get('reach',0)>0]
            follows=[m['follows']/m['reach'] for m in observations if 'follows' in m and m.get('reach',0)>0]
            age_groups[bucket]={'effectif':len(observations),'mediane_portee':round(statistics.median(reach)) if len(reach)>=4 else None,
                'effectif_abonnements':len(follows),'mediane_abonnements_par_portee':round(statistics.median(follows),5) if len(follows)>=4 else None}
        formats[k]={'cohortes_age':age_groups,'cta':DEFAULT[k],'echantillon':len(rows),'preuve':'REGLE_EDITORIALE',
                    'mesures_comparables':counts,'medianes_par_portee':rates,
                    'mediane_portee':round(statistics.median([m['reach'] for m in rows if 'reach' in m])) if counts['reach']>=4 else None}
    from protection_instagram import etat
    return {'protection_instagram':etat(),'date':now.date().isoformat(),'statut_decision':'OBSERVATION_SANS_CHANGEMENT','status':'MESURES_DISPONIBLES' if any(groups.values()) else 'AUCUNE_MESURE_EXPLOITABLE',
            'formats':formats,'experience_anecdotes':evaluate(experiment),'experience_anecdotes_maturite_14_28j':evaluate(mature_experiment),'calendrier':'INCHANGE',
            'notes':'Réels, stories et carrousels séparés. Mesures absentes non assimilées à zéro. Aucun chiffre individuel publié.'}
def collect(buffer):
    cursor=None;out=[];cursors=set();seen={}
    for i in range(5):
        r=buffer.call(QUERY,{'org':buffer.organization(),'channel':buffer.channel_id,'cursor':cursor}).get('posts')
        if not isinstance(r,dict) or not isinstance(r.get('edges'),list):raise RuntimeError('Réponse métriques incomplète')
        for edge in r['edges']:
            node=edge.get('node') if isinstance(edge,dict) else None
            if not isinstance(node,dict) or not node.get('id') or not node.get('channelId'):raise RuntimeError('Publication métrique illisible')
            if node['channelId']!=buffer.channel_id:continue
            if node['id'] in seen and seen[node['id']]!=node:raise RuntimeError('Mesures changeantes pendant la pagination')
            if node['id'] not in seen:out.append(node);seen[node['id']]=node
        p=r.get('pageInfo') or {}
        if p.get('hasNextPage') is False:return out
        if p.get('hasNextPage') is not True or not p.get('endCursor') or p['endCursor'] in cursors:raise RuntimeError('Pagination incomplète')
        cursor=p['endCursor'];cursors.add(cursor)
    raise RuntimeError('Limite de pagination marketing atteinte; échantillon incomplet')
def main():
    from anecdotes_auto.buffer import Buffer
    now=dt.datetime.now(dt.timezone.utc)
    from suivi_diffusion import audit_sent_tops
    try:
        sent=collect(Buffer());result=summarize(sent,now)
        result['diffusion_tops']=audit_sent_tops(ROOT,sent,now)
        from autonomie.controle import check_sent
        result['controle_missions']=check_sent(ROOT,sent,now)
        from reel_learning import sample,evaluate
        try:previous=json.loads(STATE.read_text(encoding='utf8')).get('experience_reels',{}).get('observations',[])
        except (OSError,ValueError,TypeError,AttributeError):previous=[]
        result['experience_reels']=evaluate(sample(sent,ROOT,now,previous))
        from reel_retention import report
        result['retention_reels']=report(sent,ROOT,now)
    except Exception as exc:
        result=summarize([],now);result['status']='ACCES_METRIQUES_NON_CONFIRME';result['cause']=type(exc).__name__
        result['diffusion_tops']={'etat':'LECTURE_NON_CONFIRMEE'}
        result['retention_reels']={'etat':'ACCES_NON_CONFIRME','reels':[]}
        try:result['experience_reels']={**json.loads(STATE.read_text(encoding='utf8')).get('experience_reels',{}),'etat':'ACCES_NON_CONFIRME','choix':None}
        except (OSError,ValueError,TypeError,AttributeError):result['experience_reels']={'etat':'ACCES_NON_CONFIRME','choix':None,'observations':[]}
    from marketing_veille import collect_watch
    from pilotage_illyadera import health, documentary_health, ranking_health
    result['veille']=collect_watch()
    result['production']=health()
    result['production']['documentation']=documentary_health(ROOT,now)
    from autonomie.memoire import Memory
    memory=Memory(ROOT/'anecdotes_state'/'autonomie.json',now)
    result['production']['reprises']=memory.data['actions']
    from autonomie.dependances import inspect
    result['production']['dependances']=inspect(ROOT)
    result['continuite_tops']=ranking_health(ROOT,now)
    result['production']['classements']=result['continuite_tops']
    from marketing_decisions import priorities
    result['priorites']=priorities(result,ROOT/'marketing_state'/'coherence_buffer.json',now)
    from marketing_croissance import plan_growth
    result['croissance']=plan_growth(result)
    STATE.parent.mkdir(parents=True,exist_ok=True)
    tmp=STATE.with_suffix('.tmp');tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8');tmp.replace(STATE)
    print('MARKETING',result['status'],'formats',[(k,v['echantillon'],v['cta']) for k,v in result['formats'].items()])
if __name__=='__main__':main()
