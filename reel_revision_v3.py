"""One bounded perceptual revision of an actual master, not merely a report.
Retains exact spoken story, facts and authenticated assets; does not certify taste."""
import argparse,json
from pathlib import Path
from copy import deepcopy
from PIL import Image
from reel_recovery import atomic,sha
from reel_creative_v2 import validate_plan,contact_sheet,ROOT
from reel_director_staged import stage,storyboard_schema,compile_shots,compact
from reel_semantic_render import assets_for
from reel_voice_checkpoint import exact_voice_for_revision
from reel_film_v2 import render_film
from reel_manual import need
def invariant(plan):
    return [(b['text'],b['role'],b['claims'],b['purpose'],b['emotion'],b['reward']) for b in plan['beats']]
def revise(data,render,out):
    review=json.loads((render/'perceptual_review.json').read_text())
    need(review['master_sha256']==sha(render/'reel_a_evaluer.mp4'),'Critique d’un autre master')
    verdict=review['model_response'];need(verdict.get('decision') in ('REVISE','A_VISIONNER'),'Verdict invalide')
    out.mkdir(parents=True,exist_ok=True)
    if verdict['decision']!='REVISE':
        atomic(out/'revision_status.json',{'state':'PAS_DE_REVISION_DEMANDEE','artistic_validated':False,'publication_allowed':False});return False
    candidate=deepcopy(data);brief=candidate['brief'];plan=candidate['plan'];original=invariant(plan)
    _,images=assets_for(brief);claims={c['id']:c for c in brief['claims']}
    style=json.loads((ROOT/'reel_reference/style_calibration.json').read_text())['principles']
    defects=verdict.get('defects',[])
    # Repair at most two identified beats. A critique without a valid target
    # stays unresolved; no arbitrary camera move just to produce a revision.
    changes=[];used=set()
    for defect in defects:
        if len(changes)>=2:break
        if not isinstance(defect,dict):continue
        index=defect.get('beat')
        if type(index)!=int or not 1<=index<=len(plan['beats']) or index in used:continue
        used.add(index);beat=plan['beats'][index-1]
        allowed=sorted({r for cid in beat['claims'] for r in claims[cid]['regions']})
        regions={r:brief['regions'][r] for r in allowed}
        sheet=contact_sheet({**brief,'regions':regions},images)
        prompt=("Corrige uniquement le montage de cette unité. Le récit, les preuves et les mots prononcés restent identiques. "
            "Ne propose pas de zoom décoratif. Préfère une composition évolutive, une preuve agrandie, une relation ou une révélation. "
            "1 à 3 plans, premier anchor=start, autres ancres mots uniques. Pour graphic_kind scene: hold, other_region admissible, graphic_anchor mot unique du dévoilement, graphic_text 1–4 mots réellement dits, text_anchor dernier mot, relation none/link, entry fade/slide. Pour focus: sous-région incluse. Pour emphasis: mots du récit; second_proof: compare. Sinon none. sound_anchor start ou mot unique.\n"
            +compact({'beat':beat,'defect':defect,'regions':regions,'style':style}))
        try:
            raw=stage(out,f'revise_beat_{index}',prompt,storyboard_schema(allowed),lambda x:compile_shots(x,beat,brief),images=[sheet],limit=550)
            revised=compile_shots(raw,beat,brief)
            if revised==beat['shots']:continue
            previous=beat['shots'];beat['shots']=revised
            try:
                validate_plan(brief,plan)
                exact_voice_for_revision(brief,plan,render,out)
            except (ValueError,TypeError,KeyError,StopIteration,OSError):
                beat['shots']=previous;continue
            changes.append({'beat':index,'defect':defect,'before':previous,'after':revised})
        except (ValueError,RuntimeError,KeyError,TypeError,OSError):continue
    need(invariant(plan)==original,'Révision narrative non autorisée')
    atomic(out/'revision_status.json',{'state':'A_RENDRE' if changes else 'AUCUNE_CORRECTION_ADMISSIBLE','changes':changes,'unresolved_defects':defects,'artistic_validated':False,'publication_allowed':False})
    if not changes:return False
    source,shots,duration,audit=exact_voice_for_revision(brief,plan,render,out)
    candidate['revision_of']=sha(render/'reel_a_evaluer.mp4')
    atomic(out/'director_plan.json',candidate)
    render_film(candidate,images,source,shots,duration,audit,out)
    atomic(out/'revision_status.json',{'state':'MASTER_REVISE_A_REEXAMINER','changes':changes,'unresolved_defects':defects,'artistic_validated':False,'publication_allowed':False})
    return True
def main():
    a=argparse.ArgumentParser();a.add_argument('--plan',type=Path,required=True);a.add_argument('--render',type=Path,required=True);a.add_argument('--out',type=Path,required=True);x=a.parse_args()
    revise(json.loads(x.plan.read_text()),x.render,x.out)
if __name__=='__main__':main()
