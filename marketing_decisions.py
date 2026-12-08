"""Priorités déterministes, sans mutation ni prétention de causalité."""
import datetime as dt
import json
def priorities(result,path,now):
    try:
        report=json.loads(path.read_text(encoding='utf8'))
        stamp=dt.datetime.fromisoformat(report['date_utc'])
        if not 0<=(now-stamp).total_seconds()<=18*3600:raise ValueError('rapport périmé')
    except (OSError,KeyError,ValueError,TypeError,AttributeError):report=None
    actions=[]
    deferred=bool(report and report.get('etat')=='DIFFERE_QUOTA_BUFFER')
    if deferred:actions.append('ATTENDRE_FIN_QUOTA_BUFFER_SANS_RELANCE')
    elif report is None:actions.append('ACTUALISER_AUDIT_BUFFER')
    elif (report.get('coherence',{}).get('etat')!='AUCUN_ECART_SUR_RECUS_CONTROLES' or report.get('plafond_depasse') or report.get('contenus_hors_calendrier') or report.get('jours_avec_plusieurs_posts') or report.get('jours_avec_plusieurs_stories')):
        actions.append('RECONCILIER_AVANT_TOUTE_NOUVELLE_MUTATION')
    if result.get('production',{}).get('etat')!='LECTURE_DIRECTE':actions.append('CONTROLER_ACCES_SUPERVISION')
    elif any(x.get('etat') in ('A_CONTROLER','RETARD_A_CONTROLER') or x.get('succes_en_retard') for x in result['production'].get('workflows',{}).values()):actions.append('EXAMINER_INCIDENTS_SANS_RELANCE_AVEUGLE')
    if report and report.get('coherence',{}).get('posts_sans_recu_futur_identifie'):actions.append('EXAMINER_POSTS_NON_RAPPROCHES_SANS_SUPPRESSION')
    if result.get('continuite_tops',{}).get('alertes'):actions.append('CONTROLER_CRENEAUX_TOPS_NON_CONFIRMES')
    if result.get('diffusion_tops',{}).get('etat')=='ECARTS_A_EXAMINER':actions.append('EXAMINER_DIFFUSIONS_TOPS_SANS_RENVOI')
    if result.get('status')!='MESURES_DISPONIBLES':
        if not deferred:actions.append('RETABLIR_MESURES_MARKETING')
    else:
        lacking=[k for k,v in result.get('formats',{}).items() if v.get('echantillon',0)<4]
        if lacking:actions.append('ACCUMULER_MESURES_COMPARABLES')
        if result.get('experience_anecdotes',{}).get('etat')=='SIGNAL_EXPLORATOIRE':actions.append('CONFIRMER_SIGNAL_CTA_SANS_INTERROMPRE_EXPERIENCE')
    return {'actions':actions,'audit_buffer_frais':report is not None and not deferred,
            'strategie':'MAINTIEN_DES_REGLES_EDITORIALES_ET_DU_CALENDRIER',
            'limite':'Priorités de diagnostic, pas autorisation de publication.'}
