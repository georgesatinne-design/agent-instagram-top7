"""Rapprocher une interruption de la file réelle sans réémettre la mutation."""
from calendrier_editorial import parse_due


def verify_assets(buffer,post,urls,media):
    """Le texte peut rester identique après une retouche. Exiger les médias exacts."""
    query="""query RecoverMedia($org: OrganizationId!, $channel: ChannelId!) {
      posts(first:80,input:{organizationId:$org,filter:{status:[scheduled],channelIds:[$channel]}}){
      pageInfo{hasNextPage} edges{node{id channelId text dueAt status assets{source mimeType}
      metadata{... on InstagramPostMetadata{type}}}}}}"""
    result=buffer.call(query,{'org':buffer.organization(),'channel':buffer.channel_id}).get('posts')
    if not isinstance(result,dict) or (result.get('pageInfo') or {}).get('hasNextPage') is not False:
        raise RuntimeError('File incomplète après interruption')
    found=[e['node'] for e in result['edges'] if e['node']['id']==post['id']]
    if len(found)!=1:raise RuntimeError('Publication non identifiée de façon unique')
    item=found[0]
    if (item['status']!='scheduled' or item['channelId']!=buffer.channel_id or
        item['text']!=post['text'] or parse_due(item['dueAt'])!=parse_due(post['dueAt']) or
        (item.get('metadata') or {}).get('type')!=media):
        raise RuntimeError('Publication modifiée pendant le rapprochement')
    assets=item.get('assets') or []
    prefix='video/' if media in ('reel','reels') else 'image/'
    if (not urls or not all(isinstance(u,str) and u.startswith('https://') for u in urls)
            or [a.get('source') for a in assets]!=urls
            or any(not str(a.get('mimeType','')).startswith(prefix) for a in assets)):
        raise RuntimeError('Médias non confirmés, aucune répétition')
    return True


def recover_reel(buffer,post,record,old,root):
    import hashlib
    if (old.get('id_buffer')!=post['id'] or old.get('text')!=post['text']
            or parse_due(old['due'])!=parse_due(post['dueAt'])
            or old['record_revision']!=record['revision'] or old['fact_id']!=record['fact_id']
            or old['url'] in old['sources_avant']):
        raise RuntimeError('Intention de Réel non concordante')
    path=(root/old['file']).resolve()
    if not path.is_relative_to((root/'public_media'/'reels_illyadera').resolve()) or path.name!='reel.mp4':
        raise ValueError('Chemin vidéo non valable')
    if not old['url'].endswith('/main/'+old['file']) or hashlib.sha256(path.read_bytes()).hexdigest()!=old['sha256']:
        raise RuntimeError('Révision vidéo non confirmée')
    media=(post.get('metadata') or {}).get('type')
    if media not in ('reel','reels'):raise RuntimeError('Réel non confirmé')
    verify_assets(buffer,post,[old['url']],media)
    return old['url']
