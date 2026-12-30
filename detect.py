"""按像素对齐匹配。只对已有模板的布局做自动处理。"""
from media import *
R=[(440,860,1040,116),(1400,780,480,232),(80,40,1760,64),(460,8,1000,48)]
LABEL=['片头双行','右下角','顶部横幅','来源文字']

def raw(args,w,h):
    with s.Popen(FF+args+['-an','-fps_mode','passthrough','-enc_time_base:v','demux','-pix_fmt','gray','-f','rawvideo','-'],stdout=s.PIPE) as p:
        while True:
            buf=p.stdout.read(w*h)
            if not buf:break
            require(len(buf)==w*h,'检测帧读取不完整')
            yield np.frombuffer(buf,np.uint8).reshape(h,w)
        require(p.wait()==0,'解码失败')

class Pattern:
    def __init__(self,j):
        self.j=j
        with np.load(ROOT/'patterns'/f'{j}.npz') as z:
            self.groups=[]
            for key in ('light','dark'):
                y,x=np.where(z[key])
                step=max(1,len(x)//1800)
                self.groups.append((y[::step],x[::step]))
    def score(self,img,scale=1):
        a,b=[img[y//scale,x//scale].mean() for y,x in self.groups]
        return float(a-b)
    def refine(self,m,l,h):
        x,y,w,d=R[self.j]
        args=['-ss',m.seek(l),'-i',m.path,'-frames:v',str(h-l),'-vf',f'crop={w}:{d}:{x}:{y}']
        marks=[self.score(img)>(75 if self.j==3 else 115) for img in raw(args,w,d)]
        require(len(marks)==h-l,'边界解码帧数不匹配')
        return np.flatnonzero(marks)+l

def detect(m):
    if not m.hd or not (ROOT/'patterns').is_dir():return []
    pats=[Pattern(i) for i in range(4)]
    hits=[[] for _ in pats]
    args=['-skip_frame','nokey','-i',m.path,'-vf','scale=960:540:flags=area']
    n=0
    for idx,img in enumerate(raw(args,960,540)):
        n+=1
        require(idx<len(m.keys),'关键帧数异常')
        for j,(x,y,w,h) in enumerate(R):
            crop=img[y//2:(y+h)//2,x//2:(x+w)//2]
            if pats[j].score(crop,2)>(42 if j==3 else 65):
                hits[j].append(idx)
    require(n==len(m.keys),'关键帧与索引不一致')
    events=[]
    for j,indices in enumerate(hits):
        for cluster in np.split(indices,np.where(np.diff(indices)>2)[0]+1):
            if not len(cluster):continue
            l=m.keys[max(0,cluster[0]-1)]
            h=m.keys[cluster[-1]+1] if cluster[-1]+1<n else len(m.a)
            ids=pats[j].refine(m,l,h)
            for run in np.split(ids,np.where(np.diff(ids)>1)[0]+1):
                if len(run)<6:continue
                start,end=int(run[0]),int(run[-1])+1
                events.append(dict(j=j,label=LABEL[j],l=start,h=end,start=float(m.t[start]),end=float(m.t[end]) if end<len(m.a) else m.end))
    return sorted(events,key=lambda e:e['l'])

def check_bars(m,events):
    """在处理前抽查黑边。若固定布局不适用，不用黑色覆盖电影画面。"""
    for ev in events:
        start=ev['l']
        length=ev['h']-start
        top=ev['j'] in (2,3)
        y=0 if top else 940
        for idx in (start,start+length//2,start+length-1):
            args=['-ss',m.seek(idx),'-i',m.path,'-frames:v','1','-vf',f'crop=1920:140:0:{y}']
            im,=list(raw(args,1920,140))
            # 避开正中双语字幕，检查广告邻近的背景。
            if top:
                area=im[3:125]
                black=(area<24).mean()>.67
            else:
                edges=np.concatenate((im[2:65,:320],im[2:65,1880:]),axis=1)
                black=(edges<24).mean()>.90
            require(black,f"{ev['start']:.2f} 秒处黑边布局不符，已取消自动修补")
