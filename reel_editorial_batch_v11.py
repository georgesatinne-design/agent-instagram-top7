"""Batch editorial factory. No subject-specific writing templates, no publication.
Inventory -> evidence qualification -> angle tournament -> screenplay -> independent
criticism -> visual handoff. Existing carousel text is evidence input, not a script.
Every rejected candidate remains inspectable; cache keys include code and evidence.
"""
import argparse,hashlib,json,re
from pathlib import Path
from collections import Counter
from urllib.parse import urlparse
from reel_director_staged import stage,obj,arr,enum,STR,compact,phase
from reel_creative_v2 import ask
from reel_recovery import atomic
from reel_voice_language import tokens
ROOT=Path(__file__).resolve().parent
VERSION='studio-editorial-recovery-v20'
THEMES=('HISTOIRE','PATRIMOINE','CLASSIQUE','COMICS','COULISSES','PERSONNAGES')
MECHANISMS=('contradiction','secret_documente','transformation','rivalite','innovation','consequence','demonstration')
ROLES=('hook','context','action','obstacle','reveal','proof','payoff')
MOVES=('inspect','compare','connect','timeline','transform','annotate','reveal','recap')
SCORES=('surprise','clarity','cultural_value','evidence','visual_potential','share_value','progression')
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def hash_object(x):return hashlib.sha256(compact(x).encode()).hexdigest()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def source_url(s):
    u=urlparse(s)
    return u.scheme=='https' and bool(u.netloc) and not u.username
def archive_index(root):
    out={}
    for directory in (root/'anecdotes_state/photos_authentiques',root/'reel_lab_cache/assets'):
        for p in directory.rglob('*'):
            if p.suffix.lower() in ('.jpg','.jpeg','.png','.webp') and p.is_file():out.setdefault(sha(p),str(p.relative_to(root)))
    return out
def inventory(root=ROOT):
    data=read(root/'anecdotes_auto/banque_initiale.json')['faits'];index=archive_index(root);rows=[]
    for f in data:
        fid=f['id'];need(re.fullmatch('[a-z0-9-]+',fid),'Invalid fact id')
        proof=root/'anecdotes_state/preuves'/ (fid+'.json')
        photos=root/'anecdotes_state/preuves_photos'/ (fid+'.json')
        reasons=[];verified=[];notes=[]
        if proof.is_file():
            p=read(proof)
            if p.get('id')==fid and source_url(p.get('url_source','')) and p.get('preuve_courte') and p.get('controle_editorial'):
                notes.append({'id':'P1','url':p['url_source'],'text':p['preuve_courte'],'status':'existing_editorial_record_not_full_source'})
            else:reasons.append('preuve documentaire invalide')
        else:
            # Reuse an existing editorial record, not a new factual verification.
            from anecdotes_auto.catalogue import valid_fact,curated_proofs
            if valid_fact(f) and f.get('controle_editorial') and f.get('controle_date_utc'):
                notes.append({'id':'P1','url':f['url_source'],'text':f['preuve_courte'],'status':'existing_editorial_record_not_full_source'})
                if curated_proofs(f):
                    for p in f['preuves_documentaires']:
                        if p['url']!=f['url_source']:notes.append({'id':'P'+str(len(notes)+1),'url':p['url'],'text':p['assertions'],'status':'existing_editorial_record_not_full_source'})
            else:reasons.append('preuve documentaire absente')
        seen=set()
        for proof_file in (photos,root/'reel_lab_cache/proofs'/(fid+'.json')):
            if not proof_file.is_file():continue
            for a in read(proof_file).get('photos',[]):
                h=a.get('sha256');u=a.get('url_commons','')
                if a.get('fact_id')!=fid or a.get('illustration_IA') is not False or not source_url(u) or h not in index or not a.get('pertinence'):continue
                if not a.get('licence','').lower().startswith(('domaine public','public domain','cc0')) or h in seen:continue
                seen.add(h)
                verified.append({'id':'A'+str(len(verified)+1),'sha256':h,'path':index[h],'url':u,'description':a.get('description',''),'relevance':a['pertinence'],'author':a.get('auteur',''),'licence':a['licence'],'role':a.get('role','')})
        if not verified:reasons.append('archive authentifiée et libre absente')
        rows.append({'id':fid,'theme':f['theme'],'topic':f.get('topic',fid.split('-')[0]),'seed':{k:f.get(k,'') for k in ('hook','fait','contexte','detail','preuve_courte','url_source')},'records':notes,'archives':verified,'status':'QUALIFY' if not reasons else 'RESEARCH','reasons':reasons})
    return rows

