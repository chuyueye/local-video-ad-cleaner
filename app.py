"""Windows 本地队列，工作进程独立运行，不依赖网络。"""
import sys, os, queue, threading, subprocess, json, io
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from PIL import Image, ImageTk
from clean import ROOT,DEST

class App:
    def __init__(self,window):
        self.w=window
        window.title('局部去广告   ·   本地批量处理')
        window.geometry('880x650')
        window.minsize(740,550)
        window.protocol('WM_DELETE_WINDOW',self.close)
        self.msg=queue.Queue()
        self.running=False
        self.paths=[]
        panel=ttk.Frame(window,padding=18)
        panel.pack(fill='both',expand=True)
        ttk.Label(panel,text='视频去广告',font=('Microsoft YaHei UI',17,'bold')).pack(anchor='w')
        ttk.Label(panel,text='1080p 固定文字模板  /  已确认插播  /  保留原片  /  只重编码相关画面组').pack(anchor='w',pady=(3,12))
        bar=ttk.Frame(panel)
        bar.pack(fill='x')
        for label,action in [('添加视频',self.files),('添加目录',self.folder),('清空',self.clear),('查看插播候选',self.review)]:
            ttk.Button(bar,text=label,command=action).pack(side='left',padx=(0,6))
        self.rec=tk.BooleanVar()
        ttk.Checkbutton(bar,text='包含子目录',variable=self.rec).pack(side='right')
        self.items=tk.Listbox(panel,height=7,selectmode='extended')
        self.items.pack(fill='x',pady=8)
        ttk.Label(panel,text='结果保存在各视频旁的「去广告输出」目录。未匹配时只写报告，同名成片跳过。').pack(anchor='w')
        bar=ttk.Frame(panel)
        bar.pack(fill='x',pady=10)
        ttk.Button(bar,text='仅检测',command=lambda:self.start(True)).pack(side='left')
        ttk.Button(bar,text='开始批量去广告',command=lambda:self.start(False)).pack(side='left',padx=8)
        self.state=ttk.Label(bar,text='等待添加文件')
        self.state.pack(side='right')
        self.log=tk.Text(panel,height=12,wrap='word',bg='#102331',fg='#e6f4fc',font=('Microsoft YaHei UI',10),padx=10,pady=10)
        self.log.pack(fill='both',expand=True)
        self.w.after(120,self.tick)
    def add(self,values):
        if self.running:return
        for v in values:
            if v and v not in self.paths:
                self.paths.append(v)
                self.items.insert('end',v)
        self.state.config(text=f'已选 {len(self.paths)} 项')
    def files(self):
        self.add(filedialog.askopenfilenames(filetypes=[('视频','*.mp4')]))
    def folder(self):
        self.add([filedialog.askdirectory()])
    def clear(self):
        if self.running:return
        self.paths.clear()
        self.items.delete(0,'end')
        self.state.config(text='已清空')
    def start(self,scan):
        if self.running or not self.paths:return
        self.running=True
        self.state.config(text='检测中' if scan else '处理中')
        cmd=[sys.executable,'-B','-u',str(ROOT/'clean.py')]
        if scan:cmd.append('--scan')
        if self.rec.get():cmd.append('--recursive')
        cmd+=['--',*self.paths]
        def run():
            rc=1
            try:
                with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                        env=dict(os.environ,PYTHONIOENCODING='utf-8'),encoding='utf8',errors='replace') as p:
                    for line in p.stdout:self.msg.put(line)
                    rc=p.wait()
            except Exception as exc:self.msg.put(str(exc)+'\n')
            finally:self.msg.put(rc)
        threading.Thread(target=run,daemon=True).start()
    def tick(self):
        while not self.msg.empty():
            line=self.msg.get()
            if isinstance(line,int):
                self.running=False
                self.state.config(text='结束，请检查日志' if line else '队列完成，请查看报告')
            else:
                self.log.insert('end',line)
                self.log.see('end')
        self.w.after(120,self.tick)
    def review(self):
        if self.running:return
        opts={'filetypes':[('报告','*.json')]}
        if self.paths:
            base=Path(self.paths[0])
            base=(base if base.is_dir() else base.parent)/DEST
            if base.is_dir():opts['initialdir']=str(base)
        selected=filedialog.askopenfilename(**opts)
        if not selected:return
        try:
            from media import Media
            report=json.loads(Path(selected).read_text(encoding='utf8'))
            hits=report['插播候选']
            if not hits:
                messagebox.showinfo('报告','没有独立插播候选')
                return
            source=Path(report['source'])
            if not source.is_absolute() or source.suffix.lower()!='.mp4' or not source.is_file():raise ValueError('源片不可用')
            m=Media(source)
            current=m.candidates()
            for hit in hits:
                if not any(x['sha256']==hit['sha256'] and x['l']==hit['l'] and x['h']==hit['h'] for x in current):
                    raise ValueError('报告已过期，请重新检测')
                self.preview(source,hit)
        except Exception as exc:messagebox.showerror('无法读取候选',str(exc))
    def preview(self,source,hit):
        t0,t1=hit['start'],hit['end']
        lib=ROOT/'trusted.json'
        known=json.loads(lib.read_text(encoding='utf-8-sig')) if lib.exists() else []
        key=hit['sha256']
        win=tk.Toplevel(self.w)
        win.title('确认独立插播')
        win.transient(self.w)
        win.grab_set()
        ttk.Label(win,text=f'{source.name}     {t0:.3f} – {t1:.3f} 秒').pack(padx=16,pady=10)
        strip=Image.new('RGB',(900,170))
        for i,t in enumerate([max(0,t0-.4),(t0+t1)/2,t1+.4]):
            data=subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',str(source),'-frames:v','1','-vf','scale=300:170','-f','image2pipe','-c:v','png','-'])
            if data:strip.paste(Image.open(io.BytesIO(data)),(300*i,0))
        img=ImageTk.PhotoImage(strip)
        ttk.Label(win,image=img).pack()
        ttk.Label(win,text='左图为前一镜头，中图为候选片段，右图为后一镜头。确认后，下次处理会剪掉所有完全匹配的片段。').pack(pady=8)
        def save():
            if key in known:known.remove(key)
            else:known.append(key)
            tmp=lib.with_suffix('.tmp')
            with tmp.open('x',encoding='utf8') as fp:json.dump(known,fp,indent=2)
            os.replace(tmp,lib)
            win.destroy()
        ttk.Button(win,text='取消信任' if key in known else '确认是广告并记住',command=save).pack(side='left',padx=22,pady=12)
        ttk.Button(win,text='保持原样',command=win.destroy).pack(side='right',padx=22)
        self.w.wait_window(win)
    def close(self):
        if self.running:
            messagebox.showinfo('处理中','请等待当前队列结束，避免留下不完整的临时文件。')
        else:self.w.destroy()

if __name__=='__main__':
    root=tk.Tk()
    app=App(root)
    app.add(sys.argv[1:])
    root.mainloop()
