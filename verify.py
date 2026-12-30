from media import *
from detect import detect

def audio_hash(path):
    return s.check_output(FF+['-i',path,'-map','0:a','-c','copy','-f','hash','-hash','sha256','-']).decode().strip()

def verify(m,path,blocks):
    q=Media(path)
    require(m.p==q.p and m.tick==q.tick and len(m.a)==len(q.a),'显示时间或帧数不一致')
    require([p[1] for p in m.a]==[p[1] for p in q.a],'解码时间不一致')
    changed=np.zeros(len(m.a),dtype=bool)
    for l,h,_ in blocks:changed[l:h]=True
    with m.path.open('rb') as src,path.open('rb') as dst:
        for i,(a,b) in enumerate(zip(m.a,q.a)):
            if not changed[i]:
                src.seek(a[3])
                dst.seek(b[3])
                require(a[2]==b[2] and src.read(a[2])==dst.read(b[2]),f'直复制包不同 {i}')
    digest=None
    if any(v['codec_type']=='audio' for v in m.streams):
        digest=audio_hash(m.path)
        require(digest==audio_hash(path),'音频校验失败')
    s.run(FF+['-i',path,'-fps_mode','passthrough','-enc_time_base:v','demux','-f','null','-'],check=True)
    require(not detect(q),'仍检出广告模板，未发布成片')
    return dict(frames=len(m.a),copied=int((~changed).sum()),encoded=int(changed.sum()),audio=digest,decode=True)
