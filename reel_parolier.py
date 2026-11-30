"""Contrat éditorial du laboratoire: un récit validé par sujet, pas de résumé automatique.
Un nouveau sujet sans scénario documenté reste en attente de rédaction."""
import re
FORMAT='LE SAVAIS-TU ?'
SERIES='LES ANECDOTES DU 9e ART'
STORY={
 'fact_id':'krazykat-brique-amour',
 'title':'Une déclaration d’amour… en brique !',
 'sources':['https://www.loc.gov/item/2003674037/','https://library.si.edu/donate/adopt-a-book/krazy-kat','https://www.loc.gov/exhibitions/comic-art/about-this-exhibition/early-years-1890s-to-1920s/george-herrimans-krazy-kat/'],
 'beats':[
 {'role':'accroche','visual':'hook','text':"Le savais-tu ? Dans l'histoire de la bande dessinée, il existe une histoire d'amour qui commence… par un lancer de brique.",'proof':[0]},
 {'role':'contexte','visual':'context','text':"Nous sommes au début du vingtième siècle, dans les pages des journaux américains. Le dessinateur George Herriman imagine une série complètement atypique : Krazy Kat.",'proof':[1,2]},
 {'role':'conflit','visual':'conflict','text':"Krazy est amoureux d'une petite souris appelée Ignatz. Le problème ? Ignatz déteste Krazy et lui lance régulièrement des briques.",'proof':[0]},
 {'role':'revelation','visual':'reveal','text':"Mais c'est là que tout devient absurde : Krazy prend ces projectiles pour des déclarations d'amour !",'proof':[0]},
 {'role':'rebondissement','visual':'police','text':"Et comme si ça ne suffisait pas, un policier amoureux de Krazy passe son temps à vouloir arrêter Ignatz.",'proof':[0]},
 {'role':'chute','visual':'ending','text':"Finalement, Herriman avait trouvé un triangle amoureux des plus improbables de la bande dessinée : un amour impossible, un policier protecteur… et une brique.",'proof':[0,2]}]}
def validate(story):
    beats=story['beats']
    if [b['role'] for b in beats]!=['accroche','contexte','conflit','revelation','rebondissement','chute']:raise ValueError('Arc narratif incomplet')
    if not beats[0]['text'].startswith('Le savais-tu ?'):raise ValueError('Format non identifié')
    if not all(b['text'].strip() and b['proof'] and all(0<=i<len(story['sources']) for i in b['proof']) for b in beats):raise ValueError('Assertion non documentée')
    count=sum(len(b['text'].split()) for b in beats)
    if not 75<=count<=150:raise ValueError('Longueur hors cible')
    return story
def script(fact_id):
    if fact_id!=STORY['fact_id']:raise ValueError('Nouveau récit à rédiger et vérifier, aucun résumé de substitution')
    return validate(STORY)
def spoken(text):
    for a,b in [('George Herriman','Djordj Hèrimane'),('Krazy Kat','Krézi Kat'),('Krazy','Krézi'),('Ignatz','Ignats'),('Herriman','Hèrimane')]:
        text=re.sub(re.escape(a),b,text,flags=re.I)
    return text
