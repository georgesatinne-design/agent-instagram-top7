"""Single active laboratory factory. No historical scene/graph renderer.
All encoded cuts are retained, never silently promoted to publishable.
"""
import argparse,json,subprocess
from pathlib import Path
from PIL import Image,ImageDraw
from reel_factory_media import ROOT,archives,regions,encode,need,read
from reel_documentary_compiler import write,build
from reel_recovery import atomic,sha
from reel_editorial_batch_v11 import inventory
from reel_editorial_portfolio import CYCLE,classify,REJECTED
from reel_portfolio_ledger import load
from reel_creative_v2 import ask
from reel_cinema_text_model import ask_text
from reel_director_staged import obj,arr,STR,enum,compact,stage
ERRORS=(ValueError,RuntimeError,OSError,TypeError,KeyError,StopIteration,subprocess.SubprocessError)
ENGINE='documentary-compiler-v1'
def choose(rows,category,excluded):
    result=[r for r in rows if r['status']=='QUALIFY' and r.get('records') and r.get('archives') and classify(r)==category and r['id'] not in excluded and r['id'] not in REJECTED]
    def rank(r):
        score=len(regions(r,ROOT))*3
        s=' '.join(r['seed'].get(k,'') for k in ('fait','contexte','detail')).lower()
        score+=sum(4 for word in ('inspir','refus','retourn','lecteur','incendie','anonym','malentendu','première','secret','inachev') if word in s)
        score-=10 if 's’appelait' in s else 0
        return score
    return sorted(result,key=lambda r:(-rank(r),r['id']))
def choose_by_editor(rows,out,judge=ask):
    if len(rows)<2:return rows
    items=[{'id':r['id'],'fact':r['seed']['fait'],'context':r['seed']['contexte'],'detail':r['seed']['detail'],'archive':[x['description'][:140] for x in r['archives'][:3]]} for r in rows[:5]]
    ids=[r['id'] for r in rows[:5]]
    try:
        v=stage(out,'editor','Choisis une vraie surprise culturellement transmissible et visuellement racontable, pas une biographie, date de naissance ou un pseudonyme banal. '+compact(items),obj({'selected':enum(ids),'reason':STR}),lambda x:need(x['reason'].strip(),'Choix sans raison'),judge=ask_text if judge is ask else judge,limit=220)
        return sorted(rows,key=lambda r:r['id']!=v['selected'])
    except ERRORS:return rows
