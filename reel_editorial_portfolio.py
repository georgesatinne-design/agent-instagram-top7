"""Editorial portfolio for short films; laboratory only.
Explicit topic priority and a ten-slot cycle. Missing evidence is a deficit,
not permission to silently replace a popular work with an archive.
"""
from collections import Counter
CYCLE=('popular','discoveries','popular','heritage','popular','discoveries','popular','heritage','popular','discoveries')
POPULAR={'asterix','tintin','spirou','lucky','superman','spiderman','wonderwoman','peanuts','astro','blackjack','saphir','phoenix','one-piece','dragon-ball','naruto','batman','sailor-moon','demon-slayer','urban-superman'}
HERITAGE={'topffer','angouleme','bruxelles','festival','yellowkid','mccay','krazykat','verbeek','hokusai','fenouillard','dore','hogarth','little-nemo','zigpuce'}
REJECTED={'fenouillard-feuilleton','urban-superman-176','urban-superman-vo','urban-superman-equipe','topffer-geneve','topffer-chronologie','lucky-luke-80'}
def classify(row):
    fid=row['id'];topic=row.get('topic') or fid
    if any(fid==x or fid.startswith(x+'-') or topic==x for x in POPULAR):return 'popular'
    if any(fid==x or fid.startswith(x+'-') or topic==x for x in HERITAGE):
        # A visual technique can be a discovery even if it is historical.
        return 'discoveries' if fid=='verbeek-bd-a-retourner' else 'heritage'
    return 'discoveries' if row.get('theme')=='COULISSES' else None
def plan(rows,limit,previous=(),offset=0):
    """Plan a batch against a continuing cycle. Advance offset only for admitted
    previews in a separate ledger, never from failed runs or reservations.
    """
    if not 1<=limit<=20 or offset<0:raise ValueError('invalid portfolio window')
    used=set(previous);groups={k:[] for k in set(CYCLE)}
    for row in rows:
        k=classify(row)
        if k and row['id'] not in used and row['id'] not in REJECTED and row.get('status')=='QUALIFY':groups[k].append(row)
    for group in groups.values():group.sort(key=lambda r:(-len(r.get('archives',[])),r['id']))
    chosen=[];slots=[];topics=set()
    for i in range(offset,offset+limit):
        k=CYCLE[i%10];group=groups[k]
        row=next((r for r in group if (r.get('topic') or r['id'].split('-')[0]) not in topics),None)
        if row:
            group.remove(row);chosen.append(row);topics.add(row.get('topic') or row['id'].split('-')[0])
        slots.append({'slot':i,'category':k,'id':row['id'] if row else None,'status':'CANDIDATE' if row else 'RESEARCH_REQUIRED'})
    return chosen,{'target':dict(Counter(CYCLE)),'slots':slots,'deficits':dict(Counter(s['category'] for s in slots if s['id'] is None)),'publication_allowed':False,'note':'Classification éditoriale, pas une mesure de popularité; sujets non classés à examiner.'}
