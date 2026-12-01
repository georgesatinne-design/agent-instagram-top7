"""Mesures des compositions réellement dessinées (§26,43,47–49,58,138–139).
Pas de reconnaissance des personnages, pas d'inférence historique à partir de pixels.
Les rectangles d'annotation sont fournis par le dossier documentaire.
"""
SAFE=(80,270,890,1250)
def intersection(a,b):
    return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
def area(a):
    return max(0,a[2]-a[0])*max(0,a[3]-a[1])
def fraction(a,b):
    return intersection(a,b)/max(1,area(a))
def panel_record(asset,image_size,rect,source_crop=None):
    x,y,w,h=rect; iw,ih=image_size
    return {'asset':asset,'box':[x,y,x+w,y+h],'source_pixels':[iw,ih],
            'source_crop':list(source_crop) if source_crop else [0,0,1,1],
            'scale':round(min(w/iw,h/ih),4),
            'proportion_error':round(abs(w/max(1,h)-iw/ih)/max(iw/ih,.0001),5)}
def project(panel,region):
    x,y,X,Y=panel['box'];a,b,c,d=region
    return [x+a*(X-x),y+b*(Y-y),x+c*(X-x),y+d*(Y-y)]
def summarize(audit):
    warnings=[];panels=[]
    for p in audit['panels']:
        row={**p,'safe_fraction':round(fraction(p['box'],SAFE),3)}
        focal=project(p,p['annotation']) if p.get('annotation') else p['box']
        row['focal_box']=focal
        row['focal_basis']='annotation fournie' if p.get('annotation') else 'cadrage fourni' if p['source_crop']!=[0,0,1,1] else 'document entier, détail non localisé'
        row['phone_focal_pixels']=[round((focal[2]-focal[0])/3,1),round((focal[3]-focal[1])/3,1)]
        row['focal_safe_fraction']=round(fraction(focal,SAFE),3)
        if row['focal_safe_fraction']<.98:warnings.append({'code':'PREUVE_PARTIELLEMENT_HORS_ZONE','asset':p['asset']})
        if p['proportion_error']>.015:warnings.append({'code':'PROPORTIONS_A_VERIFIER','asset':p['asset']})
        if min(row['phone_focal_pixels'])<45:warnings.append({'code':'DETAIL_PETIT_SUR_MOBILE','asset':p['asset']})
        for t in audit['text']+audit['masks']:
            overlap=fraction(focal,t['box'])
            if overlap>.01:warnings.append({'code':'MASQUAGE_POTENTIEL','asset':p['asset'],'element':t.get('text',t['kind']),'fraction':round(overlap,3)})
        panels.append(row)
    for i,a in enumerate(audit['text']):
        for b in audit['text'][i+1:]:
            if intersection(a['box'],b['box'])>0:
                warnings.append({'code':'TEXTES_SUPERPOSES','elements':[a['text'],b['text']]})
    return {**audit,'panels':panels,'warnings':warnings,'human_review_required':True}
