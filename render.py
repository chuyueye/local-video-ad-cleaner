"""只编码命中广告的闭合 GOP。所有临时媒体写入任务隔离目录。"""
from media import *
from shutil import copyfile
from PIL import Image, ImageFilter

def plan(m,events):
    keys=m.keys+[len(m.a)]
    blocks=[]
    for ev in sorted(events,key=lambda e:e['l']):
        l=keys[bisect.bisect_right(keys,ev['l'])-1]
        h=keys[bisect.bisect_left(keys,ev['h'])]
        if blocks and l<=blocks[-1][1]:
            l,old_end,items=blocks.pop()
            h=max(old_end,h)
        else: items=[]
        blocks.append((l,h,items+[ev]))
    for l,h,_ in blocks:
        require(sorted(x[0] for x in m.a[l:h])==m.p[l:h],'开放 GOP 跨越边界，取消写入')
    return blocks

def encode(m,blocks,work):
    for name in ('0.png','1.png','sub.png'):
        copyfile(ROOT/'patterns'/name,work/name)
    with np.load(ROOT/'patterns'/'1.npz') as z:
        alpha=Image.fromarray(z['light'].astype('uint8')*255).filter(ImageFilter.MaxFilter(7)).crop((0,160,480,232))
        im=Image.new('RGBA',alpha.size)
        im.putalpha(alpha)
        im.save(work/'right.png')
    for n,(l,h,items) in enumerate(blocks):
        print(f'  局部编码 {n+1}/{len(blocks)}，{h-l} 帧',flush=True)
        cmd=FF+['-filter_complex_threads','4','-ss',m.seek(l),'-i',m.path]
        graph=''
        last='[0:v]'
        track=0
        for i,ev in enumerate(items):
            j=ev['j']
            on=f"enable='between(n,{ev['l']-l},{ev['h']-l-1})'"
            result=f'[out{i}]'
            if j>=2:
                box='60:30:1800:86' if j==2 else '450:0:1020:60'
                graph+=f'{last}drawbox={box}:black:t=fill:{on}{result};'
            else:
                track+=1
                cmd+=['-i','sub.png' if j==0 else 'right.png']
                x=440 if j==0 else 1400
                crop,xy=('944:20:488:900','488:920') if j==0 else ('320:18:1552:904','1552:922')
                graph+=(f'{last}[{track}:v]overlay={x}:940:{on},removelogo={j}.png:{on},split[m{i}][a{i}];'
                        f'[a{i}]crop={crop},vflip[b{i}];[m{i}][b{i}]overlay={xy}:{on}{result};')
            last=result
        size=sum(v[2] for v in m.a[l:h])
        fps=round(1/np.median(np.diff(m.t[l:h])))
        require(20<=fps<=30,'当前仅支持 20–30 帧视频')
        rate=int(size*8*fps/(h-l))
        path=work/f'{n}.mp4'
        cmd+=['-filter_complex',graph+last+f'settb=1/{fps*1000},setpts=N*1000[v]',
              '-map','[v]','-frames:v',str(h-l),'-r',str(fps),'-an','-c:v','libx264',
              '-preset','medium','-profile:v','high','-level:v','4.0','-b:v',str(rate),
              '-x264-params','aud=1:repeat-headers=1:sps-id=1:keyint=50:open-gop=0:ref=3:threads=12',
              '-video_track_timescale',str(fps*1000),path]
        s.run(cmd,check=True,cwd=work)
