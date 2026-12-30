"""非分片 MP4，重建视频索引；按原顺序复制音频和未改动的样本。"""
from media import *

def layout(src):
    length=os.fstat(src.fileno()).st_size
    header=mo=b''
    begin=end=None
    while src.tell()<length:
        base=src.tell()
        head=src.read(8)
        n=int.from_bytes(head[:4],'big')
        kind=head[4:]
        require(8<=n<=length-base,'不支持扩展长度或损坏的 MP4')
        if kind==b'mdat':
            require(begin is None,'暂不支持多个 mdat')
            begin,end=base+8,base+n
            src.seek(end)
        elif kind==b'moov':
            require(not mo and n<256*1024**2,'不支持该 moov')
            mo=head+src.read(n-8)
        else:
            require(kind in (b'ftyp',b'free',b'wide',b'skip') and n<16*1024**2,'不支持分片或特殊封装')
            header+=head+src.read(n-8)
    require(begin and mo and b'co64' not in mo and b'ctts' in mo and b'stss' in mo and mo.count(b'avcC')==1,'需要带 stco/ctts/stss 的普通 AVC MP4')
    return header,mo,begin,end,len(header)+8-begin

def mux(m,ranges,work,out):
    require(__debug__,'请勿使用 python -O')
    with m.path.open('rb') as src:
        _build(m,ranges,work,out,src)

def _build(m,ranges,work,out,src):
    A,P=m.a,m.p
    U=lambda b: int.from_bytes(b[:4],'big')
    D=lambda n: int(n).to_bytes(4,'big')
    def box(k,b):return D(len(b)+8)+k+b
    def boxes(b):
     i=0
     while i<len(b):
      n=U(b[i:i+4]);require(n>=8 and i+n<=len(b),'无效 MP4 索引')
      yield b[i+4:i+8],b[i+8:i+n]
      i+=n
    def avcc(fn):
     with open(fn,'rb') as fp:
      data=fp.read()
      i=data.index(b'avcC')
      return data[i+4:i-4+U(data[i-4:i])]
    def pars(c):
     l=int.from_bytes(c[6:8],'big')+8
     assert c[5]==225 and c[l]==1
     return c[6:l],c[l+1:l+3+int.from_bytes(c[l+1:l+3],'big')]
    new=pars(avcc(work/'0.mp4'))
    B=A.copy()
    replace={}
    for n,(l,h,items) in enumerate(ranges):
     path=work/f'{n}.mp4'
     tmp=packets(path)
     require(len(tmp)==h-l and pars(avcc(path))==new,'局部编码帧数或参数集不一致')
     rank={v:i for i,v in enumerate(sorted(q[0] for q in tmp))}
     with open(path,'rb') as fp:
      for j,(pt,dt,sz,pos,key) in enumerate(tmp):
       idx=l+j
       fp.seek(pos)
       data=fp.read(sz)
       assert len(data)==sz
       replace[idx]=data
       B[idx]=(P[l+rank[pt]],A[idx][1],sz,A[idx][3],key)
    from itertools import groupby,accumulate
    header,mo,begin,end,shift=layout(src)
    pos=[v[3] for v in A]
    assert pos==sorted(pos)
    delta=list(accumulate((y[2]-x[2] for x,y in zip(A,B)),initial=0))
    def pack(seq):
     return np.array(seq,dtype='>u4').tobytes()
    def rewrite(data,video=False):
     buf=[]
     for k,b in boxes(data):
      if k in (b'trak',b'mdia',b'minf',b'stbl'):
       b=rewrite(b,b'vide' in b and b'avcC' in b if k==b'trak' else video)
      elif k==b'stco':
       off=np.frombuffer(b[8:],dtype='>u4').astype(np.int64)
       b=b[:8]+pack(off+shift+np.array(delta)[np.searchsorted(pos,off)])
      elif video:
       if k==b'stsz':
        assert b[12:]==pack([v[2] for v in A])
        b=b[:12]+pack([v[2] for v in B])
       if k==b'stss':
        keys=[j+1 for j,v in enumerate(B) if v[4]]
        b=b[:4]+D(len(keys))+pack(keys)
       if k==b'ctts':
        a=np.frombuffer(b[8:],dtype='>u4').reshape(-1,2)
        assert np.array_equal(np.repeat(a[:,1],a[:,0].astype(int)),[v[0]-v[1] for v in A])
        rows=[(len(list(g)),d) for d,g in groupby(v[0]-v[1] for v in B)]
        require(min(d for _,d in rows)>=0,'源片解码延迟不足以容纳新 B 帧')
        b=b[:4]+D(len(rows))+pack(rows)
       if k==b'stsd':
        i=b.index(b'avcC')-4
        c=b[i+8:i+U(b[i:])]
        x,y=pars(c)
        cc=c[:5]+bytes([226])+x+new[0]+bytes([2])+y+new[1]+c[7+len(x)+len(y):]
        assert b[12:16]==b'avc1'
        b=b[:8]+D(U(b[8:])+len(cc)-len(c))+b[12:i]+box(b'avcC',cc)+b[i+8+len(c):]
      buf.append(box(k,b))
     return b''.join(buf)
    meta=box(b'moov',rewrite(mo[8:]))
    
    def write():
     with open(out,'xb') as dst:
      dst.write(header+D(end-begin+8+delta[-1])+b'mdat')
      src.seek(begin)
      def until(t):
       while src.tell()<t:
        data=src.read(min(t-src.tell(),8388608));require(data,'源文件读取中断')
        dst.write(data)
      for j,data in replace.items():
       until(pos[j]);assert src.tell()==pos[j]
       src.seek(A[j][2],1);dst.write(data)
      until(end)
      assert dst.tell()==end+shift+delta[-1]
      dst.write(meta)
    
    
    write()
