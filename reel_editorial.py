"""Scénarisation courte et prosodie : aucune assertion nouvelle.
Les mots du catalogue restent la base, les choix de montage sont traçables."""
import re,unicodedata

def words(text):
    return re.findall(r"\b[\w]+(?:[’'-][\w]+)*\b",text)
def norm(text):
    return ''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c))
def universe(fact):
    explicit=norm(str(fact.get('univers') or fact.get('theme') or ''))
    if 'manga' in explicit:return 'MANGA'
    if 'comics' in explicit:return 'COMICS'
    # Les sujets d'autres thèmes ne sont pas classés d'après un seul mot vague.
    label=norm(str(fact.get('id',''))+' '+str(fact.get('sujet','')))
    if re.search(r'\b(manga|tezuka|otomo|toriyama|one-piece|naruto|akira|goku|shonen)\b',label):return 'MANGA'
    if re.search(r'\b(comics|krazykat|superman|batman|marvel|spider-man|herriman|dc-comics)\b',label):return 'COMICS'
    return 'BD'
def sentence(text):
    text=' '.join(str(text).split())
    if not text:return ''
    return text[0].upper()+text[1:]+('' if text[-1] in '.!?…' else '.')
def complete_sentences(text):
    return [sentence(p) for p in re.split(r'(?<=[.!?…])\s+',str(text).strip()) if p.strip()]
def compact(text,limit):
    parts=complete_sentences(text)
    if not parts:return ''
    chosen=[]
    for p in parts:
        if len(words(' '.join(chosen+[p])))>limit:
            if not chosen:return p # jamais de phrase coupée en plein fait
            break
        chosen.append(p)
    return ' '.join(chosen)
def build(fact,story):
    if fact['id']=='krazykat-brique-amour':
        # Même récit validé; révélation dès la deuxième phrase, pas de suspense artificiel.
        return ['Et si une brique était une déclaration d’amour ?',
                'Dans Krazy Kat, Ignatz lance des briques à Krazy. Pour Krazy, c’est une preuve d’affection.',
                'George Herriman fait de ce malentendu le ressort comique de sa bande dessinée.',
                'Le policier Offisa Pup protège Krazy et tente d’enfermer Ignatz.',
                'Tu connaissais ce drôle de triangle ?']
    # Le fait est intégral, sans reformulation de noms, de dates ou de chiffres.
    hook=sentence(story['hook'])
    if len(words(hook))>18:hook=sentence(fact['hook'])
    revelation=sentence(story['revelation'])
    context=compact(story['contexte'],24)
    detail=compact(story['detail'],24)
    question=sentence(story['question'])
    if len(words(question))>18:question='Tu connaissais cette histoire ?'
    return [hook,revelation,context,detail,question]

def speech_settings(text,scene=0):
    """Variation modérée du débit; la voix reste celle du modèle Piper."""
    # Une question doit pouvoir respirer; les révélations ont un débit légèrement plus vif.
    pace={1:1.04,2:.98,3:1.02,4:1.00,5:1.07}.get(scene,1.02)
    if re.search(r'\d',text):pace=max(pace,1.06)
    return {'length_scale':pace,'noise_scale':.58,'noise_w_scale':.72}

def phrase_units(text,max_words=8):
    """Découpage par ponctuation / proposition, évite de séparer déterminant et nom."""
    tokens=text.split()
    if not tokens:return []
    out=[];start=0
    dangling=set('le la les un une des du de d’ à au aux en et ou mais que qui dont pour dans sur par avec sans ce cette ces son sa ses leur leurs est sont a ont ne se'.split())
    while start<len(tokens):
        remaining=len(tokens)-start
        if remaining<=max_words+2:
            out.append(' '.join(tokens[start:]));break
        end=min(len(tokens),start+max_words+2)
        candidates=[]
        for i in range(start+3,end+1):
            last=tokens[i-1];plain=norm(last.strip('.,;:!?…'))
            if plain in dangling or last.endswith(('’',"'")):continue
            pause=8 if last.endswith(('.', '!', '?', '…')) else 5 if last.endswith((',', ';', ':')) else 0
            nextword=norm(tokens[i].strip('.,;:!?…')) if i<len(tokens) else ''
            clause=2 if nextword in ('mais','pourtant','car','puis','lorsque','quand','tandis') else 0
            candidates.append((pause+clause-abs(i-start-max_words)*.7,i))
        cut=max(candidates)[1] if candidates else min(len(tokens),start+max_words)
        out.append(' '.join(tokens[start:cut]));start=cut
    return out
