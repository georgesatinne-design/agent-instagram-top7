"""Découverte directe dans les sources institutionnelles, indépendante de SPARQL.

Le texte de l'archive est traité comme une donnée non fiable. Seules des
assertions positives bornées, vérifiées sur deux organismes distincts, peuvent
alimenter une narration française déterministe. Aucun texte libre n'est publié.
"""
import datetime as dt
import hashlib
import re
from bs4 import BeautifulSoup
import requests
from .catalogue import ROOT,STATE,SOURCES,read,write,valid_url,valid_fact,normalized,independent_proofs,source_organization
from .preuves_persistantes import load_pending,remember,corroborate

NAME=r"[A-ZÀ-ÖØ-Þ][\w'’.-]*(?: (?:[A-ZÀ-ÖØ-Þ][\w'’.-]*|de|du|des|la|le|of|the|van|von|and|et)){0,7}"
KIND=r"(?i:comic(?: book| strip)? character|manga character|personnage de (?:manga|bande dessinée)|comic book|comic strip|manga|bande dessinée)"
RULES=[
 ('P138',re.compile(r"^(?:(?i:the|le|la) )?(?P<kind>"+KIND+r") (?P<a>"+NAME+r") (?i:was named after|is named after|takes its name from|tire son nom de|doit son nom à|a été nommé d'après|a été nommée d'après) (?P<b>"+NAME+r")$")),
 ('P144',re.compile(r"^(?:(?i:the|le|la) )?(?P<kind>"+KIND+r") (?P<a>"+NAME+r") (?i:was adapted from|is an adaptation of|est une adaptation de|a été adapté de|a été adaptée de|adapte) (?P<b>"+NAME+r")$"))
]
UNCERTAIN=re.compile(r"\b(?:not|never|perhaps|possibly|supposedly|allegedly|rumor|rumour|rumeur|probablement|hypoth[eè]se|jamais|aurait|serait|mythe|l[eé]gende|d[eé]menti|incorrect|faux|pas|ne)\b|\?",re.I)
def fold(s):return ' '.join(normalized(s).replace('’',"'").split())
def digest(s):return hashlib.sha256(s.encode('utf8')).hexdigest()
def identity(s):return 'L'+digest(fold(s))[:24]
def organization(url):
    return source_organization(url)

def sentences(html):
    soup=BeautifulSoup(html,'html.parser')
    for tag in soup(['script','style','nav','footer','header','aside','form','noscript','blockquote']):tag.decompose()
    blocks=soup.select('article p, main p, article li, main li')
    if not blocks:blocks=soup.select('p')
    out=[]
    for p in blocks[:250]:
        for sentence in re.split(r'(?<!\b[A-ZÀ-ÖØ-Þ]\.)(?<=[.!?])\s+(?=[A-ZÀ-ÖØ-Þ])',p.get_text(' ',strip=True)):
            sentence=' '.join(sentence.split()).rstrip('.!')
            if 12<=len(sentence)<=300:out.append(sentence)
    return out

