"""Moteur générique de réalisation. Aucune connaissance d'un titre particulier.
Les intentions du parolier et les annotations documentaires sont des entrées,
non des mots-clés qui déclenchent un changement arbitraire de page."""
from difflib import SequenceMatcher
from reel_voice_language import tokens
import math
TEMPLATES={'hook':('hero','archive','type'),'context':('archive','type'),'introduction':('pair','hero','archive','type'),'conflict':('pair','archive','type'),'action':('pair','archive','type'),'reaction':('pair','hero','archive','type'),'reveal':('pair','hero','archive','type'),'twist':('pair','hero','archive','type'),'payoff':('relationship','pair','hero','archive','type')}
CAPTION_MAX=7
def align(beats,heard,duration,tempo=1):
    """Aligner des unités sémantiques arbitraires à une prise effectivement reconnue."""
    expected=[];groups=[]
    for b in beats:
        lo=len(expected);expected.extend(tokens(b['text']));groups.append((lo,len(expected)))
    rec=[]
    for w in heard:
        a=float(w['start'])/tempo;z=float(w['end'])/tempo
        if not (math.isfinite(a) and math.isfinite(z) and 0<=a<z<=duration+.15):continue
        for t in tokens(w['word']):rec.append((t,a,z))
    # Exact, explicitly annotated French homophones only; never normalize proper names.
    aliases={}
    for b in beats:
        for written,recognized in b.get('acoustic_aliases',{}).items():
            if (written,recognized)!=('retournez','retourner'):
                raise ValueError('Alias acoustique non autorisé')
            if expected.count(written)!=1 or recognized in expected or written not in tokens(b['text']):
                raise ValueError('Alias acoustique ambigu')
            aliases[recognized]=written
    matcher=SequenceMatcher(None,expected,[aliases.get(w[0],w[0]) for w in rec],autojunk=False)
    found={}
    for block in matcher.get_matching_blocks():
        for i in range(block.size):found[block.a+i]=rec[block.b+i]
    coverage=len(found)/max(1,len(expected))
    if coverage<.82:raise ValueError('Lecture insuffisamment reconnue')
    result=[]
    for i,(lo,hi) in enumerate(groups):
        anchor=next((found[j] for j in range(lo,min(lo+2,hi)) if j in found),None)
        if anchor is None:raise ValueError('Ancre de narration absente: '+beats[i]['text'])
        row={**beats[i],'start':0. if i==0 else anchor[1],'captions':[]}
        if 'action_word' in row:
            key=tokens(row['action_word'])
            hits=[found[j][1] for j in range(lo,hi-len(key)+1) if expected[j:j+len(key)]==key and all(k in found for k in range(j,j+len(key)))]
            if not hits:raise ValueError('Action sans ancre acoustique')
            row['action_at']=hits[0]
        row['events']=[]
        for ev in row.get('visual_events',[]):
            key=tokens(ev['word'])
            if len(key)!=1:raise ValueError('Ancre visuelle doit être un mot')
            hit=next((found[j][1] for j in range(lo,hi) if expected[j]==key[0] and j in found),None)
            if hit is None:raise ValueError('Événement visuel sans ancre: '+ev['word'])
            row['events'].append({**ev,'at':hit})
        row['events'].sort(key=lambda ev:ev['at'])
        # Partition des mots sur la largeur réelle, sans fusion aveugle en fin de phrase.
        from PIL import Image,ImageDraw
        from reel_motion_continuous import text_layout
        d=ImageDraw.Draw(Image.new('RGB',(1080,1920)))
        words=row['text'].split()
        offsets=[lo]
        for word in words:offsets.append(offsets[-1]+len(tokens(word)))
        def fits(part):
            try:text_layout(d,' '.join(part),755,58,50,2);return True
            except ValueError:return False
        # Dynamic programming: keep groups of 3-5 words when possible, never exceed 7.
        memo={len(words):(0,[])}
        for j in range(len(words)-1,-1,-1):
            options=[]
            match=next((found[k] for k in range(offsets[j],min(offsets[j]+2,hi)) if k in found),None)
            if match is None and j!=0:continue
            # A recognized year can expand to several tokens sharing one timestamp.
            # Never split such a single acoustic unit across caption starts.
            if j and match and offsets[j]-1 in found and match[1]<=found[offsets[j]-1][1]:continue
            for z in range(j+1,min(len(words),j+CAPTION_MAX)+1):
                if z not in memo or not fits(words[j:z]):continue
                length=z-j;cost=1+abs(length-4)*.20+(1.6 if length<3 else 0)
                if z<len(words) and words[z-1].endswith((',',':',';','!','?','.')):cost-=.25
                options.append((cost+memo[z][0],[{'start':row['start'] if j==0 else max(row['start'],match[1]),'text':' '.join(words[j:z])}]+memo[z][1]))
            if options:memo[j]=min(options,key=lambda x:x[0])
        if 0 not in memo:raise ValueError('Sous-titres impossibles à aligner sans réduire la lisibilité')
        row['captions']=memo[0][1]
        if row['captions']:row['captions'][0]['start']=row['start']
        result.append(row)
    for i,b in enumerate(result):
        b['end']=result[i+1]['start'] if i+1<len(result) else duration
        if b['end']-b['start']<.35:raise ValueError('Unité narrative trop courte')
    return result,coverage

