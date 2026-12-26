<div align="center">

<img src="assets/icon80.png" alt="TempCleaner" width="80">

# TempCleaner

A small, safe cleaner for temporary files on Windows 10 and 11

أداة صغيرة وآمنة لتنظيف الملفات المؤقتة على ويندوز 10 و 11

**[Download / تحميل](https://github.com/iscud/TempCleaner/releases/latest)**

[English](#english) · [العربية](#العربية)

<img src="docs/demo.gif" alt="TempCleaner scanning and cleaning demo files" width="800">

<img src="docs/dark-en.png" alt="TempCleaner in English, dark mode" width="49%"> <img src="docs/light-ar.png" alt="TempCleaner in Arabic, light mode" width="49%">

</div>

## English

### Features

- Five languages: English, العربية, Español, Français, Türkçe
- Light and dark mode
- One `.exe` file, nothing to install
- No internet connection and no tracking

### What it cleans

User and Windows temporary files, crash reports, the DirectX cache, and the caches of Chrome, Edge, Brave and Firefox. Passwords, history and cookies are not touched.

### How it stays safe

- It scans first and deletes only what you select and confirm.
- Files used recently are kept: 24 hours by default, up to 30 days.
- If one file in a folder is recent or open, the whole folder is kept.
- A browser cache is skipped while that browser is running.
- Links to other folders are never followed.
- Every item is checked again right before it is deleted, and its real location is verified, so it cannot be swapped for a link.

> [!WARNING]
> Deleting is permanent. Files do not go to the Recycle Bin.

### Download

Get `TempCleaner.exe` from the [latest release](https://github.com/iscud/TempCleaner/releases/latest) and open it. The file is not digitally signed, so Windows may show a SmartScreen warning.

### Run from source

Needs Python 3.12 or newer, with no extra packages.

```
python TempCleaner.pyw
```

- Tests: `python -m unittest`
- Build the `.exe`: `python -m pip install pyinstaller`, then run `build.bat`
- Add a language: copy one block in `i18n.py`, translate it, and add its name to `NAMES`

### License

Open source under the [MIT License](LICENSE).

<div dir="rtl">

## العربية

### المميزات

- خمس لغات: العربية والإنجليزية والإسبانية والفرنسية والتركية
- وضع فاتح ووضع داكن
- ملف `exe` واحد لا يحتاج إلى تثبيت
- لا يتصل بالإنترنت ولا يتتبع المستخدم

### ماذا ينظف؟

ملفات المستخدم وويندوز المؤقتة، وتقارير الأعطال، وذاكرة DirectX المؤقتة، والذاكرة المؤقتة لمتصفحات Chrome و Edge و Brave و Firefox. لا يمس كلمات المرور ولا سجل التصفح ولا ملفات تعريف الارتباط.

### كيف يحافظ على ملفاتك؟

- يفحص أولًا، ولا يحذف إلا ما تحدده وتوافق على حذفه.
- يحتفظ بالملفات المستخدمة حديثًا: 24 ساعة افتراضيًا، وحتى 30 يومًا.
- إذا كان في المجلد ملف واحد حديث أو مفتوح، يبقى المجلد كله.
- يتخطى ذاكرة المتصفح المؤقتة ما دام المتصفح يعمل.
- لا يتبع الروابط المؤدية إلى مجلدات أخرى.
- يعيد فحص كل عنصر قبل حذفه مباشرة، ويتحقق من مكانه الحقيقي حتى لا يُستبدل برابط.

> **تحذير**<br>
> الحذف نهائي، ولا تنتقل الملفات إلى سلة المحذوفات.

### التحميل

حمّل `TempCleaner.exe` من [آخر إصدار](https://github.com/iscud/TempCleaner/releases/latest) ثم افتحه. الملف غير موقّع رقميًا، لذلك قد يعرض ويندوز تحذير SmartScreen.

### التشغيل من الكود المصدري

يحتاج إلى Python 3.12 أو أحدث، من دون أي مكتبات إضافية: افتح `TempCleaner.pyw`.

### الرخصة

مفتوح المصدر برخصة [MIT](LICENSE).

</div>
