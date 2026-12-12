"""Joindre des épisodes datés d'une biographie avec une chronologie indépendante."""
from __future__ import annotations
from hashlib import sha256
from pathlib import Path
import json
import re
from bs4 import BeautifulSoup
from .catalogue import valid_url

YEAR=r'(?:18|19|20)\d{2}'
NAME=r"[A-Z][a-z]+(?: [A-Z][a-z]+){1,3}"


def auteur(title):
    # La page doit identifier la personne. Le nom de famille seul ne suffit pas.
    match=re.search(r'([A-Z][a-z]+), ([A-Z][a-z]+)(?: [A-Z][a-z]+)? \(\d{4}',title)
    if match:return match[2]+' '+match[1]
    match=re.search(r'([A-Z][a-z]+) (?:[A-Z]\. )?([A-Z][a-z]+) Museum$',title)
    if match:return match[1]+' '+match[2]


def passages(html):
    soup=BeautifulSoup(html,'html.parser')
    if not soup.title:return
    title=' '.join(soup.title.stripped_strings)
    person=auteur(title)
    if not person or not re.search(r'comic strip|cartoonist|cartooning|mangaka',soup.get_text(' ',strip=True),re.I):return
    last=person.split()[-1]
    for node in soup.select('nav,aside,footer,blockquote,form,script,style'):node.decompose()
    for block in soup.select('p')[:400]:
        text=' '.join(block.get_text(' ',strip=True).split())
        if not re.search(r'\b'+re.escape(last)+r'\b',text):continue
        heading=block.find_previous('h2',class_='entry-hd')
        stamp=heading.get_text(strip=True) if heading else ''
        if len(stamp)>45:stamp=''
        # Conserver deux extraits exacts, dont le titre et la date de section.
        for m in re.finditer(r'(?:In '+YEAR+r', [^!?]{0,135}?\benrolled in a correspondence course at [^.]{10,135}|The ad was for .{4,90}?, a correspondence school.{5,125}?enrolled him in the correspondence program[^.]*|(?:Upon returning|From '+YEAR+r' |[A-Z][a-z]+ was hired)[^!?]{0,186}?\binstructor at [^.]{4,85})',text):
            line=m[0].strip()
            if len(line)<=300:yield person,title,stamp,line


def episodes(extrait,context,url,now):
    from .evenements import event
    if not context or not valid_url(url):return
    if len(extrait)>300 or len(context)>300:return
    title,sep,body=extrait.partition(' | ')
    person=auteur(title)
    if not person or not sep:return
    last=person.split()[-1]
    if re.search(r'\b(not|never|possibly|allegedly|might|rumou?r|perhaps)\b|\?',body+' '+context,re.I):return
    if not re.search(r'\b'+last+r'\b',body+' '+context):return
    year=re.search(YEAR,body)
    if not year or int(year[0])>now.year or len(set(re.findall(YEAR,body)))!=1:return
    y=int(year[0])
    school=re.search(r'(?:later renamed the |now known as )('+NAME+r' Schools)\b',body)
    if school and 'correspondence' in body and 'enrolled' in body:
        target=school[1]
        if not re.search(r'instructor at (?:his alma mater, |the )?'+re.escape(target)+r'\b',context):return
        if not (last+' enrolled' in body or last+'’s parents enrolled him' in body):return
        if last not in context:return
        if not re.search(r'\b(?:[Hh]e was (?:soon hired as )?|'+re.escape(last)+r' was hired as )an instructor at',context):return
        if any(int(v)<y for v in re.findall(YEAR,context)):return
        f=event('RETOUR_ECOLE',person,target,'correspondance',y,extrait,url,'',now)
        f.update(hook=f'{last}, prof dans sa propre école ?',
                 fait=f'En {y}, {person} suit des cours par correspondance.',
                 contexte=f'L’école prend ensuite le nom d’{target}.',
                 detail=f'{last} y passe du côté des enseignants. À lui de former les élèves.',
                 question='Quel dessinateur aurais-tu aimé avoir comme professeur ?')
        f['preuve_structuree']['contexte_bd']=context
        yield f


def analyser(html,url,now):
    rows=list(dict.fromkeys(passages(html)))
    for person,title,stamp,line in rows:
        if 'enrolled' not in line:continue
        for other,_,_,context in rows:
            if person!=other or 'instructor at' not in context:continue
            excerpt=title+' | '+(stamp+' ' if stamp else '')+line
            if len(excerpt)>300:continue
            for f in episodes(excerpt,context,url,now):
                f['empreinte_page_sha256']=sha256(html.encode()).hexdigest()
                yield f


def archives(root):
    """Les originaux intègres orientent la lecture. Ne pas redater une preuve ancienne."""
    from .decouverte import documentary_link

    for meta in sorted((Path(root)/'originaux').glob('*/*.json')):
        data=json.loads(meta.read_text())
        url=data.get('url')
        if data.get('nature')!='source_documentaire' or not valid_url(url):continue
        digest=data.get('sha256','')
        if not re.fullmatch('[a-f0-9]{64}',digest):continue
        path=meta.with_name(digest+'.bin')
        if not path.is_file() or path.stat().st_size>2000000:continue
        raw=path.read_bytes()
        if sha256(raw).hexdigest()!=digest:continue
        if not re.search(rb'correspondence|weekly panel|cartoonist|illustrator',raw,re.I):continue
        soup=BeautifulSoup(raw,'html.parser')
        if soup.title and auteur(soup.title.get_text(strip=True)):
            yield url
        for a in soup.select('a[href]'):
            link=documentary_link(url,a['href'])
            if link and re.search(r'/(?:person|biography|biographie|people)/',link):
                yield link