def select(rows,limit,previous=()):
    from reel_editorial_portfolio import plan
    return plan(rows,limit,previous)[0]

def audience_context(row):
    # Editorial hypothesis, not measured public awareness.
    familiar={'asterix','tintin','spirou','lucky','superman','spiderman','wonderwoman','peanuts','astro','blackjack'}
    key=row['id'].split('-')[0]
    return 'repère populaire probable : exploiter une surprise sur un univers familier sans supposer la connaissance du fait' if key in familiar else 'notoriété incertaine : introduire la découverte concrète et son enjeu universel avant le nom ou la date'

def context(row):
    # The existing summary is not a full historical source. Restrict generation
    # to the approved wording and explicitly flag external verification gaps.
    return {'id':row['id'],'seed':row['seed'],'records':row['records'],'archives':[{k:a.get(k,'') for k in ('id','url','description','relevance','author','licence','role')} for a in row['archives']]}
def angle_schema(ids):
    return obj({'angles':arr(obj({'mechanism':enum(MECHANISMS),'hook':STR,'question':STR,'discovery':STR,'cultural_value':STR,'share_recipient':STR,'share_reason':STR,'evidence_ids':arr(enum(ids),1,len(ids)),'visual_proof':STR,'risks':STR}),5,5),'selected':{'type':'integer','minimum':0,'maximum':4}})
def angle_validate(v,ids):
    a=v['angles'];need(len(a)==5 and len({x['mechanism'] for x in a})==5,'Cinq mécanismes réellement distincts')
    need(0<=v['selected']<5 and len({tuple(tokens(x['hook'])) for x in a})==5,'Accroches non comparables')
    for x in a:
        need(4<=len(tokens(x['hook']))<=24 and set(x['evidence_ids'])<=ids and all(x[k].strip() for k in ('question','discovery','cultural_value','share_recipient','share_reason','visual_proof','risks')),'Angle incomplet')
        need(not re.search(r"99\s*%|attendez la fin|personne ne connaît|vous n.allez jamais croire",x['hook'],re.I),'Clickbait artificiel')
def angle_tournament(out,base,ids,judge=ask):
    """Two bounded, checkpointed requests, then an independent selection.
    Five distinct mechanisms remain mandatory; never accept partial JSON.
    """
    allowed=list(MECHANISMS);angles=[]
    for group,count in enumerate((3,2),1):
        item=angle_schema(sorted(ids))['properties']['angles']['items']
        item['properties']['mechanism']=enum(allowed)
        schema=obj({'angles':arr(item,count,count)})
        def validate_group(value):
            a=value['angles']
            need(len(a)==count and len({x['mechanism'] for x in a})==count,'Mécanismes distincts dans le groupe')
            need(all(x['mechanism'] in allowed for x in a),'Mécanisme déjà utilisé')
            need(len({tuple(tokens(x['hook'])) for x in angles+a})==len(angles)+count,'Accroche déjà proposée')
            for x in a:
                need(4<=len(tokens(x['hook']))<=24 and bool(x['evidence_ids']) and set(x['evidence_ids'])<=ids,'Accroche ou preuve invalide')
                need(all(x[k].strip() for k in ('question','discovery','cultural_value','share_recipient','share_reason','visual_proof','risks')),'Angle incomplet')
                need(not re.search(r"99\\s*%|attendez la fin|personne ne connaît|vous n.allez jamais croire",x['hook'],re.I),'Clickbait artificiel')
        prompt=base+'\\n'+phase([5,124,132,133])+'\\nPropose exactement '+str(count)+' angles, chacun avec un mécanisme distinct parmi '+', '.join(allowed)+'. Champs explicatifs : 3 à 8 mots. Accroches : 4 à 24 mots. Pas de faits nouveaux. JSON complet uniquement. Accroches déjà utilisées : '+compact([x['hook'] for x in angles])
        result=stage(out,'angles_group_'+str(group),prompt,schema,validate_group,judge=judge,limit=2400 if count==3 else 1800)
        angles.extend(result['angles'])
        allowed=[m for m in allowed if m not in {a['mechanism'] for a in angles}]
    def validate_choice(v):
        need(type(v['selected']) is int and 0<=v['selected']<5 and v['why'].strip(),'Sélection invalide')
    choice=stage(out,'angle_choice',base+'\\nCompare les cinq propositions. Choisis la surprise documentée la plus claire, démontrable et originale. Pas de préférence pour un sujet banal. Justifie en une phrase. '+compact(angles),obj({'selected':{'type':'integer','minimum':0,'maximum':4},'why':STR}),validate_choice,judge=judge,limit=500)
    result={'angles':angles,'selected':choice['selected'],'selection_reason':choice['why']}
    angle_validate(result,ids)
    atomic(out/'angles.json',result)
    return result

