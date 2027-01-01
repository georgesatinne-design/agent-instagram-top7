"""Prospection privée, à partir de relations structurées plutôt que d'un corpus HTML.

Les index Web/Wikidata ne fournissent que des pistes. Seuls les contrôles
documentaires existants peuvent créer un fait vérifié, et le module photos
reste seul responsable de la réserve publiable.
"""
import requests
from .catalogue import STATE, ROOT, read, write, valid_url, source_organization, independent_proofs
from .decouverte_structuree import ENDPOINT, UA, binding, label
from .decouverte import documentary_url, html_get
from .preuves_persistantes import load_pending

# Interroger une seule classe / relation à la fois, sans coûteux filtre
# regex sur toutes les références et sans télécharger un dump Wikidata.
RELATIONS=(('Q1114461','P138'),('Q1004','P144'),('Q8274','P144'),('Q14406742','P144'),('Q8274','P1433'),('Q1004','P1433'))
GROUPS=(
    ('www.citebd.org','www.bnf.fr','www.cbbd.be','www.institut-goscinny.org','www.tintin.com','www.dupuis.com'),
    ('www.loc.gov','cartoons.osu.edu','library.osu.edu','schulzmuseum.org','www.si.edu','www.ebsco.com'),
    ('tezukaosamu.net','kyotomm.jp','www.loc.gov','www.citebd.org','www.bnf.fr'),
)

def requete(category,prop,offset):
    if (category,prop) not in RELATIONS or type(offset) is not int or not 0<=offset<=600:
        raise ValueError('Requête hors périmètre')
    return """SELECT ?item ?itemLabel ?target ?targetLabel ?ref WHERE {
      { SELECT DISTINCT ?item ?target WHERE {
          ?item wdt:P31 wd:%s; wdt:%s ?target .
          FILTER(?item != ?target)
        } ORDER BY ?item ?target LIMIT 12 OFFSET %d }
      OPTIONAL { ?item p:%s ?statement . ?statement ps:%s ?target ; prov:wasDerivedFrom/pr:P854 ?ref . }
      SERVICE wikibase:label { bd:serviceParam wikibase:language "fr,en". }
    }"""%(category,prop,offset,prop,prop)

def lire_index(session,category,prop,offset):
    response=session.get(ENDPOINT,params={'query':requete(category,prop,offset),'format':'json'},
                         headers={'User-Agent':UA,'Accept':'application/sparql-results+json'},
                         timeout=(4,16),allow_redirects=False)
    response.raise_for_status()
    if response.status_code!=200:raise ValueError('Index indisponible')
    rows=response.json()['results']['bindings']
    if not isinstance(rows,list):raise ValueError('Résultat non structuré')
    return rows[:12]

def termes(subject,target):
    names=tuple(map(label,(subject,target)))
    return names if all(names) and names[0].casefold()!=names[1].casefold() else None

def recherches(names,prop,turn,excluded=()):
    if not names:return []
    scope=[]
    for group in GROUPS[turn%len(GROUPS):]+GROUPS[:turn%len(GROUPS)]:
        domains=[h for h in group if valid_url('https://'+h+'/') and
                 source_organization('https://'+h+'/') not in excluded]
        if domains:scope.append(domains)
    query=' '.join('"'+s+'"' for s in names)
    # Limiter côté moteur et filtrer aussi côté client. Les snippets ne sont
    # jamais lus comme des assertions documentaires.
    return [query+' ('+' OR '.join('site:'+host for host in domains)+')' for domains in scope[:2]]

