"""离线批量去广告入口。"""
import argparse, datetime, tempfile, traceback, shutil
from media import *
from detect import detect,check_bars
from cuts import cut
from render import plan,encode
from mux import mux,layout
from verify import verify

DEST='去广告输出'
TAG=' [自动去广告]'
def collect(paths,recursive):
    seen=set()
    for arg in paths:
        p=Path(arg).resolve()
        if p.is_file():
            entries=[(p,Path())]
        elif p.is_dir():
            entries=[]
            for base,dirs,files in os.walk(p):
                dirs[:]=[d for d in dirs if recursive and d!=DEST and not d.startswith('.clean-') and not os.path.islink(Path(base)/d)]
                for name in sorted(files):
                    q=Path(base)/name
                    if q.suffix.lower()=='.mp4' and not q.stem.endswith((TAG,'[局部去广告]','[深度去广告]')):
                        entries.append((q,q.parent.relative_to(p)))
        else: raise FileNotFoundError(p)
        for q,rel in entries:
            if q not in seen:
                seen.add(q)
                yield q,rel

def process(path,dest,args,report,trust):
    out=dest/(path.stem+TAG+'.mp4')
    if not args.scan and out.exists():return '跳过已有结果'
    require(path.suffix.lower()=='.mp4','当前仅支持 MP4')
    m=Media(path)
    require(sum(x['codec_type']=='video' for x in m.streams)==1,'仅支持单视频轨')
    report.update(source_bytes=path.stat().st_size,duration=m.end,hd_template=m.hd)
    candidates=m.candidates()
    report['插播候选']=candidates
    for e in candidates:
        e['approved']=e['sha256'] in trust
        print('  插播',round(e['start'],3),round(e['end'],3),e['sha256'],'已确认' if e['approved'] else '待确认',flush=True)
    approved=[e for e in candidates if e['approved']]
    if args.scan:
        report['原片文字区间']=detect(m)
        return '仅检测，文字命中 '+str(len(report['原片文字区间']))+('（分辨率无对应模板）' if not m.hd else '')
    with tempfile.TemporaryDirectory(prefix='.clean-',dir=dest) as tmp:
        work=Path(tmp)
        if approved:
            m=cut(m,approved,work)
            report['剪切后字节']=m.path.stat().st_size
        print('  检测固定文字',flush=True)
        events=detect(m)
        report['剪切后文字区间']=events
        if not events and not approved:
            return '未命中已确认广告，未生成视频' if m.hd else '无对应分辨率模板，未生成视频'
        blocks=plan(m,events)
        report['重编码帧区间_左闭右开']=[[l,h] for l,h,_ in blocks]
        result=m.path
        if blocks:
            v=m.video
            require(v['codec_name']=='h264' and v['pix_fmt']=='yuv420p' and v['profile']=='High' and v['level']>=40 and v['has_b_frames']>=2,'局部编码限 H.264 High 4.0+、8位 yuv420p、双帧重排')
            require(all(t['codec_type'] in ('audio','video') for t in m.streams),'包含额外轨道，跳过')
            require(m.path.stat().st_size<4000000000,'超过当前 stco 封装范围')
            require(sum(h-l for l,h,_ in blocks)<len(m.a),'广告区间覆盖所有 GOP，禁止自动全片重编码')
            with m.path.open('rb') as src:layout(src)
            check_bars(m,events)
            encode(m,blocks,work)
            result=work/'result.mp4'
            mux(m,blocks,work,result)
        print('  验证未修改视频包、音频、全片解码和广告残留',flush=True)
        report['核验']=verify(m,result,blocks)
        report['output_bytes']=result.stat().st_size
        change=100*(report['output_bytes']/m.path.stat().st_size-1)
        report['相对剪切后大小变化百分比']=round(change,3)
        if change>2:report['体积提示']='单遍码率偏差超过 2%，请对比画质'
        if os.name=='nt':result.rename(out)
        else:os.link(result,out)
        report['output']=str(out)
        return f'通过，体积变化 {change:+.2f}%'+('，仍有待确认插播' if len(approved)<len(candidates) else '')

def main(argv=None):
    ap=argparse.ArgumentParser(description='离线局部去广告，保留源文件')
    ap.add_argument('paths',nargs='+',help='MP4 或目录，可多选')
    ap.add_argument('--scan',action='store_true',help='仅检测并写报告')
    ap.add_argument('--recursive',action='store_true',help='递归目录')
    ap.add_argument('--output',type=Path,help='输出根目录')
    ap.add_argument('--trust',action='append',default=[],help='仅本次信任的完整插播 SHA-256，可重复')
    args=ap.parse_args(argv)
    for tool in ('ffmpeg','ffprobe'):require(shutil.which(tool),f'缺少 {tool}')
    lib=ROOT/'trusted.json'
    trust=set((json.loads(lib.read_text(encoding='utf-8-sig')) if lib.exists() else [])+args.trust)
    if not (ROOT/'patterns').is_dir():
        print('未安装本地模板，仅检测独立插播。参见 README.md。',flush=True)
    require(all(isinstance(x,str) and len(x)==64 and all(c in '0123456789abcdef' for c in x) for x in trust),'请提供完整小写 SHA-256')
    files=list(collect(args.paths,args.recursive))
    if args.output:
        files=[(q,r) for q,r in files if not q.is_relative_to(args.output.resolve()) or str(q) in [str(Path(x).resolve()) for x in args.paths]]
    if not files:print('没有可处理的 MP4');return 1
    planned={}
    failed=0
    for i,(path,rel) in enumerate(files):
        print(f'[{i+1}/{len(files)}] {path}',flush=True)
        dest=args.output.resolve()/rel if args.output else path.parent/DEST
        report=dict(source=str(path),scan=args.scan,templates_installed=(ROOT/'patterns').is_dir())
        try:
            target=dest/(path.stem+TAG+'.mp4')
            if not args.scan:
                require(target not in planned,'批量任务输出重名，请分开指定目录')
                planned[target]=path
            dest.mkdir(exist_ok=True,parents=True)
            status=process(path,dest,args,report,trust)
        except Exception as exc:
            failed+=1
            status='失败，未发布成片 '+(str(exc) or type(exc).__name__)
            report['error']=traceback.format_exc()
        report['status']=status
        print(' ',status,flush=True)
        now=datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        rp=dest/(path.stem+'.'+now+'.json')
        try:
            with rp.open('x',encoding='utf8') as fp:json.dump(report,fp,ensure_ascii=False,indent=2)
            print('  报告',rp,flush=True)
        except OSError as exc:
            print('报告写入失败',exc)
            failed+=1
    return int(failed>0)

if __name__=='__main__':
    sys.exit(main())
