"""Independent local neural French voice. No API billing, no voice cloning.
Supertonic official Python SDK; built-in styles only. All choices remain provisional.
"""
from functools import lru_cache
from pathlib import Path
@lru_cache(maxsize=1)
def model():
    from supertonic import TTS
    return TTS(model='supertonic-3',auto_download=True)
def synthesize(text,path,voice):
    if voice not in ('F3','M1'):raise ValueError('Voice style not allowed')
    tts=model();style=tts.get_voice_style(voice_name=voice)
    wav,_=tts.synthesize(text,voice_style=style,lang='fr',speed=.92,total_steps=8)
    tts.save_audio(wav,str(path))
    if not Path(path).is_file() or Path(path).stat().st_size==0:raise ValueError('Synthèse alternative vide')
