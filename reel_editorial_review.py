"""Révision structurée avant réalisation (§19–22,26,27,93,126–141).
Les alertes sont des indices, jamais un verdict psychologique ni une lecture d'image.
"""
import json
from pathlib import Path
from PIL import Image,ImageOps,ImageDraw
from reel_sync_story import tokens
from reel_editorial_decisions import attention_report

def review_manifest(m):
    blocking=[];notes=[];rows=[]
    assets={a['id']:a for a in m['assets']}
    seen=set(); delivered=set()
    contract=m.get('claim_contract',{})
    original={x['id']:x for x in contract.get('claims',[])}
    for i,b in enumerate(m['beats']):
        role=b['role'];claim=b.get('claim_id');v=b['visual']
        ids=v['comparison']['assets'] if v['mode']=='comparison' else [v['asset']]
        question=(i==0 and contract.get('opening_question'))
        if contract:
            if i==0 and question and contract.get('answer_claim')!=claim:
                blocking.append({'plan':1,'code':'QUESTION_SANS_REPONSE_LIEE'})
            if i==1 and contract.get('opening_question') and claim!=contract.get('answer_claim'):
                blocking.append({'plan':2,'code':'REPONSE_RETARDEE'})
            if claim in original and i>0 and original[claim].get('wordings') and b['text'] not in original[claim]['wordings']:
                blocking.append({'plan':i+1,'code':'FORMULATION_NON_ANNOTEE'})
            if claim in original and set(b['proof'])!=set(original[claim]['proof']):
                blocking.append({'plan':i+1,'code':'PREUVE_MODIFIEE'})
            if not claim or claim not in original:
                blocking.append({'plan':i+1,'code':'ASSERTION_INCONNUE'})
            elif not set(original[claim]['requires'])<=delivered:
                blocking.append({'plan':i+1,'code':'PREREQUIS_ABSENT'})
            elif not question:delivered.add(claim)
            if any(claim not in assets[aid].get('claim_ids',[]) for aid in ids):
                blocking.append({'plan':i+1,'code':'ARCHIVE_NON_RELIEE'})
        if role in ('hook','reveal','payoff') and b['asset_function']!='proof':
            blocking.append({'plan':i+1,'code':'PREUVE_INDISPENSABLE_ABSENTE'})
        sig=tuple(tokens(b['information']))
        if sig in seen:notes.append({'plan':i+1,'code':'REPETITION_A_REVOIR'})
        seen.add(sig)
        if len(b['text'].split())>24:notes.append({'plan':i+1,'code':'PHRASE_DENSE','action':'Relire et scinder si nécessaire, sans ajouter de fait.'})
        rows.append({'plan':i+1,'claim':claim,'assets':ids,'why_keep':b['information'],
                     'removal_test':'A_REVOIR_PAR_LECTURE','visual_evidence':b.get('visual_evidence_level','non_evalue'),
                     'focal':b['focal'],'risk':b['risk'],'perceptual_review':False})
    if contract and set(original)-delivered:
        blocking.append({'code':'ASSERTIONS_MANQUANTES','ids':sorted(set(original)-delivered)})
    notes.extend(attention_report(m)['warnings'])
    return {'blocking':blocking,'warnings':notes,'plans':rows,'publication_allowed':False,
            'limit':'Vérification des liens et du déroulé déclarés; pas de compréhension perceptuelle ni de jugement artistique automatique.'}

def hook_contact_sheet(m,images,out,draw):
    """Render actual opening candidates on phone-sized frames; no synthetic image.
    Only candidates with an explicitly linked archive are eligible for this comparison.
    """
    from copy import deepcopy
    import hashlib
    out=Path(out);rows=[];thumbs=[];seen={}
    catalog={a['id']:a for a in m['assets']}
    for h in m['editorial']['hooks']:
        aid=h.get('asset')
        if aid not in images:
            rows.append({'id':h['id'],'status':'NON_COMPOSE','reason':'Pas d’archive attribuée à cette variante'})
            continue
        b=deepcopy(m['beats'][0])
        b['visual']={'mode':'proof_hook','asset':aid,'crop':None,'headline':h['screen'],'translation':''}
        b['captions']=[]
        hook={**m['hook'],'benefit':h['screen']}
        try:
            frame=draw(b,0,images,hook,True)
            f=out/('hook_'+h['id']+'.jpg');frame.save(f,quality=92)
            pixel_hash=hashlib.sha256(frame.tobytes()).hexdigest()
            same=seen.get(pixel_hash)
            if not same:
                seen[pixel_hash]=h['id'];thumbs.append((h['id'],ImageOps.contain(frame,(270,480))))
            rows.append({'id':h['id'],'status':'COMPOSE','file':f.name,'selected':h['selected'],'same_composition_as':same,'pixel_sha256':pixel_hash,
                         'assessment':'mise en page vérifiée; intérêt et compréhension à revoir'})
        except ValueError as exc:
            rows.append({'id':h['id'],'status':'ECHEC_COMPOSITION','selected':h['selected'],'reason':str(exc)})
    # Hand-authored pilot hooks may not provide asset IDs: keep a truthful fallback.
    if not thumbs:
        thumbs=[('ACTUEL',ImageOps.contain(Image.open(out/'plan_01.jpg').convert('RGB'),(270,480)))]
    sheet=Image.new('RGB',(810,510*((len(thumbs)+2)//3)), '#30143F')
    dr=ImageDraw.Draw(sheet)
    for i,(label,im) in enumerate(thumbs):
        x,y=(i%3)*270,(i//3)*510;sheet.paste(im,(x,y+30));dr.text((x+10,y+8),label,fill='white')
    sheet.save(out/'hook_contact_sheet.jpg',quality=92)
    (out/'hook_candidates.json').write_text(json.dumps({'candidates':rows,'distinct_compositions':len(seen),'human_review':False,'publication_allowed':False},ensure_ascii=False,indent=2),encoding='utf8')
    return rows