def script_schema(ids,archives):
    return obj({'beats':arr(obj({'role':enum(ROLES),'text':STR,'evidence_ids':arr(enum(ids),1,len(ids)),'new_information':STR,'viewer_question':STR,'reward':STR,'visual_function':enum(MOVES),'archives':arr(enum(archives),1,min(3,len(archives))),'continuity_object':STR,'visual_claim':STR,'spoken_anchor':STR}),5,9),'ending':STR})
def script_validate(v,angle,ids,archives):
    beats=v['beats'];need(5<=len(beats)<=9 and beats[0]['role']=='hook' and beats[-1]['role']=='payoff','Structure narrative')
    need(beats[0]['text']==angle['hook'],'Accroche modifiée')
    need(any(b['role']=='reveal' for b in beats[1:-1]),'Révélation absente')
    seen=set();rewards=set();total=0
    for b in beats:
        words=tokens(b['text']);key=tuple(words);total+=len(words)
        need(4<=len(words)<=30 and key not in seen,'Phrase répétée ou trop dense');seen.add(key)
        need(bool(b['evidence_ids']) and bool(b['archives']) and set(b['evidence_ids'])<=ids and set(b['archives'])<=archives and set(b['archives'])<=set(b['evidence_ids']),'Preuve visuelle non citée')
        need(all(b[k].strip() for k in ('new_information','viewer_question','reward','continuity_object','visual_claim','spoken_anchor')),'Unité sans fonction')
        new=tuple(tokens(b['new_information']))
        need(new not in rewards or b['role']=='payoff','Information répétée');rewards.add(new)
        a=tokens(b['spoken_anchor']);need(len(a)==1 and words.count(a[0])==1,'Ancre parlée ambiguë')
    need(65<=total<=145 and v['ending'].strip(),'Durée ou conclusion')
def critic_schema():
    return obj({'verdict':enum(('ACCEPT_DRAFT','REWRITE','RESEARCH','REJECT')),'scores':obj({k:{'type':'integer','minimum':0,'maximum':5} for k in SCORES}),'problems':arr(obj({'beat':{'type':'integer','minimum':0,'maximum':9},'issue':STR,'repair':STR}),0,9),'evidence_limits':STR,'reason':STR})
def critic_validate(v):
    need(v['verdict'] in ('ACCEPT_DRAFT','REWRITE','RESEARCH','REJECT') and all(isinstance(v['scores'][k],int) and 0<=v['scores'][k]<=5 for k in SCORES),'Critique invalide')
    need(v['reason'].strip() and v['evidence_limits'].strip(),'Limites de la critique absentes')
    if v['verdict']=='ACCEPT_DRAFT':
        need(not v['problems'] and min(v['scores'].values())>=3 and sum(v['scores'].values())>=27,'Acceptation incompatible avec critique')
