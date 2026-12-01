"""Motion guard: whole-frame differences and static runs, not a claim of artistic quality."""
import subprocess,numpy as np
def inspect_motion(path):
    raw=subprocess.run(['ffmpeg','-v','error','-i',str(path),'-vf','scale=108:192,format=gray','-f','rawvideo','pipe:1'],check=True,capture_output=True,timeout=120).stdout
    f=np.frombuffer(raw,dtype=np.uint8).reshape(-1,192,108).astype(np.int16)
    if len(f)<2:raise ValueError('Vidéo vide')
    delta=np.abs(np.diff(f,axis=0)).mean(axis=(1,2))
    static=delta<.18;longest=run=0
    for b in static:
        run=run+1 if b else 0;longest=max(longest,run)
    report={'near_static_ratio':float(static.mean()),'longest_static_s':longest/30,'frames':len(f)}
    if longest>45 or static.mean()>.65:raise ValueError('Montage trop immobile: '+str(report))
    return report
