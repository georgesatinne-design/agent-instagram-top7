"""Critique of frames decoded from the produced MP4, not a fictional viewer.
A vision model cannot certify audio expression. Human four-mode review remains required.
"""
import argparse,json,subprocess,tempfile
from pathlib import Path
from PIL import Image,ImageDraw
from reel_creative_v2 import ask
from reel_recovery import atomic,sha
from reel_information_graphics import graphic_times
def main():
    a=argparse.ArgumentParser();a.add_argument('--plan',type=Path,required=True);a.add_argument('--render',type=Path,required=True);x=a.parse_args()
    plan=json.loads(x.plan.read_text());out=x.render;video=out/'reel_a_evaluer.mp4'
    report=json.loads((out/'technical_report.json').read_text());data=json.loads((out/'timeline.json').read_text())
    times=sorted(set([0.,.5,1.,2.]+[(c['start']+c['end'])/2 for c in data['clips']]+[t for c in data['clips'] for at in graphic_times(c.get('graphic')) for t in (max(c['start'],at-.1),min(c['end']-.001,at+.3))]))
    images=[]
    with tempfile.TemporaryDirectory() as td:
        for i,t in enumerate(times):
            path=Path(td)/f'{i}.jpg'
            subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',str(video),'-frames:v','1','-vf','scale=270:480','-y',str(path)],check=True,timeout=20)
            with Image.open(path) as im:images.append(im.convert('RGB'))
    sheets=[]
    for start in range(0,len(images),9):
        chunk=images[start:start+9];sheet=Image.new('RGB',(810,510*((len(chunk)+2)//3)),'#222222');d=ImageDraw.Draw(sheet)
        for i,im in enumerate(chunk):
            x0,y0=i%3*270,i//3*510;sheet.paste(im,(x0,y0+30));d.text((x0+8,y0+8),f'{times[start+i]:.2f}s',fill='white')
        sheet.save(out/f'rendered_sheet_{start//9}.jpg',quality=93);sheets.append(sheet)
    response=ask("Analyse les images extraites du MP4 réellement produit et le scénario. Cherche les défauts: effet PowerPoint, vide, répétition, lisibilité, preuve, centre d'attention, révélations, rythme visuel et promesse. Examine les états avant/après des graphismes: apportent-ils une information? Une scène stable peut être réussie si son contenu évolue. Ne prétends pas avoir vu les images intermédiaires ni entendu le son. Donne JSON decision (REVISE ou A_VISIONNER), defects avec timecodes et corrections, uncertainties.\n"+json.dumps(plan['plan'],ensure_ascii=False),sheets,max_tokens=1400,temperature=.15)
    atomic(out/'perceptual_review.json',{'model_response':response,'master_sha256':sha(video),'scope':'Images échantillonnées, pas écoute ni lecture intégrale','human_review':{'sound':'A_FAIRE','mute':'A_FAIRE','audio_only':'A_FAIRE','phone':'A_FAIRE'},'artistic_validated':False,'publication_allowed':False})
if __name__=='__main__':main()