def extract(html,url,now):
    if not valid_url(url):return []
    lines=sentences(html);found={}
    for line in lines:
        if UNCERTAIN.search(line):continue
        for prop,rule in RULES:
            match=rule.fullmatch(line)
            if not match:continue
            a,b,kind=match['a'],match['b'],fold(match['kind'])
            if (prop=='P138')!=('character' in kind or 'personnage' in kind):continue
            if not all(4<=len(x)<=65 for x in (a,b)) or fold(a)==fold(b):continue
            relevant=[x for x in lines if re.search(r'(?<!\w)'+re.escape(a)+r'(?!\w)',x,re.I)]
            if any(UNCERTAIN.search(x) for x in relevant):continue
            # Two distinct additional assertions, with the same exact subject.
            anchor=re.escape(a)
            creator_pattern=re.compile(r"^"+anchor+r" (?i:was created by|was written by|a été créé par|a été créée par|a été écrit par|a été écrite par|est signé par|est signée par) (?P<creator>"+NAME+r")$")
            year_pattern=re.compile(r"^"+anchor+r" (?i:first appeared in|was first published in|a fait sa première apparition en|est apparu pour la première fois en|est apparue pour la première fois en|a été publié pour la première fois en|a été publiée pour la première fois en) (?P<year>(?:18|19|20)\d{2})$")
            creators=[(m['creator'],x) for x in relevant if (m:=creator_pattern.fullmatch(x))]
            active=re.compile(r"^(?P<creator>"+NAME+r") (?:created|a créé) "+anchor+r"$")
            creators.extend((m['creator'],x) for x in relevant if (m:=active.fullmatch(x)))
            years=[(int(m['year']),x) for x in relevant if (m:=year_pattern.fullmatch(x))]
            # Deux assertions explicites dans une même phrase, sans confondre
            # date de création et date de première publication.
            combined=re.compile(r'^'+anchor+r', (?:created by|créé par|créée par) (?P<creator>'+NAME+r'), (?:first appeared in|was first published in|a fait sa première apparition en|a été publiée pour la première fois en|a été publié pour la première fois en) (?P<year>(?:18|19|20)\d{2})$')
            for x in relevant:
                m=combined.fullmatch(x)
                if m:
                    creators.append((m['creator'],x))
                    years.append((int(m['year']),x))
            if len({fold(x[0]) for x in creators})!=1 or len({x[0] for x in years})!=1:continue
            creator,cs=creators[0];year,ys=years[0]
            if len(creator)>65 or year>now.year or len({fold(a),fold(b),fold(creator)})!=3:continue
            # Canonical ID excludes author/year so divergent sources cannot yield
            # separate versions of the same story.
            key='direct-'+digest(prop+'|'+fold(a)+'|'+fold(b))[:24]
            if prop=='P138':
                hook=f"D'où vient le nom de {a} ?"
                fait=f"Le personnage {a} tient son nom de {b}."
                contexte=f"Sa création est signée {creator}."
                detail=f"Le personnage apparaît pour la première fois en {year}."
                question="Quel autre nom de personnage t'intrigue ?"
                theme='PERSONNAGES'
            else:
                hook=f"Et si {a} venait d'une autre œuvre ?"
                fait=f"« {a} » est une adaptation de « {b} »."
                contexte=f"Cette adaptation est signée {creator}."
                detail=f"Elle est publiée pour la première fois en {year}."
                question="Par quelle version commencerais-tu ?"
                theme='COULISSES'
            fact={'id':key,'topic':re.sub(r'[^a-z0-9]+','-',fold(a)).strip('-')[:50] or key,
                  'theme':theme,'hook':hook,'fait':fait,'contexte':contexte,'detail':detail,'question':question,
                  'url_source':url,'preuve_courte':f'Relation {prop}, auteur et première apparition/parution : {a} / {b} / {creator} / {year}.',
                  'type_preuve':'SOURCE_INSTITUTIONNELLE_CORROBOREE','controle_editorial':'DIRECT_CANDIDAT',
                  'controle_date_utc':now.isoformat(),'empreinte_page_sha256':digest(html),
                  'preuve_structuree':{'mode':'DIRECT','item':identity(a),'target':identity(b),'creator':identity(creator),
                  'propriete':prop,'subject_label':a,'target_label':b,'creator_label':creator,
                  'premiere_annee':year,'empreinte_assertions':digest('|'.join(map(fold,(line,cs,ys))))}}
            if valid_fact(fact):found[key]=fact
    return list(found.values())

def recheck_indexed(pending, html, url, now):
    """Relire les deux assertions dans une page déjà téléchargée."""
    from .decouverte_structuree import fact_from_row
    text=fold(BeautifulSoup(html,'html.parser').get_text(' ',strip=True))
    for key,rows in list(pending.items()):
        if any(organization(url)==organization(r['url_source']) for r in rows):
            continue
        meta=rows[-1].get('preuve_structuree') or {}
        subject=meta.get('subject_label')
        if not isinstance(subject,str) or not subject or fold(subject) not in text:
            continue
        fields={'ref':url,'prop':meta.get('propriete')}
        for field in ('item','target','creator'):
            fields[field]='https://www.wikidata.org/entity/'+str(meta.get(field,''))
            fields[field+'Label']=meta.get(('subject' if field=='item' else field)+'_label')
        proof=fact_from_row({k:{'value':v} for k,v in fields.items()},html,now)
        if proof and proof['id']==key:
            confirmed=corroborate([*rows,proof],now)
            if confirmed:
                yield confirmed


