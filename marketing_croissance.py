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
    return {'par_format':plans,'hypotheses_veille':signals,
            'regle':'Ne pas confondre portée, partages, enregistrements et abonnements; aucun changement de calendrier ni de CTA sans preuve comparable.'}
