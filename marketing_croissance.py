"""Plan éditorial par format, fondé sur les données effectivement disponibles."""
FORMATS={
 'BD':('save','aide au choix : classement lisible et périmètre exact'),
 'MANGA':('save','aide au choix : tome et édition française vérifiés'),
 'COMICS_HEBDO':('save','sélection hebdomadaire et diversité des titres'),
 'COMICS_MENSUEL':('save','bilan mensuel et repères de lecture'),
 'ACTUS':('share','cinq sujets distincts et sources attribuées'),
 'ANECDOTE':('share','récit court vérifié et diversité des sujets'),
 'REEL':('share','révélation rapide, sous-titres lisibles et voix cohérente'),
 'STORY':('reach','image entière et complément du post principal')}
def plan_growth(result):
    watch=result.get('veille',{}).get('comparaison_par_segment',{})
    plans={}
    for kind,(kpi,objective) in FORMATS.items():
        data=result.get('formats',{}).get(kind,{})
        counts=data.get('mesures_comparables',{})
        n=counts.get(kpi,0)
        cohort=data.get('cohortes_age',{})
        plans[kind]={'objectif':objective,'indicateur':kpi,
                     'effectif':n,'etat':'MESURER' if n<4 else 'OBSERVER_COHORTES',
                     'cohortes_disponibles':sorted(k for k,v in cohort.items() if v.get('effectif',0)>=4),
                     'abonnements_mesures':counts.get('follows',0),
                     'decision':'PAS_DE_CHANGEMENT_AUTOMATIQUE_DE_CADENCE'}
    signals=[]
    for segment,row in sorted(watch.get('segments',{}).items()):
        if row.get('pages',0)<2:continue
        f=row.get('frequence_moyenne_par_page',{})
        if f:
            dominant=max(f,key=f.get)
            if f[dominant]>0:signals.append({'segment':segment,'format_visible':dominant,'sources':row['pages'],'usage':'HYPOTHESE_A_TESTER_NON_PREUVE_DE_DEMANDE'})
    trial=result.get('experience_anecdotes',{});mature=result.get('experience_anecdotes_maturite_14_28j',{})
    confirmed=bool(trial.get('choix') and trial.get('choix')==mature.get('choix') and trial.get('etat')==mature.get('etat')=='SIGNAL_EXPLORATOIRE')
    from protection_instagram import etat
    visibilite={kind:{'effectif':row.get('mesures_comparables',{}).get('reach',0),
                        'mediane_portee':row.get('mediane_portee')}
                for kind,row in result.get('formats',{}).items() if isinstance(row,dict)}
    return {'protection':etat(),'visibilite':visibilite,'par_format':plans,'hypotheses_veille':signals,
            'experience_cta':{'etat':'SIGNAL_CONCORDANT_A_CONFIRMER' if confirmed else 'COLLECTE_OU_SIGNAL_NON_CONFIRME',
                              'variante_candidate':trial.get('choix') if confirmed else None,'application':'AUCUN_CHANGEMENT_EN_COURS_ESSAI'},
            'regle':'Ne pas confondre portée, partages, enregistrements et abonnements; aucun changement de calendrier ni de CTA sans preuve comparable.'}
