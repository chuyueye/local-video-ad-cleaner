# Local Video Ad Cleaner

Windows 本地批量 MP4 去广告工具。源文件保持不变，已确认的独立插播按包剪切，固定文字只对命中的画面组局部编码。处理完成后核对未修改的视频包、音频、时间线并执行全片解码。

## 开始使用

安装 Python 3.11+（含 Tk）、FFmpeg 和 FFprobe，确保可以从命令行调用。FFmpeg 需要 libx264、removelogo、noise 和 setts。进入项目目录运行：

~~~powershell
python -m pip install -r requirements.txt
python -B -m unittest -v test_tool
python -B app.py
~~~

也可以双击「启动去广告.cmd」。新来源先点「仅检测」，用「查看插播候选」核实片段后再决定是否记住指纹。支持多选、目录和递归队列。详见[使用说明](使用说明.md)。

## 本地模板和隐私

仓库没有个人影片、真实广告模板、信任记录或处理报告。未安装模板时只检测帧率变化产生的独立插播候选，只有已确认的完整包指纹才会触发剪切。相同帧率的插播可能漏检。

已有兼容模板时，将自己的 patterns 目录放在项目根目录，包含 0.npz 至 3.npz、0.png、1.png、sub.png。不要上传这些文件。也可用以下命令从自己有权处理的 1920×1080 视频生成模板：

~~~powershell
python templates.py VIDEO INTRO_START CORNER_START BANNER_START SOURCE_START
~~~

将 VIDEO 换为文件路径，其余四个参数换成非负起始秒数，分别对应片头双行、右下角、顶部横幅、来源文字。前三处需要至少 56 秒稳定覆盖，最后一处需要 3 秒。位置和尺寸须符合 detect.py 的 R 数组及 render.py 的修补区域。仅在 patterns 不存在时生成。失败时检查并移走不完整的模板目录。工具不具备通用 OCR 或语义识别能力。

局部修补适用于特定 H.264 MP4 封装。被遮挡的剧情和字幕无法精确恢复。建议先用短片检查效果，再在目标设备试播。运行报告含本地路径，请勿公开。默认 Git 忽略规则只允许已列明的项目文件。
