"""QC: distinguish intentional holds from visual inactivity; reject perpetual motion."""
import subprocess,numpy as np
def inspect_motion(path,shots):
    raw=subprocess.run(['ffmpeg','-v','error','-i',str(path),'-vf','scale=108:192,format=gray','-f','rawvideo','pipe:1'],check=True,capture_output=True,timeout=120).stdout
    f=np.frombuffer(raw,dtype=np.uint8).reshape(-1,192,108).astype(np.int16)
    if len(f)<2:raise ValueError('Vidéo vide')
    delta=np.abs(np.diff(f,axis=0)).mean(axis=(1,2))
    static=delta<.18;unmotivated=[];changes=[]
    for j,d in enumerate(delta):
        t=(j+1)/30
        shot=next((s for s in reversed(shots) if s['start']<=t),shots[0])
        events=[shot['start']]+[e['at'] for e in shot.get('events',[])]+[c['start'] for c in shot['captions']]
        if shot.get('action_at') is not None:events.append(shot['action_at'])
        # Ignore boundaries, then expect settled compositions outside finite events.
        if d>=.18 and not any(-.06<=t-a<=.46 for a in events):unmotivated.append(t)
        if d>=.18:changes.append(t)
    gap=max(np.diff([0]+changes+[len(f)/30]))
    ratio=len(unmotivated)/max(1,len(delta))
    report={'near_static_ratio':float(static.mean()),'unmotivated_motion_ratio':ratio,'max_visual_change_gap_s':float(gap),'frames':len(f)}
    if ratio>.05:raise ValueError('Mouvement hors événement narratif: '+str(report))
    if gap>4.5:raise ValueError('Plan sans évolution trop long: '+str(report))
    return report
