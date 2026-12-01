"""Annexe A.2/A.3 : inventaire de l'exécution, y compris après un échec.
Un fichier présent ne signifie ni exactitude, ni qualité, ni autorisation.
"""
import argparse,json
from pathlib import Path
from reel_manual_trace import evidence
STEPS=[
 ('Brief',['plan/manifest.json']),
 ('Vérification',['plan/manifest.json','inventory.json']),
 ('Stratégie',['plan/attention_target.json']),
 ('Accroches',['render/hook_candidates.json','render/hook_contact_sheet.jpg']),
 ('Écriture',['plan/manifest.json','plan/scenario_comparison.json','render/editorial_self_review.json']),
 ('Voix et ressources',['render/voice_original.wav','render/voice_audit.json']),
 ('Storyboard',['render/direction.json','render/visual_geometry_measured.json']),
 ('Montage et son',['render/reel.mp4','render/mix.wav','render/captions.srt']),
 ('Contrôle',['render/validation_manual.json','render/review.jpg']),
 ('Livraison et publication',['render/reel.mp4','render/master_without_captions.mp4','render/mobile.mp4','render/captions.srt','render/cover.jpg','render/description.txt','render/export_contract.json']),
 ('Amélioration',['performance/observations.json','performance/experiment.json'])]
DELIVERABLES=[
 ('Recherche et références',['plan/manifest.json']),
 ('Potentiel et publics',['plan/attention_target.json']),
 ('Accroches alternatives',['render/hook_candidates.json','render/hook_contact_sheet.jpg']),
 ('Scénario et durée',['plan/manifest.json','render/attention_measured.json']),
 ('Ressources et droits',['render/production_dossier.json']),
 ('Storyboard et risques',['render/direction.json']),
 ('Spécification montage',['render/visual_geometry_measured.json']),
 ('Spécification sonore',['render/sound_design.json']),
 ('Sous-titres corrigés',['render/captions.srt']),
 ('Exports',['render/reel.mp4','render/master_without_captions.mp4','render/mobile.mp4','render/export_contract.json']),
 ('Couverture et description',['render/cover.jpg','render/description.txt']),
 ('Contrôles et limites',['render/validation_manual.json','render/manual_trace.json']),
 ('Hypothèses et expérience',['performance/experiment.json'])]
def audit(root):
    root=Path(root);cache={}
    def rows(items):
        result=[]
        for i,(label,names) in enumerate(items,1):
            present=[];missing=[]
            for name in names:
                if name not in cache:
                    try:cache[name]=evidence(root,name)
                    except (ValueError,OSError):cache[name]=None
                (present if cache[name] else missing).append(cache[name] if cache[name] else name)
            result.append({'id':i,'label':label,'state':'PIECES_PRESENTES_A_REVOIR' if not missing else 'PARTIEL' if present else 'NON_PRODUIT','evidence':present,'missing':missing})
        return result
    return {'annexe_A2':rows(STEPS),'annexe_A3':rows(DELIVERABLES),'publication_allowed':False,'human_review':False,'limit':'Inventaire de pièces liées à leurs empreintes; aucune validation de fond implicite, aucun résultat de performance inventé.'}
def main():
    a=argparse.ArgumentParser();a.add_argument('--root',type=Path,required=True);x=a.parse_args()
    x.root.mkdir(parents=True,exist_ok=True)
    (x.root/'execution_audit.json').write_text(json.dumps(audit(x.root),ensure_ascii=False,indent=2),encoding='utf8')
if __name__=='__main__':main()
