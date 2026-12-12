"""Contrôle du fichier effectivement encodé, sans mutation Buffer."""
import json,re,math,subprocess
from pathlib import Path

def parse_diagnostics(stderr):
    black=[float(x) for x in re.findall(r'black_duration:([0-9.]+)',stderr)]
    silent=[float(x) for x in re.findall(r'silence_duration:\s*([0-9.]+)',stderr)]
    means=re.findall(r'mean_volume:\s*(-?(?:[0-9.]+|inf)) dB',stderr)
    peaks=re.findall(r'max_volume:\s*(-?(?:[0-9.]+|inf)) dB',stderr)
    return {'longest_black_s':max(black,default=0),'longest_silence_s':max(silent,default=0),
            'mean_db':float(means[-1]) if means else None,'peak_db':float(peaks[-1]) if peaks else None}
def validate(report):
    if report['longest_black_s']>.5:raise ValueError('Séquence noire')
    if report['longest_silence_s']>1.5:raise ValueError('Silence prolongé')
    mean=report['mean_db'];peak=report['peak_db']
    if mean is None or peak is None or not math.isfinite(mean) or not math.isfinite(peak) or not -32<=mean<=-7 or peak>-.05:raise ValueError('Niveau sonore hors gabarit')
    return report
def inspect(path,expected):
    path=Path(path)
    probe=subprocess.run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)],check=True,capture_output=True,timeout=60)
    data=json.loads(probe.stdout)
    videos=[s for s in data['streams'] if s['codec_type']=='video'];audios=[s for s in data['streams'] if s['codec_type']=='audio']
    if len(videos)!=1 or len(audios)!=1:raise ValueError('Flux audio vidéo invalides')
    v,a=videos[0],audios[0]
    if (v.get('width'),v.get('height'),v.get('pix_fmt'),v.get('codec_name'))!=(1080,1920,'yuv420p','h264') or a.get('codec_name')!='aac':raise ValueError('Format vidéo invalide')
    n,d=map(int,v['avg_frame_rate'].split('/'))
    if d<=0 or abs(n/d-30)>.05:raise ValueError('Cadence vidéo invalide')
    vd=float(v['duration']);ad=float(a['duration'])
    if not all(math.isfinite(x) and x>0 for x in (vd,ad,expected)):raise ValueError('Durées invalides')
    starts=[float(stream.get('start_time',0)) for stream in (v,a)]
    if not all(map(math.isfinite,starts)) or abs(starts[0]-starts[1])>.20:
        raise ValueError('Départ audio et vidéo désynchronisé')
    if abs(vd-ad)>.20 or abs(vd-expected)>.20:raise ValueError('Durées désynchronisées')
    scan=subprocess.run(['ffmpeg','-hide_banner','-nostats','-v','info','-xerror','-i',str(path),'-vf','blackdetect=d=0.5:pix_th=0.10','-af','silencedetect=n=-42dB:d=1.5,volumedetect','-f','null','-'],capture_output=True,timeout=120)
    if scan.returncode:raise ValueError('Décodage intégral échoué')
    report=validate(parse_diagnostics(scan.stderr.decode('utf8','replace')))
    return {**report,'video_seconds':vd,'audio_seconds':ad,'fps':n/d,'decode':'OK','etat':'VALIDE'}
