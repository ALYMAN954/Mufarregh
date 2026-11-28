# -*- coding: utf-8 -*-
"""
مُفرِّغ — برنامج محلي لتفريغ الملفات الصوتية العربية إلى نص
يعمل بالكامل على جهازك باستخدام Whisper (faster-whisper).
"""
import os
import sys
import time
import tempfile

import gradio as gr
from faster_whisper import WhisperModel

APP_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(APP_DIR, "models")
OUT_DIR = os.path.join(APP_DIR, "output")
os.makedirs(MODELS_DIR, exist_ok=True)
os.makedirs(OUT_DIR, exist_ok=True)

MODELS = {
    "دقيق جداً (large-v3) — الأفضل للعامية": "large-v3",
    "سريع ودقيق (large-v3-turbo)": "large-v3-turbo",
    "متوسط (medium)": "medium",
}

# نص توجيهي يساعد النموذج على الكتابة بالعربية مع علامات الترقيم وعدم تحويل العامية
ARABIC_PROMPT = (
    "تفريغ نصي لتسجيل باللغة العربية، فيه فصحى وعامية ومداخلات. "
    "طيب، يعني، إن شاء الله، الحمد لله، والله، شو، ليش، كيف، وش، إيش."
)

_loaded = {}


def get_device():
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda", "float16"
    except Exception:
        pass
    return "cpu", "int8"


def load_model(name):
    if name not in _loaded:
        device, compute = get_device()
        _loaded.clear()  # نموذج واحد في الذاكرة
        _loaded[name] = WhisperModel(
            name, device=device, compute_type=compute, download_root=MODELS_DIR
        )
    return _loaded[name]


def fmt_ts(sec, srt=False):
    h = int(sec // 3600)
    m = int(sec % 3600 // 60)
    s = sec % 60
    if srt:
        return f"{h:02d}:{m:02d}:{int(s):02d},{int((s % 1) * 1000):03d}"
    return f"{h:02d}:{m:02d}:{int(s):02d}" if h else f"{m:02d}:{int(s):02d}"


def write_docx(path, title, paragraphs):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    from docx.shared import Pt

    doc = Document()

    def rtl(p, size=12, bold=False, text=""):
        pPr = p._p.get_or_add_pPr()
        bidi = OxmlElement("w:bidi")
        pPr.append(bidi)
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        run = p.add_run(text)
        run.bold = bold
        run.font.size = Pt(size)
        rPr = run._r.get_or_add_rPr()
        rtl_el = OxmlElement("w:rtl")
        rPr.append(rtl_el)
        fonts = rPr.find(qn("w:rFonts"))
        if fonts is None:
            fonts = OxmlElement("w:rFonts")
            rPr.append(fonts)
        fonts.set(qn("w:cs"), "Arial")
        szcs = OxmlElement("w:szCs")
        szcs.set(qn("w:val"), str(size * 2))
        rPr.append(szcs)
        if bold:
            rPr.append(OxmlElement("w:bCs"))

    rtl(doc.add_paragraph(), 16, True, title)
    for para in paragraphs:
        rtl(doc.add_paragraph(), 12, False, para)
    doc.save(path)


def transcribe(file_path, model_label, with_times, progress=gr.Progress()):
    if not file_path:
        raise gr.Error("اختر ملفاً صوتياً أولاً.")

    name = MODELS[model_label]
    progress(0, desc="جارٍ تحميل النموذج (أول مرة قد تستغرق عدة دقائق للتنزيل)…")
    model = load_model(name)

    t0 = time.time()
    segments, info = model.transcribe(
        file_path,
        language="ar",
        task="transcribe",
        beam_size=5,
        best_of=5,
        temperature=[0.0, 0.2, 0.4],
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
        initial_prompt=ARABIC_PROMPT,
        condition_on_previous_text=False,  # يقلّل التكرار والهلوسة
    )

    duration = info.duration or 1
    segs = []
    for s in segments:
        text = s.text.strip()
        if text:
            segs.append((s.start, s.end, text))
        progress(min(s.end / duration, 0.99), desc=f"جارٍ التفريغ… {fmt_ts(s.end)} / {fmt_ts(duration)}")

    if not segs:
        raise gr.Error("لم يُعثر على كلام واضح في الملف.")

    # نص مقروء: فقرة جديدة عند توقف أطول من ثانيتين (غالباً تغيّر متحدث أو موضوع)
    paragraphs, cur, last_end = [], [], None
    for st, en, tx in segs:
        if last_end is not None and st - last_end > 2.0 and cur:
            paragraphs.append(" ".join(cur))
            cur = []
        cur.append(tx)
        last_end = en
    if cur:
        paragraphs.append(" ".join(cur))

    timed = [f"[{fmt_ts(st)}] {tx}" for st, en, tx in segs]
    shown = "\n".join(timed) if with_times else "\n\n".join(paragraphs)

    base = os.path.splitext(os.path.basename(file_path))[0]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    stem = os.path.join(OUT_DIR, f"{base}-{stamp}")

    with open(stem + ".txt", "w", encoding="utf-8") as f:
        f.write(shown)
    with open(stem + ".srt", "w", encoding="utf-8") as f:
        for i, (st, en, tx) in enumerate(segs, 1):
            f.write(f"{i}\n{fmt_ts(st, True)} --> {fmt_ts(en, True)}\n{tx}\n\n")
    write_docx(stem + ".docx", f"تفريغ: {base}", timed if with_times else paragraphs)

    took = time.time() - t0
    status = f"✅ تم — مدة التسجيل {fmt_ts(duration)}، استغرق التفريغ {int(took)} ثانية. الملفات محفوظة في مجلد output."
    return shown, [stem + ".docx", stem + ".txt", stem + ".srt"], status


CSS = """
.rtl, .rtl * { direction: rtl; text-align: right; font-family: 'Segoe UI', Tahoma, Arial, sans-serif; }
textarea { font-size: 17px !important; line-height: 1.9 !important; }
"""

with gr.Blocks(title="مُفرِّغ — تفريغ صوتي عربي", css=CSS, theme=gr.themes.Soft()) as demo:
    with gr.Column(elem_classes="rtl"):
        gr.Markdown("# 🎙️ مُفرِّغ\nارفع ملفاً صوتياً أو مقطع فيديو، وسيُفرَّغ نصياً على جهازك دون إرساله لأي جهة.")
        with gr.Row():
            with gr.Column(scale=1):
                audio = gr.File(
                    label="الملف الصوتي (mp3, m4a, wav, ogg, opus, mp4…)",
                    type="filepath",
                )
                model_choice = gr.Dropdown(list(MODELS.keys()), value=list(MODELS.keys())[0], label="النموذج")
                times = gr.Checkbox(label="إظهار التوقيت لكل مقطع", value=False)
                btn = gr.Button("ابدأ التفريغ", variant="primary", size="lg")
                status = gr.Markdown()
            with gr.Column(scale=2):
                out_text = gr.Textbox(label="النص", lines=22, rtl=True, show_copy_button=True, interactive=True)
                files = gr.File(label="تنزيل (Word / TXT / SRT)", file_count="multiple")

    btn.click(transcribe, [audio, model_choice, times], [out_text, files, status])

def local_ip():
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    lan = "--lan" in sys.argv
    if lan:
        print("\n" + "=" * 60)
        print("  للفتح من الجوال (على نفس شبكة الواي فاي):")
        print(f"  http://{local_ip()}:7860")
        print("=" * 60 + "\n")
    demo.queue().launch(
        inbrowser=True,
        server_name="0.0.0.0" if lan else "127.0.0.1",
        server_port=7860,
    )
