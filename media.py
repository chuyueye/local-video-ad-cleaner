import subprocess as s
import json, os, sys, hashlib, bisect
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parent
FF=['ffmpeg','-nostdin','-v','error','-xerror','-n']
def require(ok,msg):
    if not ok: raise ValueError(msg)

def probe(path):
    return json.loads(s.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',path]))

def packets(path):
 return [tuple(map(int,x[:4]))+(x[4].startswith(b'K'),) for x in (l.split(b',') for l in s.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_packets','-show_entries','packet=pts,dts,size,pos,flags','-of','csv=p=0',path]).splitlines())]
class Media:
    def __init__(self,path):
        self.path=Path(path).resolve()
        info=probe(self.path)
        self.streams=info['streams']
        self.origin=float(info['format'].get('start_time',0))
        self.video=next(t for t in self.streams if t['codec_type']=='video')
        v=self.video
        from fractions import Fraction
        self.tick=float(Fraction(v['time_base']))
        self.a=packets(self.path)
        self.p=sorted(i[0] for i in self.a)
        self.keys=[i for i,v in enumerate(self.a) if v[4]]
        require(self.keys and self.keys[0]==0 and len(set(self.p))==len(self.p),'不支持非关键帧起始或重复显示时间')
        self.t=np.array(self.p)*self.tick-self.origin
        self.hd=(v['width'],v['height'])==(1920,1080)
        self.end=self.t[-1]+float(np.median(np.diff(self.t)))
    def seek(self,i):
        return str(max(0,self.t[i]-.0001))
    def fingerprint(self,l,h):
        digest=hashlib.sha256()
        with self.path.open('rb') as fp:
            for _,_,size,pos,_ in self.a[l:h]:
                fp.seek(pos)
                digest.update(fp.read(size))
        return digest.hexdigest()
    def candidates(self):
        # 用解码时间间隔检测与主帧率不同的整段插播，边界必须是关键帧。
        dt=np.diff([v[1] for v in self.a])*self.tick
        normal=np.median(dt)
        ix=np.where((dt>0)&(np.abs(dt-normal)>.07*normal))[0]
        hits=[]
        for run in np.split(ix,np.where(np.diff(ix)>2)[0]+1):
            if len(run)<30: continue
            l=min(self.keys,key=lambda k:abs(k-int(run[0])))
            h=min(self.keys,key=lambda k:abs(k-int(run[-1])-1))
            if abs(l-run[0])>2 or abs(h-run[-1]-1)>2 or h<=l:continue
            if 2<=self.t[h]-self.t[l]<=180:
                hits.append(dict(start=float(self.t[l]),end=float(self.t[h]),l=l,h=h,sha256=self.fingerprint(l,h)))
        return hits
