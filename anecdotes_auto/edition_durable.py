"""Protection commune des éditions ponctuelles, avec réconciliation sans renvoi."""
from journal_publication import reserve_anecdote,reconcile_anecdotes,checkpoint

def recover_edit(registry,date,posts,now,*,persist,path):
    rec=registry.get(date,{})
    if not rec.get('intention_envoi'):return False
    recovered=reconcile_anecdotes({date:rec},posts,now)
    if recovered:
        persist(registry);checkpoint(path)
    if rec.get('intention_envoi') or rec.get('etat')!='PROGRAMME':
        raise RuntimeError('Edition précédente incertaine : aucun renvoi')
    return True

def reserve_edit(registry,date,old,new,now,*,persist,path):
    if registry.get(date)!=old:raise RuntimeError('Registre modifié depuis préparation')
    if old.get('intention_envoi') or new.get('intention_envoi'):raise RuntimeError('Edition déjà réservée')
    if old['id_buffer']!=new['id_buffer']:raise ValueError('Identifiant changé')
    if old['texte_public'].strip()==new['texte_public'].strip():raise ValueError('Edition non distinguable par relecture')
    reserve_anecdote(new,now=now,operation='edit',identifier=old['id_buffer'])
    registry[date]=new;persist(registry);checkpoint(path)
