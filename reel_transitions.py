"""Transitions cinématographiques bornées à la zone des archives.
Sous-titres et signature de la nouvelle séquence restent toujours nets."""
from PIL import Image,ImageDraw
BOX=(0,190,720,875)
LIBRARY=('cut','dissolve','slide','panel_wipe','diagonal','iris')
def choose(previous,current):
    if previous is None:return 'cut'
    if previous['scene']==current['scene']:return 'cut' if current['shot']%2==0 else 'slide'
    return ('panel_wipe','dissolve','diagonal','iris')[(current['scene']-2)%4]
def apply(previous,current,kind,progress):
    if kind not in LIBRARY:raise ValueError('Transition inconnue')
    if previous is None or kind=='cut' or progress>=1:return current
    t=max(0.,min(1.,progress));t=t*t*(3-2*t)
    old=previous.crop(BOX);new=current.crop(BOX);w,h=new.size
    if kind=='dissolve':region=Image.blend(old,new,t)
    elif kind=='slide':
        region=old.copy();x=round(w*t);region.paste(old,(-x,0));region.paste(new,(w-x,0))
    else:
        mask=Image.new('L',(w,h));d=ImageDraw.Draw(mask)
        if kind=='panel_wipe':d.rectangle((0,0,round(w*t),h),fill=255)
        elif kind=='diagonal':
            edge=round((w+h)*t)
            d.polygon(((0,0),(edge,0),(edge-h,h),(0,h)),fill=255)
        elif kind=='iris':
            r=round((w*w+h*h)**.5/2*t)
            d.ellipse((w//2-r,h//2-r,w//2+r,h//2+r),fill=255)
        region=Image.composite(new,old,mask)
    output=current.copy();output.paste(region,BOX[:2]);return output
