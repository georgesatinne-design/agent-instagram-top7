"""Validation indépendante d'un vrai MP4 archivé, sans accès Buffer.

Ce contrôle n'est ni une génération complète d'un nouveau Réel ni une
validation artistique. Les anciens fichiers restent intacts.
"""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image
from reel_quality import inspect
from reel_review import verify_timeline

ROOT=Path(__file__).resolve().parent
RECEIPT=ROOT/'reels_state'/'2026-12-02.json'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def validate_bundle(receipt,root=ROOT,*,inspect_av=inspect):
    root=Path(root).resolve()
    video=(root/receipt['file']).resolve()
    if not video.is_relative_to(root/'public_media'/'reels_illyadera') or video.name!='reel.mp4':
        raise ValueError('Chemin vidéo non autorisé')
    if sha(video)!=receipt['sha256']:raise ValueError('Empreinte vidéo différente du reçu')
    folder=video.parent
    montage=json.loads((folder/'montage.json').read_text(encoding='utf8'))
    cover=folder/'cover.png';sheet=folder/'review.jpg'
    if sha(cover)!=montage['cover_sha256'] or sha(cover)!=receipt['montage']['cover_sha256']:
        raise ValueError('Couverture modifiée')
    if sha(sheet)!=montage['review']['contact_sheet_sha256'] or sha(sheet)!=receipt['montage']['review']['contact_sheet_sha256']:
        raise ValueError('Planche de contrôle modifiée')
    with Image.open(cover) as im:
        if im.format!='PNG' or im.size!=(1080,1920):raise ValueError('Couverture invalide')
        im.verify()
    with Image.open(sheet) as im:
        if im.format!='JPEG':raise ValueError('Planche de contrôle invalide')
        im.verify()
    review=verify_timeline(montage)
    if abs(montage['duration']-receipt['duration'])>.20:raise ValueError('Durées contradictoires')
    if not 0<=montage['thumbnail_offset_ms']<400:raise ValueError('Miniature hors couverture')
    av=inspect_av(video,receipt['duration'])
    return {'etat':'CONTROLE_TECHNIQUE_ARCHIVE','video':av,'timeline':review,
            'empreintes':'CONFORMES','limite':'Archive existante ; aucun nouveau rendu, aucune publication, aucune validation artistique.'}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    receipt=json.loads(RECEIPT.read_text(encoding='utf8'))
    result=validate_bundle(receipt)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
