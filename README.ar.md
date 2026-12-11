# grok-subs

**ترجمات (SRT/VTT) دقيقة التوقيت من أي فيديو أو ملف صوتي باستخدام Grok Voice Transcribe 2.0 من xAI، مع ترجمة بـ Grok 4.7 تحافظ على كل التوقيتات. دعم أساسي للهجة المصرية.**

[English](README.md)

## التثبيت

```bash
uv tool install grok-subs
# أو
pipx install grok-subs
```

ضع مفتاحك في متغير البيئة `XAI_API_KEY` (يُقرأ منه فقط ولا يُطبع ولا يُحفظ):

```powershell
$env:XAI_API_KEY = "..."
```

## بداية سريعة

```bash
grok-subs transcribe talk.mp4 --lang ar-EG          # ينتج talk.srt
grok-subs translate talk.srt --to en                # ينتج talk.en.srt
grok-subs run talk.mp4 --lang ar-EG --translate en  # ينتج talk.ar.srt و talk.en.srt
```

أضف `--dry-run` لأي أمر لعرض ما سيُرسل والتكلفة التقديرية بدون أي اتصال بالشبكة.

## ملاحظات

- يمكن رفع ملفات الفيديو مباشرة (MP4 و MKV و MOV وغيرها) بدون ffmpeg، والحد الأقصى 500 ميجابايت.
- يُضاف رمز الاتجاه (U+200F) لأسطر العربية لضبط علامات الترقيم في المشغلات، وللتعطيل استخدم `--no-rtl-fix`.
- التفاصيل الكاملة في [README.md](README.md).
