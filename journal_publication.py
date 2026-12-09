"""Journal de reprise des libérations Buffer, sans service externe supplémentaire.

Sur les workflows de production, un point de reprise est publié dans GitHub
AVANT toute suppression. Si le push échoue, la suppression n'a pas lieu.
Le code ne lance aucune commande git dans les tests ni hors production.
"""
from __future__ import annotations
import datetime as dt
import os
import re
import subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parent
REGISTRY=ROOT/'anecdotes_state'/'programmes.json'
TOP_INTENTS=ROOT/'anecdotes_state'/'intentions_tops.json'

def _git(*args):
    return subprocess.run(['git',*args],cwd=ROOT,check=True,capture_output=True,text=True,timeout=60)

def push_main(*,git=_git):
    """Réessai borné uniquement en cas de divergence, jamais de force."""
    for attempt in range(3):
        try:
            git('push','origin','HEAD:main')
            return
        except subprocess.CalledProcessError:
            if attempt==2:raise
            git('fetch','origin','main')
            try:
                git('merge-base','--is-ancestor','FETCH_HEAD','HEAD')
            except subprocess.CalledProcessError as exc:
                if exc.returncode!=1:raise
                git('rebase','FETCH_HEAD')
            else:
                raise

def checkpoint(path):
    if os.environ.get('ILLYADERA_DURABLE_JOURNAL')!='1':return
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REF')!='refs/heads/main':
        raise RuntimeError('Journal durable interdit hors de main')
    path=Path(path).resolve()
    relative=path.relative_to(ROOT).as_posix()
    if path not in (REGISTRY.resolve(),TOP_INTENTS.resolve()) and not re.fullmatch(
            r'(stories_state|reels_state|actus_state)/\d{4}-\d{2}-\d{2}\.json',relative):
        raise RuntimeError('Fichier de journal non autorisé')
    _git('add','--',relative)
    if _git('status','--porcelain','--',relative).stdout.strip():
        _git('-c','user.name=github-actions[bot]','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com',
            'commit','--only','-m','Journal Illyadera avant ou après mutation Buffer','--',relative)
    push_main(git=_git)

def reserve_anecdote(rec,*,now,operation,identifier=None):
    if operation not in ('create','edit') or (operation=='edit' and not identifier):
        raise ValueError('Intention anecdote invalide')
    if rec.get('intention_envoi'):raise RuntimeError('Envoi déjà réservé')
    rec['intention_envoi']={'operation':operation,'id_buffer':identifier,'due_at':rec['due_at'],
                            'texte_public':rec['texte_public'],'revision':rec.get('revision'),
                            'ancien_texte':rec.get('ancien_texte_public'),'date_utc':now.isoformat()}

def reconcile_anecdotes(registry,posts,now):
    """Sans preuve exacte, ne jamais répéter un envoi potentiellement accepté."""
    from calendrier_editorial import parse_due
    from anecdotes_auto.buffer import is_story,is_anecdote_carousel
    outcomes=[]
    for day,rec in registry.items():
        if not isinstance(rec,dict) or not rec.get('intention_envoi'):continue
        intent=rec['intention_envoi']
        try:
            due=parse_due(intent['due_at'])
            op=intent['operation']
            if (op not in ('create','edit') or intent.get('revision')!=rec.get('revision')
                    or intent['texte_public']!=rec['texte_public'] or parse_due(rec['due_at'])!=due
                    or (op=='edit' and not intent.get('id_buffer'))):
                raise ValueError('Intention incohérente')
            same=[p for p in posts if not is_story(p) and parse_due(p['dueAt']).date()==due.date()]
            matches=[p for p in same if p.get('id') and p.get('status')=='scheduled' and is_anecdote_carousel(p)
                     and parse_due(p['dueAt'])==due and p.get('text','').strip()==intent['texte_public'].strip()
                     and (not intent.get('id_buffer') or intent['id_buffer']==p['id'])]
            # Une édition de visuels avec texte inchangé ne peut être prouvée par le texte.
            distinguishable=op=='create' or (intent.get('ancien_texte') and intent['ancien_texte'].strip()!=intent['texte_public'].strip())
            if len(matches)==1 and len(same)==1 and distinguishable:
                rec.update(etat='PROGRAMME',id_buffer=matches[0]['id'],date_confirmation=now.isoformat(),due_at=matches[0]['dueAt'])
                rec.pop('ancien_texte_public',None)
                rec.pop('intention_envoi',None)
                outcomes.append({'date':day,'etat':'PROGRAMME'})
            elif due<=now:
                rec['etat']='EXPIRE_INCERTAIN'
                rec.pop('intention_envoi',None)
                outcomes.append({'date':day,'etat':'EXPIRE_INCERTAIN'})
        except (KeyError,TypeError,ValueError,AttributeError):
            continue
    return outcomes


def reconcile_intents(registry,posts,now):
    """Uniquement depuis une lecture complète et réussie de la file.

    Absence après échéance != preuve d'une suppression. Aucun nouvel envoi
    n'est autorisé pour une intention ancienne ou un post modifié manuellement.
    """
    from calendrier_editorial import parse_due
    from anecdotes_auto.buffer import is_anecdote_carousel
    byid={p['id']:p for p in posts}
    outcomes=[]
    for date,rec in registry.items():
        if not isinstance(rec,dict) or rec.get('etat')!='LIBERATION_EN_COURS':continue
        intent=rec.get('intention_liberation') or {}
        identity=intent.get('id_buffer')
        try:
            due=parse_due(intent['due_at'])
            if not identity or not intent.get('priorite') or identity!=rec.get('id_buffer'):
                raise ValueError('Intention incomplète')
            post=byid.get(identity)
            if due<=now:
                rec['etat']='LIBERATION_A_VERIFIER'
            elif post is None:
                rec['etat']='LIBERE_POUR_'+intent['priorite']
                rec['ancien_id_buffer']=identity
            elif (post.get('status')=='scheduled' and is_anecdote_carousel(post) and post.get('text','').strip()==rec.get('texte_public','').strip()
                  and parse_due(post['dueAt'])==due):
                rec['etat']='PROGRAMME'
            else:
                rec['etat']='LIBERATION_A_VERIFIER'
        except (KeyError,ValueError,TypeError,AttributeError):
            rec['etat']='LIBERATION_A_VERIFIER'
        rec['reprise_liberation_utc']=now.isoformat()
        outcomes.append({'date':date,'etat':rec['etat']})
    return outcomes

if __name__=='__main__':
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REF')!='refs/heads/main':
        raise SystemExit('Push réservé aux workflows main')
    push_main()
