"""Contrat d'export du laboratoire seulement; aucune mutation de publication."""
import json
import subprocess
from pathlib import Path
from reel_manual import need

COLOR_FILTER='scale=out_color_matrix=bt709,format=yuv420p,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709'

def validate_streams(data):
    vs=[s for s in data['streams'] if s['codec_type']=='video']
    aa=[s for s in data['streams'] if s['codec_type']=='audio']
    need(len(vs)==len(aa)==1,'Flux non conformes')
    v,a=vs[0],aa[0]
    need((v.get('width'),v.get('height'),v.get('codec_name'),v.get('pix_fmt'),v.get('profile'))==(1080,1920,'h264','yuv420p','High'),'Master image non conforme')
    need(all(v.get(k)=='bt709' for k in ('color_space','color_primaries','color_transfer')),'Couleur master non Rec.709 : '+str({k:v.get(k) for k in ('color_space','color_primaries','color_transfer')}))
    n,d=map(int,v['avg_frame_rate'].split('/'))
    need(d>0 and n/d==30,'Cadence master non conforme')
    need((a.get('codec_name'),str(a.get('sample_rate')),a.get('channels'))==('aac','48000',2),'Audio master non conforme')
    return {'video':{k:v.get(k) for k in ('width','height','codec_name','profile','pix_fmt','avg_frame_rate','color_space','color_primaries','color_transfer','bit_rate')},
            'audio':{k:a.get(k) for k in ('codec_name','sample_rate','channels','bit_rate')},
            'publication_allowed':False,'bitrate_note':'VBR CRF 17, plafonné 18 Mbit/s; débit mesuré, pas un minimum artificiel'}
def export_contract(path):
    path=Path(path)
    r=subprocess.run(['ffprobe','-v','error','-show_streams','-of','json',str(path)],check=True,capture_output=True,timeout=60)
    return {**validate_streams(json.loads(r.stdout)),'bytes':path.stat().st_size}
