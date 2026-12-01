"""Traçabilité du manuel : aucune conformité déduite d'un champ ou d'un fichier seul."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REGISTRY = ROOT / 'reel_reference' / 'manual_sections.json'
STATES = {'A_VERIFIER', 'DOCUMENTE', 'CONTROLE_PARTIEL', 'CONTROLE_AUTO', 'REVUE_HUMAINE', 'NON_APPLICABLE'}

def load_registry():
    data = json.loads(REGISTRY.read_text(encoding='utf8'))
    if [r['id'] for r in data['sections']] != list(range(1,161)):
        raise ValueError('Les 160 sections doivent être présentes et ordonnées')
    return data

def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()

def evidence(out, name):
    root = Path(out).resolve()
    p = (root / name).resolve()
    if not p.is_relative_to(root) or not p.is_file() or p.stat().st_size == 0:
        raise ValueError('Preuve absente ou hors dossier : '+name)
    return {'file': str(p.relative_to(root)), 'sha256': digest(p), 'bytes': p.stat().st_size}

def verify_evidence(out, record):
    try:
        return evidence(out, record['file']) == record
    except (ValueError, KeyError, OSError, TypeError):
        return False

def trace(out, phase, artifacts=()):
    """Inventaire lié aux fichiers réels; ne déclare jamais une validation artistique."""
    if phase not in ('brief','rendered'):
        raise ValueError('Phase inconnue')
    out = Path(out)
    data = load_registry()
    proofs = {name:evidence(out,name) for name in artifacts}
    # Association limitée à la présence de pièces documentaires, non à leur vérité.
    groups = {
        'production_dossier.json': (8,10,11,24,26,118,120,127,128),
        'direction.json': (24,39,43,47,49,54,138,142,143,144,145),
        'attention_target.json': (1,2,3,4,5,120,126,127,129,131,132,134,136,138,139,140,141),
        'attention_measured.json': (126,127,129,130,131,138,139,140,141),
        'captions.srt': (58,59,60,61),
        'validation_manual.json': (94,97),
        'cover.jpg': (98,),
        'review.jpg': (91,94,),
        'storyboard_preview.jpg': (24,26,48,92,98),
        'editorial_self_review.json': (14,19,20,21,22,26,27,93,126,127,128,129,138,140,141),
        'hook_candidates.json': (17,18,120,121,122,124),
        'hook_contact_sheet.jpg': (18,92,120,124),
        'visual_geometry_target.json': (26,43,47,48,49,58,138,139),
        'visual_geometry_measured.json': (26,43,47,48,49,58,94,138,139),
        'visual_reading.json': (47,48,49,64,138),
        'visual_revision_target.json': (27,43,48,58,92,138,140),
        'visual_revision_measured.json': (27,43,48,58,94,138,140),
        'last_frame.jpg': (94,95),
        'master_without_captions.mp4': (96,),
        'export_contract.json': (95,96),
        'voice_original.wav': (69,96),
        'voice_audit.json': (15,20,64,69,143),
        'voice_comparison.json': (15,20,69,77),
        'manifest_used.json': (11,14,24,26,118),
        'mix.wav': (69,96),
        'sfx.wav': (75,96),
    }
    sections=[]
    for row in data['sections']:
        refs=[proofs[name] for name,ids in groups.items() if row['id'] in ids and name in proofs]
        sections.append({'id':row['id'],'requirement':row['requirement'],
                         'state':'DOCUMENTE' if refs else 'A_VERIFIER',
                         'evidence':refs,'review_required':True})
    report={'source_sha256':data['source_sha256'],'phase':phase,'sections':sections,
            'artifacts':proofs,'documented':sum(r['state']=='DOCUMENTE' for r in sections),
            'validated':0,'publication_allowed':False,
            'limitation':'Présence et empreinte des pièces uniquement; pertinence, droits, rendu et mesures à vérifier.'}
    target=out/'manual_trace.json'
    tmp=target.with_suffix('.tmp')
    tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    tmp.replace(target)
    return report
