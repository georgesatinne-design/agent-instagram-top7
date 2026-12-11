"""Mesures Instagram: pas d'inférence de courbe à partir d'une moyenne.
Import optionnel de points mesurés dans les Insights, associé au reçu exact."""
import json,math,datetime as dt
from pathlib import Path
def watch_seconds(post):
    from marketing_illyadera import key
    times=[]
    for x in post.get('metrics') or []:
        kind=key(x.get('type',''));name=key(x.get('name',''))
        if not {kind,name}&{'averagetimewatched','averagewatchtime','avgwatchtime','averagetimewatched','igreelsavgwatchtime'}:continue
        unit=key(x.get('unit',''))
        try:v=float(x['value'])
        except (ValueError,TypeError,KeyError):continue
        if unit in ('milliseconds','millisecond','ms'):v/=1000
        elif unit not in ('seconds','second','s'):continue
        if math.isfinite(v) and v>=0:times.append(v)
    return times[0] if times and max(times)==min(times) else None

def analyze_curve(points,timeline):
    duration=float(timeline['duration'])
    if len(points)<3:return []
    values=[]
    for p in points:
        try:t=float(p['second']);r=float(p['percent'])
        except (KeyError,TypeError,ValueError):return []
        if not math.isfinite(t) or not math.isfinite(r) or not 0<=t<=duration+.1 or not 0<=r<=100:return []
        values.append((t,r))
    if values!=sorted(values) or len({t for t,r in values})!=len(values):return []
    ranges=[];cursor=0
    for b in timeline['beats']:
        end=cursor+b['frames']/timeline['fps']
        ranges.append((cursor,end,b['scene']))
        cursor=end
    drops=[]
    for (a,ra),(b,rb) in zip(values,values[1:]):
        if 0<b-a<=3 and ra-rb>=8:
            overlap=[s for lo,hi,s in ranges if lo<b and hi>a]
            drops.append({'debut_s':a,'fin_s':b,'perte_points':round(ra-rb,2),'scenes':sorted(set(overlap))})
    return sorted(drops,key=lambda x:-x['perte_points'])[:5]

def report(posts,root,now):
    from marketing_illyadera import classify
    root=Path(root);index={p.get('id'):p for p in posts if classify(p)=='REEL'}
    observations=[]
    for path in sorted((root/'reels_state').glob('*.json')):
        try:
            r=json.loads(path.read_text(encoding='utf8'));p=index.get(r.get('id_buffer'))
            if not p or r.get('etat')!='PROGRAMME' or r['text'].strip()!=p['text'].strip():continue
            due=dt.datetime.fromisoformat(r['due'].replace('Z','+00:00'))
            if due!=dt.datetime.fromisoformat(p['dueAt'].replace('Z','+00:00')):continue
            age=(now-due).total_seconds()/86400
            if not 7<=age<=28:continue
            row={'edition':r['date'],'etat':'COURBE_NON_DISPONIBLE','decrochages':None}
            w=watch_seconds(p);dur=float(r['duration'])
            if w is not None and dur>0:row.update(visionnage_moyen_s=w,ratio_visionnage=w/dur)
            # Fichier facultatif d'Insights réels, jamais de points synthétisés.
            f=root/'marketing_state'/'retention_reels'/ (r['date']+'.json')
            if f.is_file():
                c=json.loads(f.read_text(encoding='utf8'))
                if c.get('source')=='Instagram Insights' and c.get('id_buffer')==r['id_buffer'] and c.get('revision')==r['revision'] and c.get('sha256')==r['sha256']:
                    timeline=json.loads((root/r['file']).with_name('montage.json').read_text(encoding='utf8'))
                    points=c.get('points',[])
                    if isinstance(points,list) and len(points)>=3:
                        row.update(etat='COURBE_FOURNIE_A_CONTROLER',decrochages=analyze_curve(points,timeline))
            observations.append(row)
        except (OSError,ValueError,KeyError,TypeError,ZeroDivisionError):continue
    return {'etat':'OBSERVATIONS' if observations else 'AUCUNE_VIDEO_MATURE','reels':observations,'limite':'Moyenne Buffer ≠ courbe de rétention. Points Insights facultatifs, associés au fichier exact; aucun décrochage inventé.'}
