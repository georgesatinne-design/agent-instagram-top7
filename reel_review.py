"""V9.1: contrôle structurel de chaque plan et contact sheet du MP4 final."""
import json,math,subprocess
from io import BytesIO
from PIL import Image,ImageDraw

def verify_timeline(t):
    fps=t['fps'];beats=t['beats'];frames=0;matched=0;count=0
    if fps!=30 or not beats or not math.isfinite(t['duration']) or t['duration']<=0:raise ValueError('Timeline vide ou cadence invalide')
    for b in beats:
        n=b['frames'];cursor=0
        if type(n) is not int or n<1 or not math.isfinite(b['voice_seconds']) or not 0<b['voice_seconds']<=n/fps+.003:raise ValueError('Narration coupée')
        for p in b['visual_plan']:
            if p['start']!=cursor or p['end']<=cursor or p['end']>n:raise ValueError('Plan discontinu')
            cursor=p['end']
        if cursor!=n:raise ValueError('Fin de plan manquante')
        if len(b['word_times'])!=len(b['text'].split()):raise ValueError('Sous-titre incomplet')
        last=0.
        for token,w in zip(b['text'].split(),b['word_times']):
            count+=1
            if w is None:continue
            if w['word']!=token or not all(math.isfinite(w[k]) for k in ('start','end')) or w['start']<last-.04 or not 0<=w['start']<w['end']<=b['voice_seconds']+.003:raise ValueError('Horodatage non conforme')
            last=w['end'];matched+=1
        frames+=n
    if abs(frames/fps-t['duration'])>.20:raise ValueError('Timeline désynchronisée')
    coverage=round(matched/max(1,count),3)
    return {'etat':'VALIDE','frames':frames,'words_aligned':matched,'words_total':count,'coverage':coverage,
            'alignement_acoustique':'COMPLET' if matched==count and count else ('PARTIEL' if matched else 'GROUPES_SANS_HORODATAGE'),
            'validation_artistique':'NON_EFFECTUEE'}
def contact_sheet(video,t,dest):
    """Un échantillon de chaque plan, extrait du MP4 encodé, pas des maquettes."""
    moments=[.2];cursor=0
    for b in t['beats']:
        for p in b['visual_plan']:
            moments.append((cursor+(p['start']+p['end'])/2)/t['fps'])
        cursor+=b['frames']
    cols=4;tw,th=180,320;label=24
    rows=math.ceil(len(moments)/cols)
    canvas=Image.new('RGB',(cols*tw,rows*(th+label)),'#30143F');d=ImageDraw.Draw(canvas)
    for i,second in enumerate(moments):
        proc=subprocess.run(['ffmpeg','-hide_banner','-v','error','-ss',f'{second:.3f}','-i',str(video),'-frames:v','1','-vf','scale=180:320','-c:v','png','-f','image2pipe','pipe:1'],check=True,capture_output=True,timeout=25)
        with Image.open(BytesIO(proc.stdout)) as frame:
            if frame.size!=(tw,th):raise ValueError('Image de contrôle invalide')
            x=(i%cols)*tw;y=(i//cols)*(th+label);canvas.paste(frame,(x,y))
        d.text((x+8,y+th+4),f'{second:.2f} s',fill='white')
    canvas.save(dest,'JPEG',quality=84,optimize=True)
