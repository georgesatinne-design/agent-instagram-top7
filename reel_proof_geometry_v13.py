"""Source-space geometry for documentary evidence, independent of subject.
A verified source rectangle is projected through the very same crop, scale,
and rotation as the displayed raster. Never infer a historical region from
an arbitrary screen box. This module has no network or publication access.
"""
from dataclasses import dataclass
import math
from PIL import Image,ImageDraw

def require(test,message):
    if not test:raise ValueError(message)

@dataclass(frozen=True)
class ProofTransform:
    source_size:tuple
    crop:tuple
    box:tuple
    angle:float=0.
    def __post_init__(self):
        sw,sh=self.source_size;l,t,r,b=self.crop;x,y,w,h=self.box
        require(all(math.isfinite(v) for v in (*self.source_size,*self.crop,*self.box,self.angle)),'Non-finite geometry')
        require(sw>0 and sh>0 and 0<=l<r<=sw and 0<=t<b<=sh,'Crop outside source')
        require(w>0 and h>0,'Invalid viewport')
    @property
    def trig(self):
        a=math.radians(self.angle);return math.cos(a),math.sin(a)
    @property
    def center(self):
        x,y,w,h=self.box;return x+w/2,y+h/2
    @property
    def scale(self):
        l,t,r,b=self.crop;w,h=r-l,b-t;c,s=self.trig
        return min(self.box[2]/(abs(w*c)+abs(h*s)),self.box[3]/(abs(w*s)+abs(h*c)))
    def point(self,x,y):
        l,t,r,b=self.crop;c,s=self.trig;cx,cy=self.center
        dx=(x-(l+r)/2)*self.scale;dy=(y-(t+b)/2)*self.scale
        return cx+dx*c-dy*s,cy+dx*s+dy*c
    def polygon(self,region):
        l,t,r,b=region;cl,ct,cr,cb=self.crop
        require(cl<=l<r<=cr and ct<=t<b<=cb,'Annotation region is not visible in displayed crop')
        return [self.point(x,y) for x,y in ((l,t),(r,t),(r,b),(l,b))]
    def raster(self,source):
        require(source.size==tuple(self.source_size),'Wrong archive dimensions')
        l,t,r,b=self.crop
        tile=source.crop(tuple(self.crop)).resize((max(1,round((r-l)*self.scale)),max(1,round((b-t)*self.scale))),Image.Resampling.LANCZOS).convert('RGBA')
        if abs(self.angle%360)>1e-8:tile=tile.rotate(-self.angle,Image.Resampling.BICUBIC,expand=True)
        cx,cy=self.center
        return tile,(round(cx-tile.width/2),round(cy-tile.height/2))
    def draw_outline(self,overlay,region,colour,width=3):
        pts=self.polygon(region);ImageDraw.Draw(overlay).line(pts+[pts[0]],fill=colour,width=width,joint='curve')
    def assert_inside(self,region,tolerance=2):
        x,y,w,h=self.box
        require(all(x-tolerance<=a<=x+w+tolerance and y-tolerance<=b<=y+h+tolerance for a,b in self.polygon(region)),'Projected evidence outside viewport')

def reading_order(regions,angle):
    """Only for a rectangular reading grid explicitly verified in the dossier.
    The input order is the original reading order; a 180 degree turn reverses it.
    No assertion is made for another cultural reading convention or rotation."""
    require(angle in (0,180),'Reading order requires an explicit 0 or 180 degree orientation')
    require(len(regions)>0 and len({tuple(r) for r in regions})==len(regions),'Invalid panel inventory')
    return list(regions if angle==0 else reversed(regions))

def selftest():
    from PIL import Image
    page=(1025,608);region=(688,3,1022,269);crop=(0,0,*page);box=(37,280,600,490)
    a=ProofTransform(page,crop,box,0);b=ProofTransform(page,crop,box,180)
    for p,q in zip(a.polygon(region),b.polygon(region)):
        assert all(abs(x+y-2*z)<1e-7 for x,y,z in zip(p,q,a.center))
    for angle in range(0,181,5):
        transform=ProofTransform(page,crop,box,angle);transform.assert_inside(region);transform.assert_inside(crop)
    # Synthetic colour raster only for mathematical testing, never a film asset.
    im=Image.new('RGB',page,'white');tile,xy=b.raster(im);assert tile.width<=box[2]+2 and tile.height<=box[3]+2
    try:a.polygon((1000,0,1100,100))
    except ValueError:pass
    else:raise AssertionError('Off-source annotation was accepted')
    assert reading_order([crop,region],180)==[region,crop]
    print('Proof geometry: continuous rotation, source bounds, and reading order passed')
if __name__=='__main__':selftest()