def renouveler(memory,*,session=None,search=None,state=STATE,root=ROOT,extractor=None):
    """Au plus 1 requête d'index, 2 recherches ciblées et 5 pages utiles par cycle."""
    from .decouverte_directe import run
    from actus_9e_art.web_images import search_pages
    from autonomie.recherche import seek_relations
    from .catalogue import valid_fact
    from pathlib import Path
    state=Path(state);root=Path(root)
    session=session or requests.Session()
    search=search or (lambda q:search_pages(session,q))
    extractor=extractor or run
    cursor_path=state/'index_cible.json'
    journal=read(cursor_path,{}) or {}
    if not isinstance(journal,dict):journal={}
    step=journal.get('tour',0)
    if type(step) is not int or step<0:step=0
    # Ne pas immobiliser la prospection quand un sujet reste impossible à recouper.
    journal['tour']=step+1
    write(cursor_path,journal)
    pending={}
    for filename in ('preuves_directes_candidates.json','preuves_candidates.json'):
        pending.update(load_pending(read(state/filename,{}) or {},memory.now))
    candidates=[]
    for key,rows in sorted(pending.items()):
        meta=rows[-1].get('preuve_structuree',{})
        names=termes(meta.get('subject_label'),meta.get('target_label'))
        if names:
            candidates.append((names,meta.get('propriete'),{source_organization(r['url_source']) for r in rows}))
    fact_path=state/'decouvertes.json'
    before={f['id'] for f in (read(fact_path,{}) or {}).get('faits',[]) if valid_fact(f)}
    report={'index':'NON_INTERROGE','recherches':0,'pistes':0,'tour':step}
    urls=[]
    selected=None
    # Alterner recoupement et nouveaux sujets ; même un sujet sans résultat
    # ne peut monopoliser les créneaux suivants.
    from .notices import croiser, piste, SERIE
    import preparation_privee as prive
    # Une seule voie de recherche par tour. Priorité au corpus illustrable.
    if prive.active() and SERIE not in before and step>=journal.get('prochaine_notice',0):
        journal['prochaine_notice']=step+6
        write(cursor_path,journal)
        try:
            added=croiser(session,state)
            report.update(index='BNF_MET',nouveaux_faits=int(added))
        except (requests.RequestException,ValueError,SyntaxError) as exc:
            report.update(index='NOTICES_INDISPONIBLES',nouveaux_faits=0,cause_index=type(exc).__name__)
        journal['dernier']=report
        write(cursor_path,journal)
        return report
    if candidates and step%2==0:
        selected=candidates[(step//2)%len(candidates)]
        report['index']='RECOUPEMENT'
    else:
        turn=journal.get('rotation',0)
        journal['rotation']=turn+1
        write(cursor_path,journal)
        provider=('WIKIDATA','MAD','WIKIDATA','GCD')[turn%4]
        cat,prop=RELATIONS[(turn//2)%len(RELATIONS)]
        batch=(turn//(2*len(RELATIONS)))*12%600
        try:
            if provider!='WIKIDATA':
                pair=piste(session,provider,turn//4)
                if pair:
                    name,anchor=pair
                    anchor=('comics '+anchor if provider=='GCD' else anchor.removeprefix('[著]'))
                    names=termes(name,anchor)
                    if names:selected=(names,None,set())
                report['index']=provider if selected else 'INDEX_VIDE'
            else:
                rows=lire_index(session,cat,prop,batch)
                pairs=list(dict.fromkeys(names for r in rows if (names:=termes(binding(r,'itemLabel'),binding(r,'targetLabel')))))
                if pairs:
                    names=pairs[step%len(pairs)]
                    selected=(names,prop,set())
                    # Une notice déjà référencée par l'index économise une recherche.
                    # Elle doit toujours passer les mêmes contrôles documentaires.
                    for row in rows:
                        url=binding(row,'ref')
                        if termes(binding(row,'itemLabel'),binding(row,'targetLabel'))==names and documentary_url(url) and url not in urls:
                            urls.append(url)
                            memory.remember('DOCUMENTS',url,'https://www.wikidata.org/',10)
                report['index']='PISTES_STRUCTUREES' if selected else 'INDEX_VIDE'
        except (requests.RequestException,ValueError,TypeError,KeyError) as exc:
            report['index']='INDEX_INDISPONIBLE'
            report['cause_index']=type(exc).__name__
        if not selected and candidates:selected=candidates[step%len(candidates)]
    if selected:
        origin={'MAD':'https://mediaarts-db.artmuseums.go.jp/','GCD':'https://www.comics.org/'}.get(
            report['index'],'https://www.wikidata.org/')
        names,prop,excluded=selected
        for query in recherches(names,prop,step,excluded):
            report['recherches']+=1
            try:results=search(query)
            except (requests.RequestException,ValueError):
                report['echecs_recherche']=report.get('echecs_recherche',0)+1
                continue
            for url,title in results[:8]:
                if documentary_url(url) and source_organization(url) not in excluded:
                    if url not in urls:
                        urls.append(url)
                        memory.remember('DOCUMENTS',url,origin,10)
    else:
        # Source ciblée même si l'index structuré ne répond plus.
        report['recherches']=1
        seek_relations(memory,search)
        urls=memory.leads('DOCUMENTS',24)
    memory.save()
    report['pistes']=len(urls)
    # Checkpointer la rotation avant une lecture lente. Pas de relecture
    # d'archives/requête d'annuaire, ni conservation des pages rejetées.
    direct=extractor(session=session,now=memory.now,state=state,root=root,
                     limit=5,targeted=urls,fetch_html=lambda url,s,t:html_get(url,s,t,archive=False))
    after=[f for f in (read(fact_path,{}) or {}).get('faits',[]) if valid_fact(f)]
    report['nouveaux_faits']=sum(f['id'] not in before and independent_proofs(f) for f in after)
    report['decouverte_directe']=direct
    journal['dernier']=report
    write(cursor_path,journal)
    return report