def affinities(links,visited,state):
    """Cibler des rapprochements vérifiables sans promouvoir les indices en preuves."""
    from urllib.parse import urlparse,unquote
    from collections import defaultdict
    from .decouverte import documentary_url
    def tokens(text):
        return set(re.findall(r'[a-z]{5,}',fold(text)))-set(
            'comic comics histoire dessin dessinee dessinée bande manga cartoon exhibitions collection collections exposition auteur auteurs chronologie edition editions accueil actualites agenda expositions permanente permanentes article cartoonist museum french about personnage personnages library congress archives index books original livre livres patrimoine'.split())
    domains=defaultdict(set)
    signals=defaultdict(set)
    for url,row in visited.items():
        if not documentary_url(url) or not isinstance(row,dict):continue
        if not isinstance(row.get('indices'),list):continue
        for hint in row['indices'][:3]:
            if isinstance(hint,dict) and isinstance(hint.get('noms'),list):
                for name in hint['noms'][:2]:
                    for word in tokens(str(name)):signals[word].add(organization(url))
    visual=defaultdict(set)
    book=read(state/'stock_photos_verifiees.json',{})
    for row in book.values() if isinstance(book,dict) else ():
        if not isinstance(row,dict) or row.get('statut')!='PRET':continue
        if not isinstance(row.get('medias'),list):continue
        for media in row['medias'][:5]:
            p=media.get('preuve') if isinstance(media,dict) else None
            if not isinstance(p,dict) or not p.get('url_commons'):continue
            for word in tokens(str(p.get('titre_commons',''))):visual[word].add(str(p['url_commons']))
    labels={}
    for link in links:
        url=link['url']
        words=tokens(str(link.get('titre',''))+' '+unquote(urlparse(url).path))
        labels[url]=words
        for word in words:domains[word].add(organization(url))
    scores={}
    for url,words in labels.items():
        other=organization(url)
        score=0
        if any(signals.get(w,set())-{other} for w in words):score+=6
        if any(2<=len(domains[w])<=3 for w in words):score+=2
        if any(len(visual.get(w,()))>=3 for w in words):score+=2
        if score:scores[url]=score
    return scores

