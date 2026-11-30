"""Contrôles communs avant toute publication d'une édition ACTUS."""
import re
from image_policy import caption_free
def check_news_plan(plan):
    subjects=plan.get('sujets') or []
    proofs=plan.get('preuves_images') or []
    if len(subjects)!=5 or len(proofs)!=5:raise ValueError('Cinq sujets et cinq preuves requis')
    urls=[s.get('url') for s in subjects]
    if len(set(urls))!=5 or not all(urls):raise ValueError('Actualités distinctes requises')
    if [p.get('article') for p in proofs]!=urls:raise ValueError('Correspondance sujet / image invalide')
    if len({p.get('sha256') for p in proofs})!=5 or any(not re.fullmatch(r'[0-9a-f]{64}',str(p.get('sha256',''))) for p in proofs):raise ValueError('Empreintes images invalides')
    if any(not p.get('notice') or not p.get('image_url') or not caption_free(p) for p in proofs):raise ValueError('Preuve image incomplète ou attribution requise')
    if len(plan.get('names') or [])!=6 or len(set(plan['names']))!=6:raise ValueError('Six pages distinctes requises')
    text=plan.get('text','')
    if not text or len(text)>2200 or re.search(r'https?://|(?im:^\s*(source|crédits?|visuels recadrés)\s*:)',text):raise ValueError('Légende ACTUS non conforme')
