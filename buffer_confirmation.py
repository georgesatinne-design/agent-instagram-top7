"""Validation commune des confirmations Buffer, indépendante du format.

La mutation peut avoir été reçue même si sa réponse est incomplète.
Ne jamais répéter automatiquement : conserver l'intention et réconcilier.
"""
import datetime as dt

def parse_due(value):
    if not isinstance(value,str) or not value.strip():raise ValueError('Date Buffer absente')
    result=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
    if result.tzinfo is None or result.utcoffset() is None:raise ValueError('Date Buffer sans fuseau')
    return result.astimezone(dt.timezone.utc)

def confirmed_post(entry,due_at,*,expected_id=None,error=RuntimeError):
    if not isinstance(entry,dict):raise error('Buffer sans confirmation : réponse illisible')
    if entry.get('message'):raise error('Buffer refuse la programmation : vérifier la réponse et la file')
    if entry.get('__typename','PostActionSuccess')!='PostActionSuccess':
        raise error('Buffer sans confirmation : type de réponse inattendu')
    record=entry.get('post')
    if not isinstance(record,dict) or not isinstance(record.get('id'),str) or not record['id'].strip():
        raise error('Buffer ne confirme pas le post : vérifier la file avant de réessayer')
    if expected_id is not None and record['id']!=expected_id:
        raise error('Buffer a renvoyé un autre ID après modification : contrôle nécessaire')
    status=record.get('status')
    if status!='scheduled':
        raise error(f'Buffer ne confirme pas un post programmé (statut : {status or "absent"})')
    try:
        if parse_due(record.get('dueAt'))!=parse_due(due_at):raise ValueError('horaire différent')
    except (ValueError,TypeError):
        raise error('Buffer ne confirme pas l’horaire exact : contrôler la file avant de réessayer') from None
    return record
