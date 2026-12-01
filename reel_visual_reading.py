"""Localisation textuelle sur archives authentiques, pas identification de personnages.
Tesseract local facultatif, jamais une preuve historique indépendante.
"""
import csv,io,shutil,subprocess,tempfile,unicodedata,re
from pathlib import Path
from PIL import Image

def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if c.isalnum() and not unicodedata.combining(c))

def recognize(image):
    if not shutil.which('tesseract'):return []
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'archive.png';image.save(path)
        # One bounded scan of the original, no invented text or upscaling.
        result=subprocess.run(['tesseract',str(path),'stdout','-l','fra','--psm','11','tsv'],capture_output=True,text=True,timeout=45)
        if result.returncode:return []
        return list(csv.DictReader(io.StringIO(result.stdout),delimiter='\t'))

def locate(image,term,rows):
    w,h=image.size;key=normalized(term)
    if not key:return None
    matches=[]
    for row in rows:
        try:
            if normalized(row['text'])!=key or float(row['conf'])<75:continue
            x,y,bw,bh=(int(row[k]) for k in ('left','top','width','height'))
            if bw<=0 or bh<=0 or not (0<=x<x+bw<=w and 0<=y<y+bh<=h):continue
            matches.append((x,y,bw,bh,float(row['conf'])))
        except (ValueError,TypeError,KeyError):continue
    # Ambiguity is a review requirement rather than arbitrarily selecting a word.
    if len(matches)!=1:return None
    x,y,bw,bh,conf=matches[0]
    # Generous surrounding context, at least 40% of original width and 25% height.
    cw=min(w,max(3*bw,.4*w));ch=min(h,max(5*bh,.25*h))
    a=max(0,min(w-cw,x+bw/2-cw/2));b=max(0,min(h-ch,y+bh/2-ch/2))
    crop=[a/w,b/h,(a+cw)/w,(b+ch)/h]
    return {'crop':crop,'word_box':[x/w,y/h,(x+bw)/w,(y+bh)/h],'confidence':conf,'term':term}

def apply_reading(m,images,*,recognizer=recognize):
    cache={};rows=[]
    for i,b in enumerate(m['beats'],1):
        spec=b.get('visual_reading')
        if not spec:continue
        aid=b['visual']['asset'];term=spec.get('term','')
        row={'plan':i,'asset':aid,'term':term,'state':'NON_LOCALISE','human_review':False}
        if aid!=spec.get('asset') or b['visual']['mode'] not in ('document','detail','reveal'):
            rows.append(row);continue
        if aid not in cache:
            try:cache[aid]=recognizer(images[aid])
            except (OSError,subprocess.SubprocessError):cache[aid]=[]
        found=locate(images[aid],term,cache[aid])
        if found:
            b['visual']['crop']=found['crop'];b['visual']['mode']='detail' if b['visual']['mode']=='document' else b['visual']['mode']
            b['visual_evidence_level']='texte_localise_a_confirmer'
            b['justification']+=' ; recadrage contextuel sur le terme recherché'
            row.update(found,state='LOCALISE_A_CONFIRMER')
        rows.append(row)
    return {'regions':rows,'publication_allowed':False,'scope':'Localisation OCR de termes documentés, pas compréhension des cases, ni certification de la lecture.'}
