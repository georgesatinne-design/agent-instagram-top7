"""Casting de voix, indépendant du montage et de Buffer.
Trois interprétations inédites du même récit. Aucune voix précédemment refusée
n'est réutilisée comme référence. Pas de clonage d'une personne réelle."""
import argparse,json,math,re,subprocess
from pathlib import Path
from difflib import SequenceMatcher
from reel_parolier import spoken
TEXTS=[
    "Le savais-tu ? Dans cette BD, un lancer de brique, c'est une déclaration d'amour !",
    "Au début du vingtième siècle, le dessinateur George Herriman publie Krazy Kat dans les journaux américains.",
    "Krazy est amoureux d'une souris, Ignatz. Sauf qu'Ignatz déteste Krazy et lui lance des briques !",
    "Et là, surprise : Krazy prend ça pour une preuve d'affection.",
    "Ajoute à ça un policier amoureux de Krazy, qui passe son temps à vouloir arrêter Ignatz.",
    "Voilà le triangle amoureux imaginé par Herriman : un amour impossible, un policier protecteur... et une brique."
]
# Punctuation, not spoken instructions. A continuous take preserves identity.
TEXT="\n\n".join(TEXTS)
DIRECTIONS={
 'qwen-conversation':"Voix française native de France, adulte, conversation spontanée entre amis. Parle avec une énergie vive, autour de 175 mots par minute. La question d'ouverture est brève, curieuse, sans montée exagérée. Fais entendre l'étonnement sur le contraste entre la brique et l'amour, pas sur les noms. Raconte le contexte avec fluidité et précision, puis accélère légèrement le conflit. Mets un sourire discret dans la voix au mot surprise. La dernière phrase descend naturellement, avec une minuscule pause avant et une brique, comme une chute d'humour sec. Pas de voix publicitaire, pas de ton solennel, pas de diction syllabe par syllabe. Ne prononce aucun commentaire, uniquement le texte.",
 'qwen-complice':"Une voix de conteuse française native, adulte, spontanée, de registre médium, souriante mais pas chantante. On raconte une anecdote drôle à un ami, avec un début très direct, 170 à 180 mots par minute, des liaisons naturelles, des groupes de souffle fluides et des accents placés sur les informations qui surprennent. Le contraste entre déteste et preuve d'affection doit s'entendre. Contexte simple, intrigue plus animée, surprise amusée et chute très courte, malicieuse. Ni emphase artificielle sur chaque phrase, ni débit uniforme, ni voix de GPS. Respecte exactement les mots, sans ajout."
}
def norm(s):
    from reel_sync_story import tokens
    return tokens(s)
def audit(path,out):
    import soundfile as sf
    from faster_whisper import WhisperModel
    info=sf.info(str(path));duration=info.duration
    segments,_=WhisperModel('small',device='cpu',compute_type='int8',cpu_threads=4).transcribe(str(path),language='fr',word_timestamps=True,beam_size=5,temperature=0.0,condition_on_previous_text=False)
    heard=[]
    for seg in segments:
        for w in seg.words or []:
            if w.start is not None and w.end is not None and w.probability is not None:
                heard.append({'word':w.word,'start':w.start,'end':w.end,'confidence':w.probability})
    expected=norm(TEXT);observed=norm(' '.join(w['word'] for w in heard))
    matcher=SequenceMatcher(None,expected,observed,autojunk=False)
    match=sum(b.size for b in matcher.get_matching_blocks())
    issues=[{'type':op,'expected':expected[a:b],'observed':observed[c:d]} for op,a,b,c,d in matcher.get_opcodes() if op!='equal']
    count=len(re.findall(r"\b[\w]+(?:['’-][\w]+)*\b",TEXT))
    return {'duration_s':round(duration,3),'words':count,'wpm':round(count*60/duration,1),
            'coverage':round(match/max(1,len(expected)),3),'insertions':sum(max(0,d-c-(b-a)) for op,a,b,c,d in matcher.get_opcodes() if op in ('insert','replace')),
            'issues':issues,'heard':heard,'perceptual_validation':'NON_REALISEE'}
def main(engine,out):
    import numpy as np,soundfile as sf,torch
    torch.set_num_threads(4);torch.manual_seed(73 if engine=='qwen-conversation' else 159)
    out.mkdir(parents=True,exist_ok=True)
    (out/'script.txt').write_text(TEXT,encoding='utf8')
    raw=out/'prise_originale.wav'
    if engine.startswith('qwen'):
        from qwen_tts import Qwen3TTSModel
        model=Qwen3TTSModel.from_pretrained('Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign',device_map='cpu',dtype=torch.float32,attn_implementation='sdpa')
        # Générer une nouvelle voix, pas accélérer l'ancienne.
        wavs,sr=model.generate_voice_design(text=spoken(TEXT),language='French',instruct=DIRECTIONS[engine],max_new_tokens=4096)
        sf.write(raw,np.asarray(wavs[0],dtype=np.float32).reshape(-1),sr)
    elif engine=='kyutai':
        # Voix native intégrée, aucun échantillon de tiers. Essai privé seulement,
        # licence et éventuelle attribution à vérifier avant toute diffusion.
        subprocess.run(['pocket-tts','generate','--language','french_24l','--voice','estelle','--text',spoken(TEXT),'--output-path',str(raw)],check=True,timeout=900)
    else:raise ValueError('Moteur inconnu')
    data,sr=sf.read(raw)
    if not np.isfinite(data).all() or len(data)<sr*15 or np.max(np.abs(data))<.005:raise ValueError('Audio incomplet')
    final=out/'voix.wav'
    subprocess.run(['ffmpeg','-hide_banner','-v','error','-y','-i',str(raw),'-af','highpass=f=65,loudnorm=I=-16:TP=-2:LRA=9','-ar','48000','-ac','1','-c:a','pcm_s16le',str(final)],check=True,timeout=120)
    report=audit(final,out)
    report.update(engine=engine,publication=False,tempo_postproduction=1.0,objectif_wpm=[165,180])
    # La correction de débit est une variante d'écoute, jamais le remède au timbre.
    ratio=170/max(1,report['wpm'])
    if 1.025<=ratio<=1.12:
        variant=out/'variante_rythme.wav'
        subprocess.run(['ffmpeg','-v','error','-y','-i',str(final),'-af',f'atempo={ratio:.5f}','-c:a','pcm_s16le',str(variant)],check=True,timeout=60)
        report['variante']={'facteur':round(ratio,4),'wpm_estime':170}
    report['statut']='A_ECOUTER' if report['coverage']>=.90 and report['insertions']<=3 else 'TEXTE_A_VERIFIER'
    (out/'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print('CASTING_VOIX',engine,report['wpm'],report['coverage'],report['statut'])
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--engine',choices=['qwen-conversation','qwen-complice','kyutai'],required=True);a.add_argument('--out',type=Path,required=True)
    v=a.parse_args();main(v.engine,v.out)
