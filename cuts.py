"""仅剪切用户明确确认过的完整视频包序列。"""
from media import *

def cut(m,hits,work):
    require(len(m.streams)<=2 and all(x['codec_type'] in ('audio','video') for x in m.streams),'插播剪切暂不支持额外轨道')
    require(all(e['l']>0 and e['h']<len(m.a) for e in hits),'仅支持片中独立插播')
    parts=list(zip([0]+[e['h'] for e in hits],[e['l'] for e in hits]+[len(m.a)]))
    expected=[packet for l,h in parts for packet in m.a[l:h]]
    require(all(l<h for l,h in parts),'插播范围重叠')
    def filters(video):
        drop=[]
        shift=[]
        for e in hits:
            left,right=e['start']+m.origin,e['end']+m.origin
            if video:
                drop.append(f"between(n,{e['l']},{e['h']-1})")
            else:
                drop.append(f"gte(pts*tb,{left-.000001})*lt(pts*tb,{right-.000001})")
            shift.append(f"gte(PTS*TB,{right-.000001})*round({right-left}/TB)")
        offset='+'.join(shift)
        return "noise=drop='"+'+'.join(drop)+"',setts=pts='PTS-("+offset+")':dts='DTS-("+offset+")'"
    out=work/'cut.mp4'
    cmd=FF+['-copyts','-i',m.path,'-map','0','-c','copy','-bsf:v',filters(True)]
    if len(m.streams)>1:cmd+=['-bsf:a',filters(False)]
    s.run(cmd+[out],check=True)
    q=Media(out)
    require(len(q.a)==len(expected),'剪切后视频包数量不符')
    with m.path.open('rb') as src,out.open('rb') as dst:
        for a,b in zip(expected,q.a):
            src.seek(a[3])
            dst.seek(b[3])
            require(a[2]==b[2] and src.read(a[2])==dst.read(b[2]),'剪切后视频包内容不符')
    require(abs(q.end-(m.end-sum(e['end']-e['start'] for e in hits)))<.12,'剪切后时长不符')
    if len(m.streams)>1:
        require(len(q.streams)==len(m.streams),'音频缺失')
        def times(path):
            return np.array([float(i.split(b',')[0]) for i in s.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_entries','packet=pts_time','-of','csv=p=0',path]).splitlines() if i])
        def audio_packets(path):
            lines=s.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_entries','packet=pts_time,size,pos','-of','csv=p=0',path]).splitlines()
            return [line.split(b',')[:3] for line in lines if line and len(line.split(b','))>=3]
        before=audio_packets(m.path)
        after=audio_packets(out)
        kept=[v for v in before if not any(e['start']+m.origin-.000001<=float(v[0])<e['end']+m.origin-.000001 for e in hits)]
        require(len(kept)==len(after),'剪切后音频包数量异常')
        with m.path.open('rb') as src,out.open('rb') as dst:
            for (_,sz,p),(_,sz2,p2) in zip(kept,after):
                src.seek(int(p))
                dst.seek(int(p2))
                require(sz==sz2 and src.read(int(sz))==dst.read(int(sz2)),'剪切后音频包内容不符')
        t=times(out)
        require(np.all(np.diff(t)>0) and np.diff(t).max()<.15 and abs(t[-1]-q.end)<.2,'音频时间异常')
    return q