def review(row,story,cut,timeline,movie,judge=ask):
    from reel_documentary_stage import W,H
    n=min(9,len(timeline));grid=Image.new('RGB',(270*3,504*3),'#21172e');d=ImageDraw.Draw(grid)
    samples=[(s['start']+s['end'])/2 for s in timeline]
    for s in timeline:
        if story['shots'][s['shot']]['kind']=='rotate':
            samples.extend([s['action_at'],min(s['end']-.05,s['action_at']+.66)])
    samples=sorted(samples)[:9]
    for i,t in enumerate(samples):
        path=cut/f'decoded_{i:02d}.jpg'
        subprocess.run(['ffmpeg','-v','error','-y','-ss',str(t),'-i',str(movie),'-frames:v','1','-vf','scale=270:480',str(path)],check=True,timeout=30)
        with Image.open(path) as im:grid.paste(im,(i%3*270,i//3*504+24))
        d.text((i%3*270+5,i//3*504+5),f'{t:.1f} s',fill='white')
    grid.save(cut/'encoded_review.jpg',quality=90)
    q=stage(cut/'visual_review','actual_movie','Examine sévèrement les images réellement encodées. La découverte est-elle montrée? Y a-t-il une progression, une hiérarchie, un cadrage lisible, une vraie révélation? Refuse photo répétée, PowerPoint, texte décoratif, source mal présentée, transformation manquante. Tu n’as pas entendu le son et ne peux certifier la qualité artistique. '+compact({'narration':story['narration'],'scenes':[{'voice':s['voice'],'action':story['shots'][s['shot']]['kind'],'intent':s['intent']} for s in story['scenes']]}),obj({'verdict':enum(['REVISE','REJECT','READY_FOR_HUMAN_REVIEW']),'problems':arr(STR,0,5),'reason':STR}),lambda x:need(bool(x['reason'].strip()) and (x['verdict']!='READY_FOR_HUMAN_REVIEW' or not x['problems']),'Verdict contradictoire'),images=[grid],judge=judge,limit=400)
    atomic(cut/'review_receipt.json',{'sha256':sha(movie),**q,'artistic_validated':False,'publication_allowed':False});return q
def subject(row,root,folder,judge=ask):
    from reel_documentary_voice import produce_voice
    from reel_documentary_stage import Stage
    from reel_manual import write_srt
    images=archives(row,root);reg=regions(row,root);folder.mkdir(parents=True,exist_ok=True)
    textjudge=ask_text if judge is ask else judge;last=None;feedback=''
    for i in range(1):
        cut=folder/('cut_'+str(i));cut.mkdir(exist_ok=True)
        try:
            story=write(row,reg,cut/'writing',textjudge,feedback);atomic(cut/'story.json',story)
            audio,timeline,duration,coverage=produce_voice(story,cut/'audio')
            stage_renderer=Stage(story,timeline,images,reg);audit=stage_renderer.audit()
            atomic(cut/'timeline.json',{'beats':timeline});write_srt(timeline,cut/'captions.srt')
            movie,meta=encode(stage_renderer,audio,duration,cut)
            atomic(cut/'delivery.json',{'engine':ENGINE,'id':row['id'],'sha256':sha(movie),'duration':duration,'voice':{'voice':'estelle','coverage':coverage,'sha256':sha(audio)},'visual_audit':audit,'source_entailment_validated':False,'artistic_validated':False,'publication_allowed':False,'export':meta})
        except ERRORS as exc:
            feedback=str(exc);atomic(cut/'failure.json',{'reason':feedback})
            raise
        last={'path':str(movie.relative_to(folder)),'sha256':sha(movie),'status':'UNREVIEWED_PREVIEW','publication_allowed':False}
        atomic(folder/'latest_cut.json',last)
        try:
            facts=stage(cut/'fact_review','check','Vérifie chaque phrase prononcée contre les seuls faits cités. Signale invention, promesse non tenue, contexte manquant, banalité ou implication trompeuse. '+compact({'facts':story['facts'],'narration':story['narration']}),obj({'problems':arr(STR,0,5),'reason':STR}),lambda x:need(x['reason'].strip(),'Revue vide'),judge=textjudge,limit=300)
            q=review(row,story,cut,timeline,movie,judge)
            issues=facts['problems']+q['problems']+story['writing_issues']+read(cut/'audio'/'voice_audit.json')['issues'];last['status']='REVISE' if issues else q['verdict'];atomic(folder/'latest_cut.json',last)
            if last['status']=='READY_FOR_HUMAN_REVIEW':return last
            feedback='; '.join(issues) or q['reason']
        except ERRORS as exc:
            atomic(cut/'review_error.json',{'reason':str(exc)});return last
    return last
def run_slot(root,out,index,judge=ask):
    ledger=load(out/'portfolio_ledger.json');done={x['slot'] for x in ledger['entries']};start=0
    while all(s in done for s in range(start,start+10)):start+=10
    slots=[s for s in range(start,start+10) if s not in done]
    if index>=len(slots):return
    slot=slots[index];category=CYCLE[slot%10];p=out/'cinema_report.json';report=read(p) if p.is_file() else {'attempts':[],'cuts':[],'publication_allowed':False}
    excluded={x['id'] for x in ledger['entries']}|{x['id'] for x in report['attempts']}
    rows=inventory(root);topics={r.get('topic') for r in rows if r['id'] in {x['id'] for x in report['cuts']}}
    candidates=choose([r for r in rows if r.get('topic') not in topics],category,excluded)
    # Prioritize the strongest annotated primary artwork over a generic
    # historical notice when both occupy the same portfolio category.
    if not candidates:
        report['attempts'].append({'id':None,'slot':slot,'category':category,'status':'RESEARCH_REQUIRED','reason':'Pas d’archive authentifiée pertinente'});atomic(p,report);return
    for row in candidates[:3]:
        folder=out/row['id'];entry={'id':row['id'],'slot':slot,'category':category}
        try:entry.update(subject(row,root,folder,judge))
        except ERRORS as exc:
            if (folder/'latest_cut.json').is_file():entry.update(read(folder/'latest_cut.json'))
            else:entry.update(status='REPAIR_REQUIRED',reason=str(exc)[:1400])
        report['attempts'].append(entry);atomic(p,report);print(json.dumps(entry,ensure_ascii=False),flush=True)
        if entry.get('path'):
            report['cuts'].append(entry.copy());atomic(p,report);return
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--out',type=Path,required=True);p.add_argument('--index',type=int,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True);run_slot(a.root,a.out,a.index)
if __name__=='__main__':main()
