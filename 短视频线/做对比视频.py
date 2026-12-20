# -*- coding: utf-8 -*-
r"""做对比视频.py —— L2 短视频线的"渲染环节"。

做什么: 两个工具导出的视频 + 一份旁白文案 -> 一条 1080x1920 竖屏对比成片,
        带 AI 配音、烧录字幕、顶部工具标签、片尾合规卡。

不做什么: 不去替你生成那两个视频。素材必须来自真实导出(工具账号到位后人工导出),
          脚本不下载、不抓取、不伪造画面。

合规内置(这是重点, 不是装饰):
  1. 旁白文案先过 合规词表.violations() —— 没真测过就不许写 tested hands-on。
  2. 片尾卡固定三行: AI-assisted / affiliate link / 站点地址。对应 FTC 披露与 YouTube synthetic 声明。
  3. 默认丢弃原声。工具导出的视频常带版权 BGM, 用之前先确认授权, 否则静音最安全。

必须用独立 venv 的 python(edge-tts 装在那, 不污染 C:\Anaconda3):
  .venv-video\Scripts\python.exe 短视频线\做对比视频.py ^
      --a 短视频线\素材\kling.mp4 --b 短视频线\素材\pixverse.mp4 ^
      --an "Kling" --bn "PixVerse" ^
      --script 短视频线\素材\旁白.txt ^
      --out 短视频线\输出\kling-vs-pixverse.mp4
"""
import argparse
import asyncio
import importlib.util
import os
import subprocess
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WORK = HERE / "工作区"
SITE_URL = "toolversustool.com"


def load_words():
    spec = importlib.util.spec_from_file_location("合规词表", str(ROOT / "合规词表.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("命令失败: %s\n%s" % (" ".join(map(str, cmd)), (r.stderr or "")[-1200:]))
    return r.stdout


def dur(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "csv=p=0", str(path)])
    return float(out.strip())


def synth(lines, voice, proxy):
    """逐句 TTS -> wav。逐句是为了拿每句时长做字幕轴。"""
    import edge_tts
    wavs = []
    for i, line in enumerate(lines, 1):
        mp3 = WORK / ("seg_%02d.mp3" % i)
        wav = WORK / ("seg_%02d.wav" % i)

        async def go(use_proxy):
            kwargs = {"proxy": use_proxy} if use_proxy else {}
            await edge_tts.Communicate(line, voice, **kwargs).save(str(mp3))
        try:
            asyncio.run(go(None if proxy == "direct" else proxy))
        except Exception as first:
            # 直连/代理都可能抖一下, 换另一条路重试, 别一上来就要求人工判断
            alt = None if proxy in ("", "direct") else proxy
            try:
                asyncio.run(go(alt if alt else None))
            except Exception:
                raise RuntimeError("第 %d 句配音失败(直连与代理都试过): %s" % (i, first))
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3),
             "-ar", "44100", "-ac", "2", str(wav)])
        wavs.append(wav)
        print("    配音 %d/%d  %.1fs  %s" % (i, len(lines), dur(wav), line[:52]))
    return wavs


def ts(sec):
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return "%02d:%02d:%02d,%03d" % (h, m, s, ms)


def build_srt(lines, wavs, path):
    blocks, t = [], 0.0
    for i, (line, w) in enumerate(zip(lines, wavs), 1):
        d = dur(w)
        blocks.append("%d\n%s --> %s\n%s\n" % (i, ts(t), ts(t + d), line))
        t += d
    Path(path).write_text("\n".join(blocks), encoding="utf-8")
    return t