def score(asset,beat,previous=()):
    if not asset.get('verified') or not asset.get('notice') or not asset.get('sha256'):return None
    subjects=set(beat.get('subjects',[]));actual=set(asset.get('subjects',[]))
    if not subjects&actual:return None
    if beat.get('subject_required') and not subjects<=actual:return None
    if asset.get('kind')=='character' and not actual<=subjects:return None
    # Une photo d'un auteur ne peut pas être remplacée par une planche anonyme.
    if beat.get('required_role') and beat['required_role'] not in asset.get('roles',[]):return None
    value=50*len(subjects&actual)/max(1,len(subjects))+15*(beat['role'] in asset.get('roles',[]))
    value+=10*float(asset.get('vertical',0))+5*float(asset.get('motion',0))
    value+=8*(asset['id'] in previous) if beat.get('continuity') else -12*(asset['id'] in previous)
    return round(value,2)

def plan(beats,assets):
    out=[]
    for b in beats:
        previous=out[-1]['assets'] if out else []
        candidates=sorted([(score(a,b,previous),a) for a in assets if score(a,b,previous) is not None],key=lambda x:(-x[0],x[1]['id']))
        chosen=[];template='type';reason='Typographie factuelle : aucun visuel suffisamment pertinent'
        for t in TEMPLATES[b['role']]:
            if t=='type':break
            if t in ('pair','relationship'):
                subjects=b.get('subjects',[])
                if len(subjects)!=(2 if t=='pair' else 3):continue
                picks=[]
                for subject in subjects:
                    a=next((a for v,a in candidates if a['kind']=='character' and a['subjects']==[subject]),None)
                    if a:picks.append(a)
                if len(picks)!=len(subjects):continue
                chosen=picks
            else:
                if t=='hero' and len(b.get('subjects',[]))>1:continue
                eligible=[a for v,a in candidates if a['kind']==('archive' if t=='archive' else 'character')]
                if not eligible:continue
                chosen=eligible[:1]
            template=t;reason='Correspondance documentée des sujets et de la fonction narrative';break
        row={**b,'template':template,'assets':[a['id'] for a in chosen],'reason':reason,'ranking':[{'id':a['id'],'score':v} for v,a in candidates]}
        # Raccord de composition sur les mêmes personnages; coupe uniquement si nécessaire.
        row['transition']='continue' if out and template==out[-1]['template'] and row['assets']==previous else 'cut'
        out.append(row)
    verify(out,assets)
    return out

def verify(shots,assets):
    catalog={a['id']:a for a in assets}
    if not shots or shots[0]['start']!=0 or shots[0]['role']!='hook' or shots[-1]['role']!='payoff':raise ValueError('Ouverture/chute absentes')
    for i,s in enumerate(shots):
        if not s.get('reason') or not s['end']>s['start']:raise ValueError('Plan sans justification ou durée')
        if i and abs(s['start']-shots[i-1]['end'])>.001:raise ValueError('Discontinuité')
        if s['template']!='type' and not s['assets']:raise ValueError('Visuel absent')
        for aid in s['assets']:
            if aid not in catalog or score(catalog[aid],s) is None:raise ValueError('Visuel hors sujet')
        if 'action_at' in s and not s['start']<=s['action_at']<s['end']:raise ValueError('Action hors plan')
        if s.get('actor') or s.get('target'):
            if s.get('actor')==s.get('target') or not {s.get('actor'),s.get('target')}<=set(s['subjects']):raise ValueError('Relation incohérente')
            if s['template']=='pair' and not {s['actor'],s['target']}<={x for aid in s['assets'] for x in catalog[aid]['subjects']}:raise ValueError('Relation visuelle incomplète')
        if s['transition']=='continue' and (not i or s['assets']!=shots[i-1]['assets'] or s['template']!=shots[i-1]['template']):raise ValueError('Faux raccord')
        for e in s.get('events',[]):
            if not s['start']<=e['at']<s['end']:raise ValueError('Événement hors séquence')
            if e['mode'] not in ('focus','archive_detail','archive_full','heart','edge'):raise ValueError('Événement visuel inconnu')
            if e['mode']=='focus' and e.get('subject') not in s['subjects']:raise ValueError('Focus hors sujet')
            if e['mode'].startswith('archive_') and s['template']!='archive':raise ValueError('Détail sans archive')
            if e['mode']=='edge' and not {e.get('actor'),e.get('target')}<=set(s['subjects']):raise ValueError('Relation hors sujet')
        for j,c in enumerate(s['captions']):
            if not s['start']<=c['start']<s['end']:raise ValueError('Sous-titre hors séquence')
            if j and c['start']<=s['captions'][j-1]['start']:raise ValueError('Sous-titre sans durée')
    return {'status':'PASS','shots':len(shots),'cuts':sum(s['transition']=='cut' for s in shots),'fallbacks':sum(s['template']=='type' for s in shots)}