def process(row,out,judge=ask):
    out.mkdir(parents=True,exist_ok=True)
    evidence=context(row);ids={x['id'] for x in row['records']+row['archives']};archive_ids={x['id'] for x in row['archives']}
    code=sha(Path(__file__));base='Version '+VERSION+' code '+code+'; preuves '+compact(evidence)
    base+='\nExigences du propriétaire : pas de diaporama, pas de narration scolaire; une découverte visuelle explicite, une preuve citée par unité et des archives associées aux assertions, pas de simple date.\nPublic novice : '+audience_context(row)+'\nLes résumés existants ne sont pas un texte à lire. Une photographie de contexte ou un portrait ne prouve pas une assertion historique; annoncer son rôle de contexte, et citer la notice factuelle correspondante. Faits extradiégétiques, histoire de création ou technique démontrable uniquement. N’invente jamais une citation, une intention, un chiffre, un lien causal ni une preuve. Les notices résumées ne prouvent pas les détails absents.'
    from reel_compact_editorial import tournament,write
    angles=tournament(out,base,ids,archive_ids,judge)
    from reel_compact_editorial import STRUCTURES
    order=[angles['selected']]+[i for i in range(len(angles['angles'])) if i!=angles['selected']]
    failures=[]
    for index in order[:3]:
        angle=angles['angles'][index];folder=out/('angle_'+str(index))
        structure=angles['structure'] if index==angles['selected'] else 'direct'
        try:
            script=write(folder,base,angle,structure,ids,archive_ids,judge)
            for attempt in range(2):
                critique=stage(folder,'critic_'+str(attempt),base+'\nCritique indépendante du scénario : '+compact(script)+'\nRecherche affirmation non étayée, interprétation de fiction présentée comme fait, faux suspense, répétition, intrigue scolaire, archive de contexte confondue avec preuve. RESEARCH si dossier insuffisant; REWRITE pour rédaction réparable; REJECT si angle banal. ACCEPT_DRAFT est seulement une admission en vérification, jamais publication.',critic_schema(),critic_validate,judge=judge,limit=850)
                if critique['verdict']!='REWRITE' or attempt==1:break
                script=write(folder,base,angle,structure,ids,archive_ids,judge,feedback=critique['problems'])
            if critique['verdict']=='ACCEPT_DRAFT':
                status='DRAFT_REQUIRES_SOURCE_AND_ART_REVIEW';break
            failures.append({'angle':index,'reason':critique['verdict'],'detail':critique['reason']})
            if critique['verdict']=='RESEARCH':
                # Missing evidence must be investigated, never patched by invention.
                atomic(out/'editorial_repairs.json',failures)
                raise ValueError('RESEARCH : '+critique['reason'])
        except (ValueError,RuntimeError,OSError,KeyError,TypeError) as exc:
            if str(exc).startswith('RESEARCH :'):raise
            failures.append({'angle':index,'reason':str(exc)[:700]})
        finally:atomic(out/'editorial_repairs.json',failures)
    else:raise ValueError('Aucun scénario admissible après changement d’angle : '+compact(failures))
    angles={**angles,'selected':index,'structure':structure}
    handoff={'version':VERSION,'fact_id':row['id'],'status':status,'evidence_fingerprint':hash_object(evidence),'angle':angle,'angles':angles,'script':script,'critique':critique,'archives':row['archives'],'source_records':row['records'],'visual_contract':{'persistent_objects':True,'exact_spoken_anchors':True,'verify_claim_region_and_entity':True,'no_slide_per_sentence':True,'safe_area_and_non_regression':True},'publication_allowed':False,'artistic_validated':False,'source_entailment_validated':False}
    atomic(out/'handoff.json',handoff);return handoff
def run(root,out,limit,judge=ask,inventory_only=False):
    out.mkdir(parents=True,exist_ok=True)
    rows=inventory(root);atomic(out/'inventory.json',{'version':VERSION,'counts':dict(Counter(r['status'] for r in rows)),'rows':rows})
    if inventory_only:return
    results=[];previous=[]
    for row in rows:
        p=out/row['id']/'handoff.json'
        if p.is_file():
            old=read(p)
            if old.get('version')==VERSION and old.get('evidence_fingerprint')==hash_object(context(row)):
                previous.append(row['id']);results.append({'id':row['id'],'status':old['status'],'reused':True})
    from reel_portfolio_ledger import load,next_plan
    ledger=out/'portfolio_ledger.json'
    if not ledger.is_file():atomic(ledger,load(root/'reel_reference/portfolio_ledger.json'))
    selected,portfolio=next_plan(rows,load(ledger),limit,previous)
    atomic(out/'portfolio_plan.json',portfolio)
    for row in selected:
        try:
            h=process(row,out/row['id'],judge);results.append({'id':row['id'],'status':h['status'],'reused':False})
        except (ValueError,RuntimeError,OSError,KeyError,TypeError) as e:
            results.append({'id':row['id'],'status':'RETRY_OR_RESEARCH','reason':str(e)[:800]})
        finally:atomic(out/'batch_report.json',{'version':VERSION,'results':results,'publication_allowed':False})
    atomic(out/'batch_report.json',{'version':VERSION,'results':results,'publication_allowed':False})
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--out',type=Path,required=True);p.add_argument('--limit',type=int,default=6);p.add_argument('--inventory-only',action='store_true');x=p.parse_args()
    need(1<=x.limit<=20,'Bounded batch size');run(x.root,x.out,x.limit,inventory_only=x.inventory_only)
if __name__=='__main__':main()
