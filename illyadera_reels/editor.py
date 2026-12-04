"""Independent, writing-first Reel author. No renderers, JSON plans or old Reel imports."""
from __future__ import annotations
import argparse,json,re,os,urllib.request,urllib.error,hashlib
from pathlib import Path
from collections import Counter

ROOT=Path(__file__).resolve().parents[1]
MODEL="Qwen/Qwen3-8B-GGUF:Q4_K_M"
CYCLE=("popular","discoveries","popular","heritage","popular","discoveries","popular","heritage","popular","discoveries")
POPULAR=set("asterix tintin spirou lucky superman spiderman wonderwoman peanuts astro blackjack saphir phoenix naruto batman".split())
HERITAGE=set("topffer angouleme bruxelles festival yellowkid krazykat mccay hokusai fenouillard dore hogarth zigpuce".split())|{"little-nemo"}
REJECTED={"fenouillard-feuilleton","lucky-luke-80","urban-superman-176","urban-superman-vo","urban-superman-equipe"}
def read(path):return json.loads(Path(path).read_text(encoding="utf-8"))
def save(path,text):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+".tmp");tmp.write_text(text,encoding="utf-8");tmp.replace(path)
def dump(path,value):save(path,json.dumps(value,ensure_ascii=False,indent=2)+"\n")
def words(text):return re.findall(r"\b[\w]+(?:[’'-][\w]+)*\b",text,re.UNICODE)
def category(f):
    topic=f.get("topic") or f["id"].split("-")[0]
    if topic in POPULAR:return "popular"
    if topic in HERITAGE or f["theme"]=="PATRIMOINE":return "heritage"
    if f["theme"]=="COULISSES":return "discoveries"
    return "heritage" if f["theme"]=="HISTOIRE" else "discoveries"
def inventory(root=ROOT):
    data=read(root/"anecdotes_auto/banque_initiale.json")["faits"]
    brief={b["fact_id"]:b for b in read(root/"reel_reference/creative_briefs_v2.json")["briefs"]}
    out=[]
    for f in data:
        if f["id"] in REJECTED or not f.get("controle_editorial") or not f.get("controle_date_utc"):continue
        if not re.fullmatch(r"[a-z0-9-]+",f["id"]):continue
        if not str(f.get("url_source","")).startswith("https://"):continue
        facts=[f[k] for k in ("fait","contexte","detail") if f.get(k)]
        notes=[{"url":f["url_source"],"assertion":f["preuve_courte"]}]
        notes.extend({"url":p["url"],"assertion":p["assertions"]} for p in f.get("preuves_documentaires",[]) if p.get("url") and p.get("assertions"))
        b=brief.get(f["id"],{})
        claims=[{"text":c["text"],"regions":c.get("regions",[]),"visual_limit":c.get("visual_limit","")} for c in b.get("claims",[])]
        media=[{"id":a["id"],"description":a["name"],"rights":a["rights_status"],"sha256":a["sha256"]} for a in b.get("assets",[])]
        photos=root/"anecdotes_state/preuves_photos"/(f["id"]+".json")
        if photos.is_file():
            for a in read(photos).get("photos",[]):
                if a.get("illustration_IA") is False and a.get("fact_id")==f["id"] and a.get("sha256"):
                    media.append({"description":a.get("description",""),"role":a.get("role",""),"rights":a.get("licence","non établis"),"sha256":a["sha256"],"url":a.get("url_commons","")})
        out.append({"id":f["id"],"topic":f.get("topic") or f["id"].split("-")[0],"theme":f["theme"],"category":category(f),"facts":facts,"claims":claims,"sources":notes,"archives":media[:6],"source_status":"existing_documentary_records_not_freshly_reverified","control":f["controle_editorial"]})
    return out
def references(root=ROOT):
    p=read(root/"reel_reference/manual_v1.json")
    sections=read(root/"reel_reference/manual_sections.json")["sections"]
    if {r["id"] for r in sections}!=set(range(1,161)):raise ValueError("Manuel incomplet")
    style=read(root/"reel_reference/style_calibration.json")["references"]
    writing_ids={3,4,5,6,7,9,10,14,15,16,17,19,20,21,22,23,25,26,32,36,84,86,109,110,115,116,117,123,125,127,128,129,131,132,133,134,135,136,137}
    visual_ids={1,11,13,18,24,26,27,28,30,39,40,41,42,43,45,47,48,49,50,52,53,58,59,61,65,68,69,76,89,92,93,122,124,126,130,138,139,140,141,143,144,145,150}
    return {"writing":[r["requirement"] for r in sections if r["id"] in writing_ids],
            "visual":[r["requirement"] for r in sections if r["id"] in visual_ids],
            "style":[r["transfer"] for r in style],"timing":p["timing"],"source":"160 exigences transcrites + 9 fiches visuelles; originaux privés non accessibles","palette":p["project"]["palette"]}
