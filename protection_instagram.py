"""Contrôles communs de préparation et d'incidents. Aucun accès réseau."""
from __future__ import annotations
from datetime import datetime, timezone, timedelta
from pathlib import Path
import hashlib
import json
import re
import unicodedata
from PIL import Image, ImageOps

ROOT=Path(__file__).resolve().parent
JOURNAL=ROOT/'anecdotes_state/protection_instagram.json'
REFUS='dore-cinq-cents-gravures'
DATE_REFUS='2026-12-07'
SUSPENSIONS={'SPAM','RESTRICTION','AUTHENTIFICATION','JOURNAL_INVALIDE'}
RESOLUTION={
    'SPAM':'Isoler définitivement le contenu. Vérifier Statut du compte et la notification Instagram.',
    'RESTRICTION':'Suspendre le compte dans le pilote. Vérification humaine dans Instagram.',
    'AUTHENTIFICATION':'Vérification humaine de la connexion requise.',
    'AMBIGU':'Réconcilier le reçu et la file avant toute décision humaine.',
    'CONNEXION':'Envoi incertain. Vérifier le reçu sans renvoyer.',
    'TEMPORAIRE':'Suspendre le créneau. Vérifier la file sans renvoyer.',
    'QUOTA':'Respecter Retry-After et relire le quota avant toute décision.',
    'MEDIA':'Revoir le format et la disponibilité des fichiers.',
    'REFUS':'Examiner le refus sans nouvelle tentative.',
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def normal(text):
    return ' '.join(re.findall(r'[a-z0-9]+',''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c))))


def classer(status=None, message='', *, erreur=None, recu=False):
    """Un HTTP 200 ne confirme ni l'acceptation d'une mutation ni la publication."""
    if isinstance(status,str) and status.isdecimal():status=int(status)
    text=normal(str(message))
    if re.search(r'\b(spam|antispam|indesirable)\b|alter the (copy|text).*re name the video',text):return 'SPAM'
    if re.search(r'(might|may|could|peut etre).{0,35}(restrict|suspend|blocked|limite)',text):return 'AMBIGU'
    if re.search(r'(account|compte).{0,55}(restrict|suspend|disabled|blocked|desactiv|limite)|action blocked|not allowed to post|checkpoint required',text):return 'RESTRICTION'
    if isinstance(erreur,(TimeoutError,ConnectionError,OSError)):return 'CONNEXION'
    if status==429 or re.search('rate limit|quota exceeded|too many requests',text):return 'QUOTA'
    if status==401 or re.search('invalid token|access token|expired token|reconnect your',text):return 'AUTHENTIFICATION'
    if status in (408,500,502,503,504):return 'TEMPORAIRE'
    if re.search('invalid media|unsupported format|aspect ratio|media upload failed',text):return 'MEDIA'
    if message or (isinstance(status,int) and status>=400):return 'REFUS'
    return 'RECU_BUFFER' if recu and status in (200,201) else 'AMBIGU'


def lire(path=None):
    path=path or JOURNAL
    if not path.exists():return []
    try:
        rows=json.loads(path.read_text())
        if not isinstance(rows,list) or any(not isinstance(r,dict) or r.get('cause') not in RESOLUTION
                or not isinstance(r.get('cle'),str) for r in rows):raise ValueError()
        return rows
    except (OSError,ValueError):
        return [{'cause':'JOURNAL_INVALIDE','cle':'inconnue'}]


def consigner(cause,cle,*,path=None,now=None):
    """Aucun message brut, jeton, texte de publication ou identifiant de compte."""
    from media_integrite import atomic_bytes
    from journal_publication import checkpoint
    path=path or JOURNAL
    rows=lire(path)
    if any(r['cause']=='JOURNAL_INVALIDE' for r in rows):raise ValueError('Journal illisible')
    ident=sha(cle.encode())
    if not any(r['cle']==ident and r['cause']==cause for r in rows):
        rows.append(dict(cle=ident,cause=cause,date=(now or datetime.now(timezone.utc)).isoformat(),
                         action=RESOLUTION[cause],renvoi=False))
        path.parent.mkdir(parents=True,exist_ok=True)
        atomic_bytes(path,json.dumps(rows,ensure_ascii=False,indent=2).encode())
        if path==JOURNAL:checkpoint(path)


