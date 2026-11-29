"""Comparaison GitHub/Buffer en lecture seule. Aucun identifiant ni texte exporté."""
import datetime as dt
import json
from collections import Counter,defaultdict
from pathlib import Path
from calendrier_editorial import parse_due
from historique_editions import edition_key
from audit_buffer import category
from anecdotes_auto.buffer import is_story

def live_kind(post):
    if is_story(post):return 'STORY'
    return 'REEL' if (post.get('metadata') or {}).get('type') in ('reel','reels') else category(post.get('text',''))

def audit_receipts(root,posts,now):
    root=Path(root); counts=defaultdict(Counter); byid=defaultdict(list);known=set();claims=defaultdict(set)
    for post in posts:byid[post['id']].append(post)
    def check(kind,record,due_key,text_key=None):
        tally=counts[kind]
        try:
            due=parse_due(record[due_key]);pid=record['id_buffer']
            if not isinstance(pid,str) or not pid:raise ValueError('identifiant invalide')
            if due<=now:
                tally['echeance_passee_non_verifiee']+=1;return
            known.add(pid);claims[pid].add('ANECDOTE' if kind=='REEL' else kind)
            matches=byid.get(pid,[])
            if not matches:tally['absent_file_future']+=1;return
            if len(matches)!=1:tally['ambigu']+=1;return
            live=matches[0]
            expected=('ANECDOTE','REEL') if kind=='ANECDOTE' else (kind,)
            if live.get('status')!='scheduled' or live_kind(live) not in expected or parse_due(live['dueAt'])!=due:
                tally['discordance']+=1;return
            if text_key and record.get(text_key) is not None:
                expected_text=record[text_key]
                if not isinstance(expected_text,str):raise ValueError('texte invalide')
                if not (kind=='STORY' and live.get('text')=='') and live.get('text','').strip()!=expected_text.strip():
                    tally['discordance']+=1;return
            tally['coherent']+=1
        except (KeyError,ValueError,TypeError,AttributeError):
            tally['recu_invalide']+=1
    def load(path,kind):
        try:
            obj=json.loads(path.read_text(encoding='utf8'))
            if not isinstance(obj,dict):raise ValueError('JSON non objet')
            return obj
        except (OSError,ValueError,TypeError):
            counts[kind]['recu_invalide']+=1;return None
    for directory,default in [('buffer_receipts','BD'),('manga_buffer_receipts','MANGA'),('comics_buffer_receipts','COMICS')]:
        for path in (root/directory).glob('*.json'):
            obj=load(path,default)
            if obj is None or obj.get('statut')!='POST_PROGRAMME':continue
            try:kind,_=edition_key(obj.get('edition',path.stem))
            except (TypeError,ValueError):kind=default
            if kind not in ('BD','MANGA','COMICS_HEBDO','COMICS_MENSUEL'):
                counts[default]['edition_ancienne_non_classee']+=1;continue
            check(kind,obj,'date_programmee_utc','texte_public')
    registry=root/'anecdotes_state'/'programmes.json'
    if registry.exists():
        for obj in (load(registry,'ANECDOTE') or {}).values():
            if not isinstance(obj,dict):counts['ANECDOTE']['recu_invalide']+=1;continue
            if obj.get('intention_envoi'):counts['ANECDOTE']['mutation_incertaine']+=1
            if obj.get('etat')=='PROGRAMME':check('ANECDOTE',obj,'due_at','texte_public')
    for directory,kind in [('stories_state','STORY'),('reels_state','REEL'),('actus_state','ACTUS')]:
        for path in (root/directory).glob('*.json'):
            obj=load(path,kind)
            if obj is None:continue
            if obj.get('etat') in ('EN_COURS','ANNULATION_EN_COURS'):counts[kind]['mutation_incertaine']+=1
            if obj.get('etat')=='PROGRAMME':check(kind,obj,'due','text')
    unmatched=Counter(live_kind(p) for p in posts if p['id'] not in known)
    conflicts=sum(len(kinds)>1 for kinds in claims.values())
    alerts=sum(c.get(k,0) for c in counts.values() for k in ('absent_file_future','discordance','ambigu','recu_invalide','mutation_incertaine'))+conflicts
    return {'etat':'ECARTS_A_CONTROLER' if alerts or unmatched else 'AUCUN_ECART_SUR_RECUS_CONTROLES',
            'par_format':{k:dict(v) for k,v in sorted(counts.items())},
            'posts_sans_recu_futur_identifie':dict(unmatched),'conflits_attribution':conflicts,
            'limite':'File programmée uniquement; ni preuve de diffusion Instagram ni preuve du média exact. Aucun renvoi automatique.'}
