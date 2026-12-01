"""Découpage sémantique du récit, ancré sur la transcription de la voix.
Les durées ne sont jamais estimées d'après le nombre de caractères."""
import re,unicodedata,math
from difflib import SequenceMatcher
CUES=[
('Le savais-tu ?','intro'),
("Dans l'histoire de la bande dessinée,",'cat'),
("il existe une histoire d'amour",'heart'),
('qui commence…','heart'),
('par un lancer de brique.','brick'),
('Nous sommes au début du vingtième siècle,','era'),
('dans les pages des journaux américains.','paper'),
('Le dessinateur George Herriman','author'),
('imagine une série complètement atypique :','author'),
('Krazy Kat.','series'),
('Krazy est amoureux','cat'),
("d'une petite souris appelée Ignatz.",'mouse'),
('Le problème ?','problem'),
('Ignatz déteste Krazy','faceoff'),
('et lui lance régulièrement des briques.','throw'),
("Mais c'est là que tout devient absurde :",'absurd'),
('Krazy prend ces projectiles','love'),
("pour des déclarations d'amour !",'reveal'),
('Et comme si ça ne suffisait pas,','twist'),
('un policier amoureux de Krazy','cop'),
('passe son temps à vouloir arrêter Ignatz.','arrest'),
('Finalement, Herriman avait trouvé','triangle'),
('un triangle amoureux','triangle'),
('des plus improbables de la bande dessinée :','triangle'),
('un amour impossible,','heart'),
('un policier protecteur…','cop'),
('et une brique.','brick')]
ALIASES={'chresie':'krazy','20e':'vingtieme','20eme':'vingtieme','krezi':'krazy','cresi':'krazy','crezy':'krazy','cressi':'krazy','crezi':'krazy','crazy':'krazy','ignats':'ignatz','ignat':'ignatz','brick':'brique','briques':'brique','bricks':'brique','herman':'herriman','ehriman':'herriman','herimane':'herriman','djordj':'george'}
def tokens(s):
    s=''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if not unicodedata.combining(c))
    out=[]
    for w in re.findall(r'[a-z0-9]+',s):
        if w in ('krazykat','krezikat','cresicat'):out.extend(['krazy','kat'])
        else:out.append(ALIASES.get(w,w))
    return out
def align(story,heard,duration):
    if tokens(' '.join(t for t,_ in CUES))!=tokens(' '.join(b['text'] for b in story['beats'])):raise ValueError('Découpage différent du scénario')
    expected=[];groups=[]
    for text,kind in CUES:
        lo=len(expected);expected.extend(tokens(text));groups.append((lo,len(expected),text,kind))
    rec=[]
    for word,a,b,confidence in heard:
        if not all(math.isfinite(x) for x in (a,b,confidence)) or not 0<=a<b<=duration+.15 or confidence<.35:continue
        for w in tokens(word):rec.append((w,a,b))
    matcher=SequenceMatcher(None,expected,[w[0] for w in rec],autojunk=False)
    found={}
    for block in matcher.get_matching_blocks():
        for i in range(block.size):found[block.a+i]=rec[block.b+i]
    coverage=len(found)/len(expected)
    if coverage<.82 or not all(i in found for i in range(3)):raise ValueError('Lecture ou accroche non confirmée')
    for op,a,b,c,d in matcher.get_opcodes():
        if op in ('insert','replace') and d-c>=6 and rec[d-1][2]-rec[c][1]>1.8:raise ValueError('Répétition ou paroles supplémentaires')
    cues=[]
    for lo,hi,text,kind in groups:
        anchor=next((found[j] for j in range(lo,min(lo+2,hi)) if j in found),None)
        if anchor is None:raise ValueError('Début non reconnu : '+text)
        start=anchor[1]
        if cues and start<=cues[-1]['start']:raise ValueError('Ancre non monotone')
        action=None
        if kind in ('throw','arrest'):
            keyword='lance' if kind=='throw' else 'arreter'
            match=next((found[j] for j in range(lo,hi) if expected[j]==keyword and j in found),None)
            if match is None:raise ValueError('Action non reconnue : '+keyword)
            action=match[1]
        cues.append({'start':round(start,3),'text':text,'visual':kind,'action':action})
    for i,c in enumerate(cues):c['end']=cues[i+1]['start'] if i+1<len(cues) else duration
    return cues,coverage
def shots(cues):
    out=[]
    for c in cues:
        if out and c['visual']==out[-1]['visual']:out[-1]['end']=c['end']
        else:out.append({k:c[k] for k in ('start','end','visual')})
    return out
