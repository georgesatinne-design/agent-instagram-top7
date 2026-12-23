"""Banque éditoriale, validation stricte et sélection sans réutilisation."""
from __future__ import annotations
import hashlib,json,re,unicodedata
from media_integrite import atomic_bytes
from pathlib import Path
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parent
ROOT_REPO=ROOT.parent
STATE=ROOT_REPO/'anecdotes_state'

def read(path,default=None):
    p=Path(path)
    return json.loads(p.read_text(encoding='utf8')) if p.is_file() else default

def write(path,value):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    atomic_bytes(p,(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf8'))

CONFIG=read(ROOT/'config.json',{})
SOURCES=read(ROOT/'sources_autorisees.json',{})
DOMAINS={x['domaine'] for x in SOURCES['sources_primaires']}

def valid_url(url):
    try:
        p=urlparse(str(url))
        return (p.scheme=='https' and p.hostname in DOMAINS and not p.username and not p.password
                and p.port in (None,443) and len(url)<600)
    except (ValueError,TypeError):return False

def normalized(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(s).lower()) if not unicodedata.combining(c))

def valid_fact(a):
    if not isinstance(a,dict):return False
    mandatory=('id','hook','fait','contexte','detail','url_source','preuve_courte','theme')
    if not all(isinstance(a.get(k),str) and a[k].strip() for k in mandatory):return False
    if not re.fullmatch(r'[a-z0-9-]{6,100}',a['id']):return False
    if not valid_url(a['url_source']):return False
    if any(len(a[k])>270 for k in ('fait','contexte','detail')):return False
    if len(a['hook'])>95 or len(a['preuve_courte'])>400:return False
    if a.get('type_preuve') not in ('SOURCE_PRIMAIRE_OFFICIELLE','METADONNEES_EDITEUR_OFFICIEL','SOURCE_INSTITUTIONNELLE_CORROBOREE'):return False
    if a.get('type_preuve')=='SOURCE_INSTITUTIONNELLE_CORROBOREE':
        meta=a.get('preuve_structuree') or {}
        if not isinstance(meta,dict):return False
        if meta.get('mode')=='EVENEMENT':
            from .evenements import REGLES,sha,key,supports
            names=[meta.get(k) for k in ('subject_label','target_label','complement')]
            if not all(isinstance(n,str) and 4<=len(n)<=65 for n in names):return False
            if type(meta.get('annee')) is not int or not 1800<=meta['annee']<=2100:return False
            if not isinstance(meta.get('extrait'),str) or meta['extrait']!=a['preuve_courte']:return False
            prop=meta.get('propriete')
            if not isinstance(prop,str) or prop not in REGLES:return False
            if a['id']!='evt-'+sha('|'.join(map(key,(prop,*names[:2]))))[:24]:return False
            return (meta.get('empreinte_assertions')==sha(key(meta['extrait'])) and
                    supports(a,meta['extrait'],meta.get('contexte_bd')))
        if meta.get('propriete') not in ('P138','P144'):return False
        if meta.get('mode')=='DIRECT':
            if not all(re.fullmatch(r'L[0-9a-f]{24}',str(meta.get(k,''))) for k in ('item','target','creator')):return False
            if not all(isinstance(meta.get(k),str) and 4<=len(meta[k])<=65 for k in ('subject_label','target_label','creator_label')):return False
            if type(meta.get('premiere_annee')) is not int or not 1800<=meta['premiere_annee']<=2100:return False
        elif not all(re.fullmatch(r'Q[1-9]\d*',str(meta.get(k,''))) for k in ('item','target','creator')):return False
        if not re.fullmatch(r'[0-9a-f]{64}',str(meta.get('empreinte_assertions',''))):return False
    if str(a.get('controle_editorial','')).startswith('RECOUPEMENT_DOCUMENTAIRE_MANUEL_'):
        if not curated_proofs(a):return False
    return True

def source_organization(url):
    """Regroupe les différents portails d'une même institution."""
    host=(urlparse(url).hostname or '').removeprefix('www.')
    if host=='mnopedia.org':return 'mnhs.org'
    for domain in ('bnf.fr','loc.gov','mnhs.org','osu.edu','kyotomm.jp'):
        if host==domain or host.endswith('.'+domain):
            return domain
    return host

def curated_proofs(fact):
    proofs=fact.get('preuves_documentaires')
    if not isinstance(proofs,list) or len(proofs)<2:return False
    hosts=set()
    for p in proofs:
        if not isinstance(p,dict) or not valid_url(p.get('url')) or not isinstance(p.get('assertions'),str) or len(p['assertions'].strip())<15:return False
        hosts.add(source_organization(p['url']))
    return len(hosts)>=2 and fact.get('url_source') in {p['url'] for p in proofs}

def independent_proofs(fact):
    proofs=fact.get('preuves_independantes')
    if not isinstance(proofs,list) or len(proofs)<2:return False
    hosts=set()
    event=isinstance(fact.get('preuve_structuree'),dict) and fact['preuve_structuree'].get('mode')=='EVENEMENT'
    for p in proofs:
        if not isinstance(p,dict) or not valid_url(p.get('url')):return False
        if not all(re.fullmatch(r'[0-9a-f]{64}',str(p.get(k,''))) for k in ('page_sha256','assertions_sha256')):return False
        if event:
            from .evenements import sha,key,supports
            if not supports(fact,p.get('extrait'),p.get('contexte_bd')):return False
            if not isinstance(p.get('extrait'),str) or sha(key(p['extrait']))!=p['assertions_sha256']:return False
        hosts.add(source_organization(p['url']))
    # Une preuve doit former une paire indépendante avec la source principale.
    primary=[p for p in proofs if p['url']==fact.get('url_source')]
    return any(source_organization(a['url'])!=source_organization(b['url'])
               and a['page_sha256']!=b['page_sha256']
               and (not event or a['assertions_sha256']!=b['assertions_sha256'])
               for a in primary for b in proofs)

def verified_relations(facts,used=()):
    """Une même origine peut être découverte par lecture directe et via un index."""
    selected={}
    conflicts=set()
    for fact in facts:
        if fact.get('type_preuve')!='SOURCE_INSTITUTIONNELLE_CORROBOREE':
            yield fact
            continue
        meta=fact['preuve_structuree']
        if meta.get('mode')=='EVENEMENT':
            yield fact
            continue
        def name(key):
            return ' '.join(normalized(meta.get(key+'_label','')).replace('’',"'").split())
        key=(meta['propriete'],name('subject'),name('target'))
        if not all(key) or not name('creator'):
            continue
        previous=selected.get(key)
        if previous:
            creator,year,prior=previous
            if (creator!=name('creator') or
                (year and meta.get('premiere_annee') and year!=meta['premiere_annee'])):
                conflicts.add(key)
            if prior['id'] in used or (year and fact['id'] not in used):continue
        selected[key]=(name('creator'),meta.get('premiere_annee'),fact)
    for key,(_,_,fact) in selected.items():
        if key not in conflicts:yield fact


def bank():
    data=(read(ROOT/'banque_initiale.json',{}) or {}).get('faits',[])
    discovered=(read(STATE/'decouvertes.json',{}) or {}).get('faits',[])
    out={}
    for a in [*discovered,*data]:
        if valid_fact(a):
            if a.get('type_preuve')=='SOURCE_INSTITUTIONNELLE_CORROBOREE' and not independent_proofs(a):continue
            out[a['id']]=a
    registry=read(STATE/'programmes.json',{})
    used={r['fact_id'] for r in registry.values() if isinstance(r,dict)
          and isinstance(r.get('fact_id'),str)
          and r.get('etat') in ('PROGRAMME','EN_ATTENTE','EN_ATTENTE_MAJ','EXPIRE_INCERTAIN')} if isinstance(registry,dict) else set()
    return sorted(verified_relations(out.values(),used),key=lambda x:x['id'])

def topic(a):
    # Aucune source ne devient publique; groupe éditorial pour la diversité.
    s=a['id']
    return a.get('topic') or s.split('-')[0]

def fingerprint(a):
    raw=normalized(a['fait'])+'|'+normalized(a['contexte'])
    return hashlib.sha256(raw.encode()).hexdigest()[:18]

def select(bank_items,used_facts,used_topics,today,*,exclude_ids=()):
    """Choix déterministe, privilégie les faits jamais publiés, puis diversité."""
    from datetime import date
    day=date.fromisoformat(str(today))
    allowed=[]
    for a in bank_items:
        if a['id'] in exclude_ids or a['id'] in used_facts:continue
        hist=used_topics.get(topic(a))
        age=(day-date.fromisoformat(hist)).days if hist else 10**5
        if age<CONFIG.get('intervalle_sujet_jours',5):continue
        allowed.append((age,a))
    if not allowed:return None
    # Priorité au sujet le moins récent; une rotation stable évite la répétition.
    allowed.sort(key=lambda x:(-x[0],hashlib.sha256((str(day)+x[1]['id']).encode()).hexdigest()))
    return allowed[0][1]