def etat(path=None,*,verification=None,now=None):
    rows=lire(path)
    # Signalement du propriétaire, conservé même si une ancienne sauvegarde précède l'incident.
    causes=sorted({'SPAM',*(r['cause'] for r in rows)})
    # Attestation séparée du journal, valable pour le seul refus historique.
    # La levée locale ne donne jamais une autorisation de transport.
    if verification and len(rows)==1 and rows[0].get('fait')==REFUS and rows[0].get('renvoi') is False:
        try:
            age=(now or datetime.now(timezone.utc))-datetime.fromisoformat(verification['date'])
            if (causes==['SPAM'] and rows[0]['cause']=='SPAM'
                    and verification['incident']==rows[0]['cle']
                    and timedelta(0)<=age<timedelta(hours=24)
                    and all(verification[k] is True for k in (
                        'proprietaire','statut_instagram_sans_restriction','notification_verifiee',
                        'canal_connecte','droits_confirmes','cle_verifiee'))):
                return dict(diffusion=False,compte='VERIFIE',suspension_locale=False,motifs=[],
                            verification_humaine=False,renvoi=False,refus_initial=DATE_REFUS)
        except (KeyError,ValueError,TypeError):pass
    return dict(diffusion=False,compte='RESTRICTION_SIGNALEE' if 'RESTRICTION' in causes else 'INCONNU',
                suspension_locale=bool(SUSPENSIONS.intersection(causes)),motifs=causes,
                verification_humaine=True,renvoi=False,refus_initial=DATE_REFUS)


def controle_creneau(due,now,operations,*,quota=None,lot=1,story=False):
    """Historique complet Buffer requis, quota Meta mesuré séparément."""
    reasons=[]
    if due.utcoffset() is None or now.utcoffset() is None:return ['FUSEAU_INCONNU']
    if due<=now or lot!=1:reasons.append('RATTRAPAGE_INTERDIT')
    if operations is None:reasons.append('FILE_INCONNUE')
    else:
        if any(d.utcoffset() is None for d in operations):return ['FUSEAU_INCONNU']
        times=sorted([d.astimezone(timezone.utc) for d in operations])
        t=due.astimezone(timezone.utc)
        if t in times:reasons.append('DOUBLON_CRENEAU')
        scheduled=sum(d>now for d in times)
        if scheduled>=10:reasons.append('FILE_PLEINE')
        elif scheduled==9 and story is not True:reasons.append('PLACE_STORY_RESERVEE')
        # Compter aussi les réservations ultérieures dont la fenêtre inclut le nouveau post.
        window=timedelta(days=1)
        if any(sum(end-window<d<=end for d in times)>=50 for end in [t,*times] if t<=end<t+window):
            reasons.append('LIMITE_BUFFER_24H')
    if not quota or not isinstance(quota,dict) or any(type(quota.get(k)) is not int for k in ('quota_usage','quota_total','quota_duration')) or quota['quota_duration']!=86400 or quota['quota_usage']<0:
        reasons.append('QUOTA_META_INCONNU')
    elif quota['quota_usage']>=quota['quota_total']:reasons.append('LIMITE_META')
    return reasons


def texte(caption):
    lines=[x for x in caption.splitlines() if not x.startswith(('📚','📰','#'))]
    words=normal(' '.join(lines)).split()
    return {sha(' '.join(words[i:i+4]).encode())[:20] for i in range(len(words)-3)}