def run(*,session,now,state=STATE,root=ROOT,fetch_html=None,limit=8,targeted=None):
    from .decouverte import html_get,editorial_links,documentary_url,documentary_link,saved_leads
    from .storytelling import editorial_eligible
    from .politique_editoriale import accepte
    annuaire=targeted is None and fetch_html is None and session is not None and limit>=4
    fetch_html=fetch_html or html_get
    state=__import__('pathlib').Path(state)
    path=state/'decouvertes.json'
    existing={f['id']:f for f in (read(path,{}) or {}).get('faits',[]) if valid_fact(f)}
    seed=(read(root/'banque_initiale.json',{}) or {}).get('faits',[])
    from .catalogue import curated_proofs
    registry=read(state/'programmes.json',{})
    if not isinstance(registry,dict) or not all(isinstance(v,dict) for v in registry.values()):
        raise ValueError('Registre invalide')
    used={v.get('fact_id') for v in registry.values() if v.get('etat') in
          ('PROGRAMME','EN_ATTENTE','EN_ATTENTE_MAJ','EXPIRE_INCERTAIN')}
    available=lambda f: editorial_eligible(f) and accepte(f) and f['id'] not in used
    reserve=sum(available(f) and (independent_proofs(f) or curated_proofs(f)) for f in [*seed,*existing.values()])
    report={'etat':'TERMINE','nouveaux':0,'pages':0,'candidats':0,'reserve_initiale':reserve,'erreurs':[]}
    automatic=sum(available(f) and independent_proofs(f) for f in existing.values())
    report['automatiques_initiaux']=automatic
    import preparation_privee as prive
    if prive.active():
        from .reserve_privee import disponibles
        libres=list(disponibles([*seed,*existing.values()],used,root=state.parent))
        reserve=len(libres)
        automatic=sum(independent_proofs(f) for f in libres)
        report['reserve_initiale']=reserve
        report['automatiques_initiaux']=automatic
    if (targeted is None and automatic>=30) or (not prive.active() and len(existing)>=250):
        report['etat']='RESERVE_SUFFISANTE' if automatic>=30 else 'PLAFOND_ARCHIVE'
        return report
    pendpath=state/'preuves_directes_candidates.json'
    pending=load_pending(read(pendpath,{}) or {},now)
    index_path=state/'preuves_candidates.json'
    indexed=load_pending(read(index_path,{}),now)
    tracker=read(state/'collecte_directe_etat.json',{}) or {}
    if not isinstance(tracker,dict):tracker={}
    if not isinstance(tracker.get('liens'),list):tracker['liens']=[]
    visited=tracker.get('visites',{})
    if not isinstance(visited,dict):visited={}
    links=saved_leads(read(state/'pistes_editoriales.json',{}))
    from autonomie.memoire import Memory
    memory=Memory(state/'autonomie.json',now)
    offset=tracker.get('position_annuaire',0)
    if type(offset) is not int or offset<0:offset=0
    # Un récit en attente ne doit jamais immobiliser la rotation des sources.
    if annuaire:
        from .renvois import explorer
        from autonomie.recherche import read_public
        refs,offset=explorer(seed,offset,read_public)
        links.extend(refs)
        report['renvois_institutionnels']=len(refs)
        report['annuaires']=sorted({r['annuaire'] for r in refs})
    known={x['url'] for x in links}
    ranked=memory.ranked_leads('DOCUMENTS',168)
    for link in links:
        link['priorite']=max(link['priorite'],ranked.get(link['url'],0))
    links.extend({'url':u,'priorite':weight} for u,weight in ranked.items() if u not in known)
    # Inclure les renvois inter-institutions déjà découverts avant toute nouvelle requête.
    known.update(ranked)
    links.extend({'url':u,'priorite':0} for u in tracker['liens']
                 if documentary_url(u) and u not in known)
    # Une piste en attente oriente la recherche vers un autre organisme.
    for link in links:
        text=fold(str(link.get('titre',''))+' '+link['url'].replace('-',' '))
        for rows in (*pending.values(),*indexed.values()):
            proof=rows[-1]
            meta=proof.get('preuve_structuree') or {}
            if organization(link['url']) in {organization(x['url_source']) for x in rows}:continue
            names=[fold(meta.get(k) or '') for k in ('subject_label','target_label')]
            hits=sum(len(n)>=4 and n in text for n in names)
            if hits:
                link['priorite']+=10*hits
                break
            if any(len(n.split())>1 and len(n.split()[-1])>=5 and
                   re.search(r'(?<!\w)'+re.escape(n.split()[-1])+r'(?!\w)',text) for n in names):
                link['priorite']+=4
                break
    queue=list(dict.fromkeys([*SOURCES.get('points_entree_editoriaux',[]),*(x.get('url') for x in links if isinstance(x,dict)),*(u for u in tracker['liens'] if documentary_url(u))]))
    queue=[u for u in queue if isinstance(u,str) and documentary_url(u)]
    def recent(u):
        try:
            age=now-dt.datetime.fromisoformat(visited[u]['date'])
            return dt.timedelta(0)<=age<dt.timedelta(hours=6 if visited[u].get('erreur') else 24*7)
        except (KeyError,TypeError,ValueError):return False
    # Les anciens sujets sont un répertoire de sources, jamais des preuves.
    # Une piste en attente peut porter sur un personnage secondaire du récit.
    for rows in pending.values():
        for candidate in rows:
            meta=candidate.get('preuve_structuree',{})
            labels={fold(str(meta.get(k) or '')) for k in ('subject_label','target_label','complement','creator_label')}
            for old in seed:
                url=old.get('url_source')
                if not documentary_url(url) or organization(url)==organization(candidate['url_source']):
                    continue
                text=fold(' '.join(str(old.get(k,'')) for k in ('fait','detail','contexte','hook')))
                if any(len(label)>=5 and re.search(r'(?<!\w)'+re.escape(label)+r'(?!\w)',text) for label in labels):
                    links.append({'url':url,'priorite':30})
                    if url not in queue:queue.append(url)
    queue=[u for u in queue if not recent(u)]
    if targeted is not None:
        # Un résultat de recherche reste une piste, jamais une preuve.
        queue=list(dict.fromkeys([u for u in targeted if documentary_url(u) and not recent(u)]+queue))
        links.extend({'url':u,'priorite':80} for u in targeted if documentary_url(u))
    import preparation_privee as prive
    if prive.active() and session is not None and targeted is None:
        from .parcours import archives
        # Une relecture par version de l'extracteur, puis délai ordinaire.
        for url in dict.fromkeys(archives(state.parent)):
            if visited.get(url,{}).get('parcours') and recent(url):continue
            if visited.get(url,{}).get('erreur') and recent(url):continue
            if url not in queue:queue.append(url)
            links.append({'url':url,'priorite':50})
    # Les pistes qualifiées passent avant les portails génériques au sein de chaque organisme.
    weights={}
    for link in links:
        if isinstance(link,dict) and isinstance(link.get('priorite'),(int,float)):
            url=link.get('url')
            weights[url]=max(weights.get(url,0),link['priorite'])
    matches=affinities(links,visited,state)
    def priority(u):
        # Un portail sans résultat ne doit pas monopoliser chaque rotation.
        record=visited.get(u)
        penalty=2 if isinstance(record,dict) and record.get('motif') in ('sans_texte','sans_signal') else 0
        return matches.get(u,0)+weights.get(u,0)+memory.score('DOCUMENTS',u)-penalty
    queue.sort(key=lambda u:-priority(u))
    # Domain round robin, not a long run of generic links from the same site.
    groups={}
    for u in queue:groups.setdefault(organization(u),[]).append(u)
    ordered=[]
    while any(groups.values()):
        for values in groups.values():
            if values:ordered.append(values.pop(0))
    from collections import Counter
    from .evenements import scan
    failures=Counter()
    events={k for k,rows in pending.items() if rows[-1].get('preuve_structuree',{}).get('mode')=='EVENEMENT'}
    report.update(accessibles=0,pages_avec_signaux=0,phrases=0,recoupements=0,
                  candidats_evenements=0,organismes_consultes=0)
    organisms=set()
    new_links=[r['url'] for r in links if r.get('annuaire')]
    signatures={(fold(f.get('fait','')),fold(f.get('contexte',''))) for f in [*seed,*existing.values()] if f.get('fait')}
    report['pistes_croisees_lues']=0
    # Une place pour un organisme jamais visité : les anciennes archives ne
    # peuvent pas monopoliser toutes les campagnes.
    if prive.active() and targeted is None:
        known_orgs={organization(u) for u in visited}
        novel=next((u for u in ordered if organization(u) not in known_orgs),None)
        if novel:
            ordered.remove(novel)
            ordered.insert(0,novel)
    def save_progress():
        write(pendpath,pending)
        write(state/'collecte_directe_etat.json',{'position_annuaire':offset,'visites':dict(list(visited.items())[-500:]),'liens':list(dict.fromkeys([*new_links,*(u for u in tracker.get('liens',[]) if documentary_url(u))]))[:250]})
        if report['nouveaux']:
            write(path,{'faits':list(existing.values())})
            if index_path.exists():write(index_path,indexed)
    for u in ordered[:max(0,min(12,limit))]:
        if report['nouveaux']>=3 or (targeted is None and automatic+report['nouveaux']>=30):break
        report['pages']+=1
        if u in matches:report['pistes_croisees_lues']+=1
        organisms.add(organization(u))
        try:html=fetch_html(u,session,12)
        except (requests.RequestException,ValueError,KeyError,TypeError) as exc:
            cause=type(exc).__name__
            code=getattr(getattr(exc,'response',None),'status_code',None)
            if code:cause+='_'+str(code)
            failures[cause]+=1
            visited[u]={'date':now.isoformat(),'erreur':True,'motif':cause}
            report['erreurs'].append(organization(u)+': '+cause)
            if prive.active():save_progress()
            continue
        lines=sentences(html)
        extra,trace=scan(lines,u,html,now)
        from .recoupement import paragraphes
        extra.extend(paragraphes(html,u,now))
        from .parcours import analyser
        extra.extend(analyser(html,u,now))
        trace['parcours']=1
        report['accessibles']+=1
        report['phrases']+=len(lines)
        report['pages_avec_signaux']+=bool(trace['signaux'])
        report['candidats_evenements']+=len(extra)
        visited[u]={'date':now.isoformat(),'erreur':False,'phrases':len(lines),**trace}
        children=editorial_links(html,u)[:8]
        new_links.extend(x['url'] for x in children)
        visited[u]['pistes']=len(children)
        # Links between authorized institutions are leads only, never evidence.
        for link in BeautifulSoup(html,'html.parser').select('article a[href], main a[href]')[:100]:
            target=documentary_link(u,link['href'])
            if documentary_url(target) and organization(target)!=organization(u):new_links.append(target)
        if indexed:
            for confirmed in recheck_indexed(indexed,html,u,now):
                if report['nouveaux']>=3 or (targeted is None and automatic+report['nouveaux']>=30):break
                key=confirmed['id']
                signature=(fold(confirmed['fait']),fold(confirmed['contexte']))
                if key in existing or signature in signatures:continue
                existing[key]=confirmed
                signatures.add(signature)
                indexed.pop(key)
                report['nouveaux']+=1
                visited[u]['candidat']=True
        direct=extract(html,u,now)
        if prive.active() and targeted is not None and (direct or extra or visited[u].get('candidat')):
            # Conserver uniquement les pages avec un fait/candidat, pas les pages de prospection.
            prive.conserver(html.encode(),u,nature='source_documentaire')
        if not (direct or extra or visited[u].get('candidat')):
            reason='sans_texte' if not lines else ('signal_incomplet' if trace['signaux'] else 'sans_signal')
            visited[u]['motif']=reason
            failures[reason]+=1
        for f in direct+extra:
            if report['nouveaux']>=3 or (targeted is None and automatic+report['nouveaux']>=30):break
            report['candidats']+=1
            visited[u]['candidat']=True
            if not valid_fact(f):
                failures['format_invalide']+=1
                continue
            if f['id'] in existing or (fold(f['fait']),fold(f['contexte'])) in signatures:
                failures['deja_connu']+=1
                continue
            remember(pending,f)
            if f['preuve_structuree'].get('mode')=='EVENEMENT':
                events.add(f['id'])
                continue
            rows=pending[f['id']]
            # All assertions must agree, including the additional narrative detail.
            if len({(fold(x['fait']),fold(x['contexte']),fold(x['detail'])) for x in rows})!=1:continue
            confirmed=None
            for old in rows[:-1]:
                if organization(old['url_source'])==organization(f['url_source']):continue
                confirmed=corroborate([old,f],now)
                if confirmed:break
            if not confirmed:continue
            existing[f['id']]=confirmed
            signatures.add((fold(f['fait']),fold(f['contexte'])))
            pending.pop(f['id'],None);report['nouveaux']+=1
        if prive.active():save_progress()
    # Examiner tout le lot avant promotion, y compris les contradictions tardives.
    for event_id in sorted(events):
        if report['nouveaux']>=3 or (targeted is None and automatic+report['nouveaux']>=30):break
        rows=pending[event_id]
        confirmed=corroborate(rows,now)
        if not confirmed:continue
        signature=(fold(confirmed['fait']),fold(confirmed['contexte']))
        if signature in signatures:continue
        existing[event_id]=confirmed
        signatures.add(signature)
        pending.pop(event_id)
        report['nouveaux']+=1
    for rows in pending.values():
        if len({(f['fait'],f['contexte'],f['detail']) for f in rows})>1:
            failures['contradiction']+=1
        elif len({organization(f['url_source']) for f in rows})<2:
            failures['seconde_source_absente']+=1
        else:failures['preuves_non_independantes_ou_plafond']+=1
    report.update(organismes_consultes=len(organisms),recoupements=report['nouveaux'],rejets=dict(failures))
    save_progress()
    report['pistes_a_recouper']=len(pending)
    return report