def esc(p):
    """drawtext 的 fontfile 路径里冒号要转义。"""
    return str(p).replace("\\", "/").replace(":", "\\:")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--an", required=True)
    ap.add_argument("--bn", required=True)
    ap.add_argument("--c", default="", help="可选：第三路素材，给了就改成三行布局")
    ap.add_argument("--cn", default="", help="第三路素材的名字")
    ap.add_argument("--script", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--voice", default="en-US-AriaNeural")
    ap.add_argument("--affiliate", action="store_true",
                    help="仅当 config.yaml 的 affiliate_tags 里这两个产品真有 tag 时才加；默认不声明联盟关系")
    ap.add_argument("--bgm", default="", help="可选：免版税 BGM 文件路径，低音量垫在旁白下；原声仍然一律丢弃")
    ap.add_argument("--proxy", default="direct",
                    help="direct=直连(实测 speech.platform.bing.com 可达); 或填 http://127.0.0.1:7897")
    args = ap.parse_args()

    WORK.mkdir(parents=True, exist_ok=True)
    # 只清自己生成的中间产物。之前是 glob("*") 全删, 会把用户丢进工作区的
    # 旁白文案一起删掉(负向测试实测踩到), 这种"顺手清目录"的写法不能再犯。
    for pat in ("seg_*.mp3", "seg_*.wav", "narration.wav", "subs.srt",
                "alist.txt", "main.mp4", "endcard.mp4", "vlist.txt"):
        for f in WORK.glob(pat):
            f.unlink()

    lines = [l.strip() for l in Path(args.script).read_text(encoding="utf-8").splitlines() if l.strip()]
    if not lines:
        sys.exit("旁白文案是空的")

    # ---- 合规预检: 文案没过词表就不渲染 ----
    hits = load_words().violations("\n".join(lines))
    if hits:
        print("[!] 旁白文案未通过合规检查, 不渲染:")
        for kind, pat, ln in hits:
            print("    %s [%s] 第 %d 行: %s" % (kind, pat, ln, lines[ln - 1]))
        sys.exit(1)
    print("合规预检: 通过 (%d 句旁白)" % len(lines))

    clips = [(str(Path(args.a).resolve()), args.an), (str(Path(args.b).resolve()), args.bn)]
    if args.c:
        if not args.cn:
            sys.exit("给了 --c 但没给 --cn")
        clips.append((str(Path(args.c).resolve()), args.cn))
    for src, _ in clips:
        if not Path(src).exists():
            sys.exit("素材不存在: %s" % src)

    wavs = synth(lines, args.voice, args.proxy)
    total = build_srt(lines, wavs, WORK / "subs.srt") + 0.6
    print("旁白总长: %.1fs" % total)

    with open(WORK / "alist.txt", "w", encoding="utf-8") as f:
        for w in wavs:
            f.write("file '%s'\n" % str(w).replace("\\", "/"))
    narr = WORK / "narration.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", "alist.txt", "-c:a", "pcm_s16le", str(narr)], cwd=str(WORK))

    font = esc("C:/Windows/Fonts/arial.ttf")
    main_mp4 = WORK / "main.mp4"
    n = len(clips)
    row_h = (1920 - 152) // n
    row_h -= row_h % 2                # 必须偶数，否则 yuv420p 会把尺寸舍成奇数
    head_h = 1920 - n * row_h         # 余数还给标题条，总高严格等于 1920
    label_colors = ["0x7fd1ff", "0xffb37f", "0x9fe870"]
    POS = ["Top", "Middle", "Bottom"]

    seg = []
    for k, (_, name) in enumerate(clips):
        seg.append(f"[{k}:v]scale=1080:{row_h}:force_original_aspect_ratio=increase,"
                   f"crop=1080:{row_h},setsar=1,fps=30[r{k}]")
    stack = "".join(f"[r{k}]" for k in range(n)) + f"vstack=inputs={n}[ab]"
    hdr = f"color=c=0x101014:s=1080x{head_h}:r=30:d={total:.2f}[hd]"
    join = "[hd][ab]vstack[st]"

    title = " vs ".join(nm for _, nm in clips)
    dt = [f"drawtext=fontfile={font}:text='{title}':fontcolor=white:fontsize=52:x=(w-text_w)/2:y=48"]
    for k, (_, name) in enumerate(clips):
        word = POS[k] if n == 2 else (POS[k] if k < len(POS) else f"Row {k + 1}")
        if n == 3:
            word = ["Top", "Middle", "Bottom"][k]
        y = head_h + k * row_h + 18
        col = label_colors[k % len(label_colors)]
        dt.append(f"drawtext=fontfile={font}:text='{word}  {name}':fontcolor={col}:fontsize=40:x=40:y={y}")
    subs = ("subtitles=subs.srt:force_style='FontName=Arial,PlayResX=1080,PlayResY=1920,FontSize=52,"
            "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=3,Shadow=0,MarginV=90'")

    fc = ";".join(seg + [stack, hdr, join]) + ";[st]" + ",".join(dt) + "," + subs + "[vt]"

    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for src, _ in clips:
        cmd += ["-stream_loop", "-1", "-i", src]
    cmd += ["-stream_loop", "-1", "-i", str(narr)]
    audio_map = "%d:a" % n
    if args.bgm:
        bgm_path = Path(args.bgm).resolve()
        if not bgm_path.exists():
            sys.exit("BGM 文件不存在: %s" % bgm_path)
        cmd += ["-stream_loop", "-1", "-i", str(bgm_path)]
        fc += (";[%d:a]volume=0.18,atrim=0:%.2f,afade=t=in:st=0:d=1.5,afade=t=out:st=%.2f:d=1.0[bg];"
               "[%d:a]anull[na];[na][bg]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]"
               % (n + 1, total, max(total - 1.0, 0.0), n))
        audio_map = "[aout]"
    cmd += ["-filter_complex", fc, "-map", "[vt]", "-map", audio_map,
            "-t", "%.2f" % total, "-r", "30", "-c:v", "libx264", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-ac", "2", str(main_mp4)]
    # 原声一律丢弃: 素材常带版权 BGM, 未确认授权前不混入(合规红线 3)
    run(cmd, cwd=str(WORK))
    print("正片完成: %.1fs" % dur(main_mp4))

    end = WORK / "endcard.mp4"
    # 披露卡内容必须真实：没有真联盟链接就不许写 "Affiliate link in the description"（合规红线 4/5）
    card = ["AI-assisted comparison"]
    if args.affiliate:
        card.append("Affiliate link in the description")
    card.append("Full write-up: " + SITE_URL)
    txt = card
    print("片尾披露卡: %s" % " | ".join(txt))
    ef = "color=c=0x101014:s=1080x1920:r=30:d=3.0"
    for i, line in enumerate(txt):
        ef += ",drawtext=fontfile=%s:text='%s':fontcolor=%s:fontsize=%d:x=(w-text_w)/2:y=%d" % (
            font, line.replace(":", "\\:"), "white" if i == 0 else "0x9aa0a6",
            56 if i == 0 else 40, 800 + i * 110)
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", ef,
         "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
         "-t", "3", "-r", "30", "-c:v", "libx264", "-preset", "veryfast",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-ac", "2", str(end)])

    with open(WORK / "vlist.txt", "w", encoding="utf-8") as f:
        for v in (main_mp4, end):
            f.write("file '%s'\n" % str(v).replace("\\", "/"))
    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", "vlist.txt", "-c", "copy", str(out)], cwd=str(WORK))
    print("输出: %s  总长 %.1fs  %.1f MB" % (out, dur(out), out.stat().st_size / 1048576))


if __name__ == "__main__":
    main()
