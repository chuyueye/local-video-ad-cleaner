"""独立回归测试，所有生成的媒体只在临时目录中存在。"""
import unittest,tempfile
from types import SimpleNamespace
from clean import collect,main,TAG,DEST
from render import plan
from cuts import cut
from media import *
from detect import detect,check_bars
import mux,render,verify

def synthetic(w):
    for i,(color,rate) in enumerate(zip(['blue','green','red'],[24,30,24])):
     s.run(FF+['-f','lavfi','-i',f'color={color}:size=320x180:rate={rate}:duration=4','-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','4','-c:v','libx264','-g',str(rate),'-x264-params','repeat-headers=1','-video_track_timescale','90000','-c:a','aac',w/f'{i}.mp4'],check=True)
    (w/'list.txt').write_text('file 0.mp4\nfile 1.mp4\nfile 2.mp4\n')
    s.run(FF+['-f','concat','-i','list.txt','-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','12','-map','0:v','-map','1:a','-c:v','copy','-c:a','aac',w/'ad.mp4'],cwd=w,check=True)
    
class Tests(unittest.TestCase):
    def test_nested(self):
        m=SimpleNamespace(keys=[0,50,100,150],a=[(i,) for i in range(200)],p=list(range(200)))
        b=plan(m,[dict(l=3,h=144),dict(l=65,h=72)])
        self.assertEqual([(l,h) for l,h,_ in b],[(0,150)])
    def test_folder(self):
        with tempfile.TemporaryDirectory() as d:
            w=Path(d)
            for name in ['A.mp4','b.MP4','sub/new.mp4',DEST+'/ignore.mp4','x'+TAG+'.mp4','a.txt']:
                p=w/name
                p.parent.mkdir(exist_ok=True)
                p.touch()
            self.assertEqual(len(list(collect([w],False))),2)
            self.assertEqual(len(list(collect([w,w],True))),3)
    def test_trust(self):
        with tempfile.TemporaryDirectory() as d:
            w=Path(d)
            synthetic(w)
            m=Media(w/'ad.mp4')
            candidates=m.candidates()
            self.assertEqual(len(candidates),1)
            self.assertEqual(main([str(m.path)]),0)
            output=w/DEST/('ad'+TAG+'.mp4')
            self.assertFalse(output.exists())
            self.assertEqual(main(['--trust',candidates[0]['sha256'],str(m.path)]),0)
            self.assertEqual(len(Media(output).a),192)
            before=output.stat().st_mtime_ns
            self.assertEqual(main([str(m.path)]),0)
            self.assertEqual(output.stat().st_mtime_ns,before)
    def test_overlay(self):
        with tempfile.TemporaryDirectory() as d:
            w=Path(d)
            from PIL import Image
            a=np.zeros((1080,1920),np.uint8)
            import detect as detector
            from unittest.mock import patch
            from PIL import ImageFilter
            assets=w/'patterns'
            assets.mkdir()
            for j,(_,_,width,height) in enumerate(detector.R):
                y,x=np.indices((height,width))
                light=(x%32<12)&(y%24<10)
                dark=(x%32>=18)&(y%24>=14)
                np.savez_compressed(assets/f'{j}.npz',light=light,dark=dark)
            for name in ('0.png','1.png','sub.png'):
                Image.new('L',(16,16)).save(assets/name)
            for mod in (detector,render):
                ctx=patch.object(mod,'ROOT',w)
                ctx.start()
                self.addCleanup(ctx.stop)
            with np.load(assets/'2.npz') as z:
                a[40:104,80:1840]=z['light']*255
            Image.fromarray(a).save(w/'bar.png')
            p=w/'fast.mp4'
            s.run(FF+['-f','lavfi','-i','color=black:s=1920x1080:r=24:d=5','-loop','1','-i',w/'bar.png',
                      '-filter_complex',"[0:v][1:v]overlay=enable='between(n,24,71)'",
                      '-frames:v','120','-c:v','libx264','-g','24','-pix_fmt','yuv420p','-level:v','4.0',
                      '-movflags','+faststart',p],check=True)
            m=Media(p)
            events=detect(m)
            self.assertEqual([(e['l'],e['h']) for e in events],[(24,72)])
            check_bars(m,events)
            blocks=plan(m,events)
            render.encode(m,blocks,w)
            out=w/'ready.mp4'
            mux.mux(m,blocks,w,out)
            self.assertEqual(verify.verify(m,out,blocks)['copied'],72)

if __name__=='__main__':unittest.main()
