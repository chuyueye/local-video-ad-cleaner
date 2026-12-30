"""根据用户提供的四个起始秒数，在本机生成固定布局的模板。"""
from pathlib import Path
import numpy as np,subprocess as s,sys
if __name__!='__main__': raise SystemExit('请直接运行')
f=str(Path(sys.argv[1]).resolve())
starts=list(map(float,sys.argv[2:]))
if len(starts)!=4 or min(starts)<0:raise SystemExit('需要四个非负起始秒数')
folder=Path(__file__).resolve().parent/'patterns'
folder.mkdir(exist_ok=False)
import os
os.chdir(folder)
def frames(t,d,rect,rate=''):
 x,y,w,h=rect
 p=s.Popen(['ffmpeg','-v','error','-ss',str(t),'-i',f,'-t',str(d),'-vf',f'crop={w}:{h}:{x}:{y}'+rate,'-pix_fmt','gray','-f','rawvideo','-'],stdout=s.PIPE)
 while True:
  a=p.stdout.read(w*h)
  if not a:break
  yield np.frombuffer(a,np.uint8).reshape(h,w)
 assert p.wait()==0
R=[(440,860,1040,116),(1400,780,480,232),(80,40,1760,64),(460,8,1000,48)]

from PIL import Image,ImageFilter
for j,t in enumerate(starts[:2]):
 x,y,w,h=R[j]
 a=np.stack(list(frames(t,56,R[j],',fps=1')))
 m=np.percentile(a,10,axis=0)>140
 if j==0:m[111:]=False
 im=Image.fromarray(m.astype('uint8')*255).filter(ImageFilter.MaxFilter(9))
 full=Image.new('L',(1920,1080));full.paste(im,(x,y))
 full.paste(0,(0,940,1920,1080))
 full.save(str(j)+'.png')
 print(j,m.sum())


a=np.stack(list(frames(starts[0],56,R[0],',fps=1')))
m=np.percentile(a,10,axis=0)>140
m[112:]=False
im=Image.fromarray(m.astype('uint8')*255).filter(ImageFilter.MaxFilter(7)).crop((0,80,1040,116))
png=Image.new('RGBA',im.size);png.putalpha(im);png.save('sub.png')

# 固定文字亮部和周围的暗描边。不保存样片背景。
for j,t in enumerate(starts):
    r=R[j]
    samples=np.stack(list(frames(t,3 if j==3 else 55,r,',fps=2')))
    core=np.percentile(samples,10,axis=0)>(100 if j==3 else 145)
    if j==0: core[112:]=False
    def expand(m,n):
        return np.array(Image.fromarray(m.astype('uint8')*255).filter(ImageFilter.MaxFilter(n)))>0
    dark=expand(core,9)&~expand(core,3)&(np.percentile(samples,90,axis=0)<90)
    np.savez_compressed(f'{j}.npz',light=core,dark=dark)
    print(j,core.sum(),dark.sum())
