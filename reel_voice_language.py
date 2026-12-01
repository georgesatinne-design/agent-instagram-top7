"""Normalisation contrôlée des années et prononciations, sans changer le texte publié.
Le lexique ne transforme jamais une reconnaissance erronée d'un nom en preuve.
"""
import re
from reel_sync_story import tokens as legacy_tokens

UNITS=['zéro','un','deux','trois','quatre','cinq','six','sept','huit','neuf','dix','onze','douze','treize','quatorze','quinze','seize']
TENS={20:'vingt',30:'trente',40:'quarante',50:'cinquante',60:'soixante'}
def under100(n):
    if n<17:return UNITS[n]
    if n<20:return 'dix '+UNITS[n-10]
    if n<70:
        t,u=divmod(n,10)
        return TENS[t*10]+(' et un' if u==1 else ' '+UNITS[u] if u else '')
    if n<80:return 'soixante '+('et onze' if n==71 else under100(n-60))
    return 'quatre vingt'+(' '+under100(n-80) if n>80 else '')
def year(n):
    if not 1800<=n<=2099:raise ValueError('Année hors plage')
    if n>=2000:return 'deux mille'+(' '+under100(n-2000) if n>2000 else '')
    h,r=divmod(n-1000,100)
    return 'mille '+UNITS[h]+' cent'+(' '+under100(r) if r else '')
def spoken_dates(text):
    return re.sub(r'(?<![\w.,])(?:18\d{2}|19\d{2}|20\d{2})(?![\w.,])',lambda m:year(int(m.group())),text)
def tokens(text):
    # A full stop or comma is normal punctuation after a year. Decimal fractions are not years.
    text=re.sub(r'(?<![\w.,])(?:18\d{2}|19\d{2}|20\d{2})(?!\w|[.,]\d)',lambda m:year(int(m.group())),text)
    out=legacy_tokens(text)
    return ['cent' if w=='cents' else 'vingt' if w=='vingts' else 'kat' if w=='cat' and i and out[i-1]=='krazy' else w for i,w in enumerate(out)]
