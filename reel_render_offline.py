"""Rendu de contrôle intégral d'un sujet archivé, sans Buffer ni écriture de reçus."""
import argparse
import json
from pathlib import Path
from anecdotes_auto.catalogue import bank,fingerprint
from reels_illyadera import ROOT,source_files,scene_script,load_voice,synthesize,run,inspect_video,sha
from reel_studio import render_video
from reel_quality import inspect
from reel_review import verify_timeline

DAY='2026-12-02'
FIXTURE=ROOT/'tests'/'fixtures'/'reel_krazykat_20261202.json'

def archived_input():
    record=json.loads(FIXTURE.read_text(encoding='utf8'))
    if record.get('date')!=DAY:raise ValueError('Archive de contrôle incohérente')
    fact=next(f for f in bank() if f['id']==record['fact_id'])
    if fingerprint(fact)!=record['empreinte_fait']:raise ValueError('Fait archivé modifié')
    return source_files(record),fact

def generate(output):
    output=Path(output).resolve()
    if not output.is_relative_to(ROOT/'sorties') or output==ROOT/'sorties':
        raise ValueError('Le rendu de contrôle doit rester sous sorties/')
    files,fact=archived_input()
    output.mkdir(parents=True,exist_ok=True)
    dest=output/'reel.mp4'
    duration=render_video(files,fact,dest,root=ROOT,lines=scene_script(fact),
        voice=load_voice(),synthesize=synthesize,run=run,inspect=inspect_video,
        profile='A',archived_only=True)
    montage=json.loads((output/'montage.json').read_text(encoding='utf8'))
    timeline=verify_timeline(montage)
    av=inspect(dest,duration)
    if sha(output/'cover.png')!=montage['cover_sha256'] or sha(output/'review.jpg')!=montage['review']['contact_sheet_sha256']:
        raise ValueError('Contrôles de rendu incohérents')
    result={'etat':'NOUVEAU_RENDU_TECHNIQUE','fact_id':fact['id'],
            'video':av,'timeline':timeline,'sha256':sha(dest),
            'archive_count':montage['archive_count'],'shots':montage['shots'],
            'limite':'Sujet historique ; archives locales ; aucune publication ni validation artistique humaine.'}
    (output/'rapport.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    return result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(generate(args.output),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