def visuel(path):
    with Image.open(path) as im:
        im.load()
        w,h=im.size
        # Le centre de la page évite de pénaliser le bandeau commun de la marque.
        crop=ImageOps.grayscale(im.crop((w//10,h//5,w-w//10,h*4//5))).resize((17,16))
        bits=sum(1<<(16*y+x) for x in range(16) for y in range(16)
                 if crop.getpixel((x,y))>crop.getpixel((x+1,y)))
        return format(bits,'064x'),im.format,(w,h)


def empreinte(caption,paths):
    return dict(texte=sha(normal(caption).encode()) if caption.strip() else '',
                groupes=sorted(texte(caption)),medias=[sha(p.read_bytes()) for p in paths],
                centres=[visuel(p)[0] for p in paths])


def verifier(caption,paths,history,*,kind,subject='',location=None,topics=(),
             synthetic=None,sponsored=None):
    reasons=set()
    if subject==REFUS:reasons.add('REFUS_SPAM_DEFINITIF')
    if not caption.strip() and kind!='STORY':reasons.add('LEGENDE_ABSENTE')
    normalized=unicodedata.normalize('NFKC',caption)
    if kind in ('BD','MANGA','COMICS_HEBDO'):
        # Les rangs imprimés en tête de ligne ne sont pas des mots-dièses.
        normalized=re.sub(r'(?m)^#[1-7][ \t]+(?=\S)','',normalized)
    tags=re.findall(r'#(\w+)',normalized)
    if len(caption)>2200 or len(tags)>5:reasons.add('LIMITE_LEGENDE')
    if len({normal(t) for t in tags})!=len(tags):reasons.add('HASHTAGS_REPETES')
    from marketing_illyadera import TAGS
    accepted={normal(t) for t in [*TAGS.get(kind,()),*topics]}
    if any(normal(t) not in accepted for t in tags):reasons.add('HASHTAG_A_JUSTIFIER')
    if re.search(r'@\w|https?://|www\.|\b[\w-]+\.(?:fr|com|net|org|io|ly)\b',caption,re.I):
        reasons.add('MENTION_OU_LIEN_A_VERIFIER')
    if location is not None:reasons.add('LOCALISATION_A_VERIFIER')
    if synthetic is not False or sponsored is not False:reasons.add('TRANSPARENCE_A_VERIFIER')
    if not paths or len(paths)>10:reasons.add('NOMBRE_MEDIAS')
    try:
        signature=empreinte(caption,paths)
        for p in paths:
            _,fmt,size=visuel(p)
            if fmt not in ('JPEG','PNG') or p.stat().st_size>8_000_000 or size!=(1080,1920 if kind=='STORY' else 1350):
                reasons.add('FORMAT_MEDIA')
    except (OSError,ValueError,Image.DecompressionBombError):
        return {'alertes':['MEDIA_ILLISIBLE',*sorted(reasons)],'diffusion':False}
    media=signature['medias']
    if len(set(media))!=len(media):reasons.add('PAGE_DOUBLE')
    centres=[int(x,16) for x in signature['centres']]
    if any(15<x.bit_count()<241 and (x^y).bit_count()<=12
           for i,x in enumerate(centres) for y in centres[:i]):
        reasons.add('PAGES_TROP_PROCHES')
    for old in history:
        if signature['texte'] and signature['texte']==old['texte']:reasons.add('LEGENDE_IDENTIQUE')
        a,b=set(signature['groupes']),set(old['groupes'])
        if len(a)>=4 and len(a&b)/len(a|b)>=.65:reasons.add('TEXTE_TROP_PROCHE')
        if set(media)&set(old['medias']):reasons.add('MEDIA_REUTILISE')
        if media and media==old['medias']:reasons.add('DOUBLON_INTEGRAL')
        if any((int(x,16)^int(y,16)).bit_count()<=12 and 15<int(x,16).bit_count()<241
               for x in signature['centres'] for y in old['centres']):reasons.add('VISUEL_PROCHE')
        if old.get('refus') and (signature['texte']==old['texte'] or set(media)&set(old['medias'])):
            reasons.add('REFUS_SPAM_DEFINITIF')
    return dict(alertes=sorted(reasons),diffusion=False,empreinte=signature)


def analyser_reponse(status,body):
    """Les refus GraphQL et les erreurs métier peuvent arriver sous HTTP 200."""
    if not isinstance(body,dict):return classer(status)
    data=body.get('data')
    messages=[]
    def visit(value):
        if isinstance(value,dict):
            for k,v in value.items():
                if k=='errors' and isinstance(v,list):messages.extend(x for x in v if isinstance(x,str))
                if k in ('message','error','reason','errorMessage','code','error_description','failureReason') and isinstance(v,str):messages.append(v)
                if isinstance(v,(dict,list)):visit(v)
        elif isinstance(value,list):
            for row in value:visit(row)
    visit(body)
    if body.get('errors') or messages:return classer(status,' '.join(messages) or 'GraphQL')
    if not isinstance(data,dict) or len(data)!=1:return classer(status)
    operation,row=next(iter(data.items()))
    if operation not in ('createPost','updatePost') or not isinstance(row,dict):return classer(status)
    post=row.get('post')
    ok=isinstance(post,dict) and bool(post.get('id')) and post.get('status')=='scheduled' and bool(post.get('dueAt'))
    return classer(status,recu=ok)


def surveiller(operation,cle,*,path=None):
    """Une seule tentative, jamais de nouvelle mutation sur réponse incertaine."""
    if path is None or Path(path).resolve()==JOURNAL.resolve():
        raise RuntimeError('Compte en suspension locale')
    if any(r['cause'] in SUSPENSIONS or r['cle']==sha(cle.encode()) for r in lire(path)):
        raise RuntimeError('Nouvelle tentative interdite')
    try:
        response=operation()
    except OSError:
        consigner('CONNEXION',cle,path=path)
        raise
    try:body=response.json()
    except (ValueError,TypeError):body=None
    cause=analyser_reponse(response.status_code,body)
    if cause!='RECU_BUFFER':
        consigner(cause,cle,path=path)
        raise RuntimeError('Opération suspendue : '+cause)
    return response


def historique(root,day,subject=None):
    archive=ROOT/'protection_empreintes.json'
    rows=json.loads(archive.read_text())
    for saved in (root/'sorties/anecdotes_bd/reserve').glob('*/creation.json'):
        if subject and saved.parent.name==subject:continue
        fingerprint=json.loads(saved.read_text())['controle'].get('empreinte')
        if fingerprint:rows.append(fingerprint)
    for path in (root/'sorties/validation').glob('*/protection.json'):
        if path.parent.name==day:continue
        previous=json.loads(path.read_text())
        rows.extend(item['empreinte'] for item in previous.values() if 'empreinte' in item)
    return rows


def auditer(root,result,pages,caption,*,destination=None):
    from media_integrite import atomic_bytes
    day=result['date']
    directory=destination or root/'sorties/validation'/day
    history=historique(root,day,result.get('sujet'))
    kind=result.get('module','ANECDOTE')
    topic=''
    if result.get('sujet'):
        from anecdotes_auto.catalogue import bank
        topic=next((f.get('topic','') for f in bank() if f['id']==result['sujet']),'')
    analyses={'parent':verifier(caption,pages,history,kind=kind,subject=result.get('sujet',''),
                                 topics=[re.sub(r'[^\w]','',topic)]),
              'story':verifier('',[directory/'story.png'],history,kind='STORY')}
    if result.get('reel'):
        reel=result['reel']
        alerts=['TRANSPARENCE_VOIX_SYNTHETIQUE']
        track=reel.get('sous_titres',{})
        if not track.get('texte_complet'):alerts.append('SOUS_TITRES_A_REVOIR')
        if track.get('surlignage')!='COMPLET':alerts.append('SURLIGNAGE_INCOMPLET')
        if not 3<=reel['secondes']<=900 or (directory/'reel.mp4').stat().st_size>1_000_000_000:
            alerts.append('FORMAT_VIDEO')
        if any(reel['sha256'] in item['medias'] for item in history):alerts.append('VIDEO_REUTILISEE')
        analyses['reel']={'diffusion':False,'alertes':alerts,
                          'empreinte':dict(texte='',groupes=[],centres=[],medias=[reel['sha256']])}
    directory.mkdir(parents=True,exist_ok=True)
    atomic_bytes(directory/'protection.json',json.dumps(analyses,ensure_ascii=False).encode())
    result['revision_protection']=2
    result['protection']={k:v['alertes'] for k,v in analyses.items()}
    result['diffusion']=False


def prevol(payload,*,analyse=None,quota=None,file=None,now=None,verification=None):
    """Aucune décision positive sur dossier incomplet ou compte non vérifié."""
    now=now or datetime.now(timezone.utc)
    reasons=set(etat(verification=verification,now=now)['motifs'])
    if not analyse or analyse.get('diffusion') is not True:reasons.add('AUTORISATION_ABSENTE')
    if analyse:reasons.update(analyse.get('alertes',[]))
    try:
        due=datetime.fromisoformat(payload['dueAt'].replace('Z','+00:00'))
        story=payload.get('metadata',{}).get('instagram',{}).get('type')=='story'
        reasons.update(controle_creneau(due,now,file,quota=quota,story=story))
    except (AttributeError,TypeError,KeyError,ValueError):reasons.add('CRENEAU_INVERIFIABLE')
    if REFUS in json.dumps(payload) or payload.get('fact_id')==REFUS:reasons.add('REFUS_SPAM_DEFINITIF')
    if payload.get('metadata',{}).get('instagram',{}).get('locationId'):reasons.add('LOCALISATION_A_VERIFIER')
    return sorted(reasons)


def refus_id(value):
    return sha(str(value).encode())=='9881656618fda3545bd24875210ebd8ff878a7eeee4549639803ffcd16c044a8'


def rapprocher(posts,*,path=None):
    """Importer uniquement des résultats observés, jamais une absence de la file."""
    for row in posts:
        if not isinstance(row,dict) or not row.get('id'):continue
        if refus_id(row['id']) and row.get('status')!='restricted':continue
        status=str(row.get('status','')).lower()
        if status not in ('failed','error','rejected','restricted'):continue
        reason=row.get('errorMessage') or row.get('error') or row.get('reason') or 'refus'
        cause='RESTRICTION' if status=='restricted' else classer(None,reason)
        consigner(cause,str(row['id']),path=path)
    return etat(path)


def verification_humaine():
    return ['Consulter Statut du compte dans Instagram et les notifications du compte.',
            'Comparer le refus Buffer au contenu et au créneau dans le journal.',
            'Vérifier attribution, droits, mentions et obligations de transparence.',
            'Consigner la décision du propriétaire. Ne pas réessayer la publication refusée.']


if __name__=='__main__':
    # Import local d'un export de refus, sans interrogation du compte.
    import sys
    rows=json.load(sys.stdin)
    if not isinstance(rows,list):raise ValueError('Liste de reçus requise')
    print(json.dumps(dict(protection=rapprocher(rows),verification=verification_humaine()),ensure_ascii=False))
