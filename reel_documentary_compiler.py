"""Documentary compiler: evidence -> executable shot sequence -> prose.
A language model has no authority over asset IDs, coordinates, timing or geometry.
A failed rewrite leaves a sourced working cut, never an approved film.
"""
import re
from collections import defaultdict
from reel_factory_media import need
from reel_voice_language import tokens
from reel_recovery import atomic
from reel_cinema_text_model import ask_text

def area(r):
    a,b,c,d=r['crop'];return (c-a)*(d-b)
def genre(row):
    x=row['id'].split('-')[0]
    if x in ('saphir','astro','blackjack','phoenix','hokusai','naruto','manga','dragon','one','tezuka','sailor','demon'):return 'MANGA'
    if x in ('superman','spiderman','wonderwoman','peanuts','krazykat','yellowkid','mccay','verbeek','little','batman','urban'):return 'COMICS'
    return 'BD'
def years(text):return set(re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',text))
def clean(s):return ' '.join(s.split())
def sentence(s):
    s=clean(s);return s if not s or s[-1] in '.?!' else s+'.'
def build(row,regions):
    need(row['archives'] and row['records'],'Dossier incomplet')
    shots={};scenes=[];facts={}
    def add(kind,claim,asset=None,region=None,**extra):
        claim=sentence(claim)
        if not claim:return
        i=len(scenes);sid='S'+str(i+1);fid='F'+str(i+1)
        facts[fid]={'text':claim,'source':'annotated_archive' if region else 'editorial_record'}
        shot={'kind':kind,**extra}
        if asset:shot['asset']=asset
        if region:shot['region']=region
        shots[sid]=shot
        scenes.append({'voice':claim,'shot':sid,'fact':fid,'intent':kind,'anchor':'','fixed':kind=='rotate'})
    seed=row['seed'];base=[sentence(seed.get(k,'')) for k in ('fait','contexte','detail')]
    turns=[(k,r) for k,r in regions.items() if r['rotatable'] and r['claims']]
    if turns:
        detail=min(turns,key=lambda x:area(x[1]));page=max(turns,key=lambda x:area(x[1]))
        key,r=detail;claim=r['claims'][0]
        # The reversible claim itself specifies the before/after. No model
        # can choose an unrelated crop or suppress the actual turn.
        left=re.split(r'\b(?:représente|devient|se transforme en)\b',claim,maxsplit=1,flags=re.I)
        before=sentence(left[0]) if len(left)==2 else sentence('Observe ce dessin')
        if len(left)==2:
            before='Observe '+left[0][0].lower()+left[0][1:].rstrip('.')+'.'
        add('detail',before,r['asset'],key)
        add('rotate','Retourne le dessin.',r['asset'],key)
        add('result',claim,r['asset'],key)
        if page[0]!=key:
            pk,pr=page
            add('page',base[0] or pr['claims'][0],pr['asset'],pk,previous_region=key)
            add('rotate','Retourne maintenant toute la planche.',pr['asset'],pk)
            add('result',pr['claims'][0],pr['asset'],pk)
        elif base[0] and base[0]!=claim:add('dual',base[0],r['asset'],key)
        mode='reversible'
    else:
        by_asset=defaultdict(dict)
        for key,r in regions.items():
            for claim in r['claims']:
                prev=by_asset[r['asset']].get(claim)
                if prev is None or area(r)>area(regions[prev]):by_asset[r['asset']][claim]=key
        best=max(by_asset.items(),key=lambda x:len(x[1]),default=(None,{}))
        aid,claims=best
        if len(claims)>=3:
            # Source order is the order of the pre-existing documented
            # claims, not screen coordinates or keyword similarity.
            if base[0]:add('context',base[0],aid)
            used=set()
            for claim,key in claims.items():
                if key in used:continue
                used.add(key);add('panel',claim,aid,key)
            mode='panel_reading'
        else:
            # Historical/cultural relationship: authentic contextual
            # sources and a plainly identified factual notice, not fake
            # visual proof or two unrelated portraits labelled as proof.
            assets=row['archives'];a=assets[0]['id'];b=assets[1]['id'] if len(assets)>1 else a
            for i,claim in enumerate(base):
                if not claim:continue
                dates=re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',claim)
                if i==0:add('context',claim,a)
                elif dates:add('chronology',claim,a,secondary=b,dates=list(dict.fromkeys(dates)))
                else:add('document',claim,a,secondary=b)
            mode='documentary'
    need(scenes,'Pas de scène réalisable')
    return {'genre':genre(row),'mode':mode,'facts':facts,'shots':shots,'scenes':scenes,'sources':row['records'],'writing_issues':[],'publication_allowed':False}
def apply_prose(story,response):
    # The only output field used is ordinary prose. A missing, extra or
    # invalid element is repaired locally; it cannot change the montage.
    v=response if isinstance(response,dict) else {}
    lines=v.get('lines',[])
    if not isinstance(lines,list):lines=[]
    expected=[s for s in story['scenes'] if not s['fixed']]
    if len(lines)!=len(expected):
        story['writing_issues'].append('Réponse incomplète du rédacteur : formulation documentaire conservée')
        return story
    for s,raw in zip(expected,lines):
        source=story['facts'][s['fact']]['text'];words=tokens(raw) if isinstance(raw,str) else []
        if not (3<=len(words)<=42) or not years(raw)<=years(source) or re.search(r'\b[FS]\d+\b',raw) or re.search(r'^(saviez-vous|attendez la fin|découvrez)',raw,re.I):
            story['writing_issues'].append('Reformulation refusée : '+s['fact']);continue
        # Do not impose a word-overlap threshold on a paraphrase. It is
        # reviewed for factual entailment separately against the source.
        s['voice']=sentence(raw)
    return story
def write(row,regions,out,judge=ask_text,feedback=''):
    out.mkdir(parents=True,exist_ok=True)
    story=build(row,regions)
    expected=[s for s in story['scenes'] if not s['fixed']]
    facts=[story['facts'][s['fact']]['text'] for s in expected]
    import json
    prompt='Réécris ces phrases factuelles en français oral vivant pour raconter une anecdote. Une phrase par élément, même ordre, sans nouveau fait, sans date ajoutée, sans consigne technique ni introduction. Préserve le sens exact de chaque élément et la surprise finale. Réponds uniquement JSON {"lines":["phrase 1","phrase 2"]} avec exactement '+str(len(facts))+' phrases. Dossier : '+json.dumps(facts,ensure_ascii=False)
    if feedback:prompt+='\nRetour éditorial : '+feedback[:400]
    try:
        # A compact prose-only request. No nested scene schema, no repeated
        # retries of a long invalid technical document.
        response=judge(prompt,[],max_tokens=min(400,55*len(facts)+35),temperature=.4,schema=None)
        atomic(out/'prose_response.json',response)
        apply_prose(story,response)
    except Exception as exc:
        story['writing_issues'].append('Rédacteur indisponible : '+str(exc)[:350])
    story['narration']=' '.join(s['voice'] for s in story['scenes'])
    atomic(out/'compiled_story.json',story)
    return story