def ask(role,prompt,*,limit=700,temperature=.65):
    # Plain text: no schema, no scene identifiers, no program generation.
    payload={"model":MODEL,"messages":[{"role":"system","content":role},{"role":"user","content":prompt+"\n/no_think"}],"max_tokens":limit,"temperature":temperature,"top_p":.8,"top_k":20,"stream":False}
    request=urllib.request.Request("http://127.0.0.1:8088/v1/chat/completions",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(request,timeout=420) as response:
        result=json.load(response)
    choice=result["choices"][0];answer=choice["message"].get("content") or ""
    answer=re.sub(r"<think>.*?</think>","",answer,flags=re.S).strip()
    if not answer or choice.get("finish_reason")=="length":raise ValueError("Réponse vide ou tronquée")
    return answer
def format_dossier(d):
    return json.dumps({k:d[k] for k in ("facts","claims","sources","archives")},ensure_ascii=False,indent=1)
def date_tokens(s):return set(re.findall(r"\b(?:1[5-9]\d{2}|20\d{2})\b",s))
def check(text,d):
    failures=[];n=len(words(text));source=format_dossier(d)
    if not 85<=n<=165:failures.append(f"{n} mots : viser un récit complet de 95 à 145 mots (environ 35 à 60 secondes), jamais gonfler artificiellement.")
    if date_tokens(text)-date_tokens(source):failures.append("Année absente du dossier.")
    if re.search(r"^\s*(?:\[[^\n]+\]|(?:voix off|accroche|hook|scène|plan|narration)\s*:)",text,re.I|re.M):failures.append("Le texte prononcé contient des indications techniques.")
    if re.search(r"^\s*(?:saviez-vous|le saviez-vous|aujourd'hui nous|bienvenue|imaginez un monde)",text,re.I):failures.append("Ouverture générique.")
    if re.search(r"\b(?:abonnez-vous|likez|attendez la fin)\b",text,re.I):failures.append("CTA artificiel.")
    return failures
AUTHOR="""Tu es le scénariste francophone d'Illyadera, un compte de culture BD, manga, comics. Tu écris une histoire orale captivante, pas un texte de carrousel ni un résumé encyclopédique. Tu ne produis que les mots que la voix prononcera, en français naturel. Tu n'inventes pas de faits ni de dialogues."""
CRITIC="""Tu es un rédacteur en chef exigeant, indépendant de l'auteur. Tu juges les phrases réellement écrites contre le dossier documentaire, sans complaisance. Tu ne prétends pas avoir vérifié une source externe ou visionné un film. Tu donnes des corrections précises, pas de notes arbitraires."""
DIRECTOR="""Tu es un réalisateur de Reels culturels. Tu transformes une narration déjà écrite en véritable scénario audiovisuel, en français. Tu ne modifies pas la voix. Tu ne génères ni code ni JSON, ni image. Tu distingues archive authentique, illustration documentaire et image à rechercher."""
def select(rows,cat,judge=ask,excluded=()):
    pool=[d for d in rows if d["category"]==cat and d["id"] not in excluded]
    if not pool:raise ValueError("Aucun sujet documenté pour "+cat)
    def score(d):
        # Only a prioritization of material, not a claim of artistic quality.
        s=" ".join(d["facts"]).lower()
        return len(d["claims"])*8+min(len(d["archives"]),2)*2+min(len(d["sources"]),3)*2+sum(3 for x in ("refus","retourn","anonym","inspir","malentendu","lecteur","échec","abandon","censure","inachev") if x in s)
    pool=sorted(pool,key=lambda d:(-score(d),d["id"]))[:6]
    if len(pool)==1:return pool[0]
    prompt="Choisis l'anecdote qui a le meilleur potentiel de récit complet : contradiction, événement concret, conséquence et surprise racontable; pas une simple date. Réponds uniquement par l'identifiant exact.\n"+json.dumps([{"id":d["id"],"facts":d["facts"],"extra":len(d["claims"])} for d in pool],ensure_ascii=False)
    try:
        chosen=judge(CRITIC,prompt,limit=75,temperature=.2).strip()
        match=next((d for d in pool if d["id"]==chosen),None)
        if match:return match
    except (ValueError,OSError,TimeoutError,KeyError):pass
    return pool[0]
def author_prompt(d,ref):
    return """Écris un Reel de 40 à 60 secondes, environ 105 à 145 mots à débit naturel. Le sujet peut être court mais le récit doit avoir une véritable construction. N'ajoute pas de remplissage pour atteindre une durée.
Commence directement par une contradiction ou une situation concrète, qui fait comprendre le sujet et donne envie de connaître la suite. Évite « Le saviez-vous ? », « Imaginez un monde », et toute introduction du compte.
Fais avancer l'histoire à chaque phrase : situation, élément inattendu, cause ou obstacle, développement, nouvelle compréhension. Choisis la structure qui correspond à CE fait, pas une formule automatique. Donne rapidement une première récompense, sans tout révéler d'un coup. Construis un moment fort qui répond exactement à l'ouverture. Termine par une conséquence culturelle ou une phrase mémorable, sans commentaire creux, sans CTA.
Les phrases doivent pouvoir être dites par Estelle, avec des pauses naturelles et des changements de rythme. Donne des détails précis uniquement lorsqu'ils sont attestés. Une question concrète adressée au spectateur est possible. Pas de titres, pas de listes, pas d'indications de montage. Si le dossier est trop pauvre pour un bon récit, ne fabrique pas d'histoire.
Principes du manuel : """+" ; ".join(ref["writing"])+"""

Faits autorisés (les notes existantes ne sont pas une vérification nouvelle) :
"""+format_dossier(d)
def write(d,ref,out,judge=ask):
    out.mkdir(parents=True,exist_ok=True);dump(out/"dossier.json",d)
    prompt=author_prompt(d,ref);drafts=[];errors=[]
    def attempt(name,role,p,limit=700,temperature=.65):
        try:
            result=judge(role,p,limit=limit,temperature=temperature)
            save(out/(name+".txt"),result+"\n");return result
        except (ValueError,OSError,TimeoutError,KeyError,TypeError) as e:
            errors.append({"stage":name,"error":str(e)});dump(out/"errors.json",errors);return None
    original=attempt("01_premier_jet",AUTHOR,prompt,550,.72)
    if original:drafts.append(original)
    if not original:
        original=attempt("02_nouvelle_ecriture",AUTHOR,prompt,550,.55)
        if original:drafts.append(original)
    if not original:
        result={"id":d["id"],"category":d["category"],"status":"NO_SCRIPT","errors":errors,"publication_allowed":False}
        dump(out/"result.json",result);return result
    initial_issues=check(original,d)
    critique=attempt("03_critique",CRITIC,"Examine ce script : "+original+"\nDossier : "+format_dossier(d)+"\nContrôles mécaniques : "+json.dumps(initial_issues,ensure_ascii=False)+"""
Évalue concrètement : la première phrase est-elle irrésistible mais exacte ? Quelle question fait avancer la lecture ? Où l'information stagne-t-elle ? Le dénouement répond-il à l'accroche ? Le récit est-il oral, précis, intéressant et assez développé ? Identifie les faits non étayés. Propose des corrections ciblées, sans inventer ni demander de détails absents. Réponds en 5 lignes maximum.""",320,.2)
    revised=attempt("04_reecriture",AUTHOR,prompt+"\nPremier jet :\n"+original+"\nCritique à traiter :\n"+(critique or "Renforce la construction et le dénouement.")+"\nDéfauts mécaniques : "+json.dumps(initial_issues,ensure_ascii=False)+"\nÉcris une nouvelle version intégrale plus forte, exclusivement la voix.",550,.58)
    if revised:drafts.append(revised)
    valid=[x for x in drafts if not check(x,d)]
    choice=valid[-1] if valid else min(drafts,key=lambda x:(len(check(x,d)),abs(len(words(x))-120)))
    if len(valid)>1:
        pick=attempt("05_arbitrage",CRITIC,"Compare A et B. Choisis la meilleure histoire complète, pas la plus longue. Priorités : exactitude, accroche, progression, révélation, oralité, originalité. Réponds par A ou B seulement.\nDOSSIER : "+format_dossier(d)+"\nA : "+valid[0]+"\nB : "+valid[-1],45,.1)
        if pick and pick.strip().upper() in ("A","B"):choice=valid[0] if pick.strip().upper()=="A" else valid[-1]
    save(out/"narration.txt",choice+"\n")
    defects=check(choice,d)
    final=attempt("06_relecture_finale",CRITIC,"Voici le texte final : "+choice+"\nFaits : "+format_dossier(d)+"""
Première ligne exactement « À REVOIR » si un fait non documenté, un récit plat, une promesse non tenue, une phrase artificielle ou un manque de progression subsiste ; sinon « À LIRE PAR LE PROPRIÉTAIRE ». Ensuite explique les défauts concrets ou les forces, en citant de courtes phrases du texte. Ne certifie ni les droits, ni une validation artistique.""",350,.2)
    # A separate, non-executable scenario comes after the radio script.
    scenario=attempt("scenario",DIRECTOR,"Voix intégrale (à conserver mot pour mot) :\n"+choice+"\nDossier : "+format_dossier(d)+"\nPrincipes du montage : "+" ; ".join(ref["visual"])+"\nLeçons des neuf références : "+" ; ".join(ref["style"])+"""
Écris un vrai déroulé de réalisation en 5 à 9 moments liés au récit, sans grille technique. Pour chaque moment : cite exactement le passage de voix concerné, explique ce que voit le spectateur, comment cette image ou ce même espace évolue et ce qu'il comprend à cet instant. L'image doit faire autre chose que recopier la voix. Prévois une première image immédiatement identifiable, les micro-récompenses et le point de bascule, un temps pour observer, une conclusion. Si un média manque, écris « archive à rechercher » avec une description précise, sans inventer qu'elle est disponible ou libre. Ne demande pas d'illustration IA. Pas de diaporama, pas de mouvement gratuit, pas de générique. N'ajoute pas de faits ou d'images prétendument vus dans les références.""",1050,.55)
    if scenario:save(out/"scenario.md",scenario+"\n")
    n=len(words(choice));result={"id":d["id"],"category":d["category"],"words":n,"estimated_seconds_at_155_wpm":round(60*n/155,1),"status":"NEEDS_REVIEW" if defects or not final or not final.startswith("À LIRE PAR LE PROPRIÉTAIRE") or not scenario else "AUTHOR_REVIEW_CANDIDATE","mechanical_issues":defects,"errors":errors,"narration_sha256":hashlib.sha256(choice.encode()).hexdigest(),"human_review_required":True,"facts_independently_verified":False,"publication_allowed":False}
    dump(out/"result.json",result);return result
def run(root,out,categories,judge=ask):
    refs=references(root);rows=inventory(root);out.mkdir(parents=True,exist_ok=True)
    dump(out/"reference_scope.json",{"source":refs["source"],"portfolio_cycle":CYCLE,"voice":"Estelle (phase audio ultérieure)","stock_target":{"popular":10,"discoveries":6,"heritage":4},"publication_allowed":False})
    results=[];used=set()
    for i,cat in enumerate(categories):
        try:
            d=select(rows,cat,judge,used);used.update(r["id"] for r in rows if r["topic"]==d["topic"])
            result=write(d,refs,out/d["id"],judge)
        except (ValueError,OSError,TimeoutError,KeyError,TypeError) as exc:result={"category":cat,"status":"NO_SCRIPT","error":str(exc)}
        results.append(result);dump(out/"report.json",{"results":results,"publication_allowed":False})
        print(json.dumps(result,ensure_ascii=False),flush=True)
    # Scripts are not videos, no self-approval.
    return results
def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=ROOT);p.add_argument("--out",type=Path,required=True);p.add_argument("--category",choices=["popular","discoveries","heritage","pilot","ten"],default="pilot");args=p.parse_args()
    cats=("popular","discoveries","heritage") if args.category=="pilot" else CYCLE if args.category=="ten" else (args.category,)
    results=run(args.root,args.out,cats)
    if not any(r.get("narration_sha256") for r in results):raise SystemExit(1)
if __name__=="__main__":main()
