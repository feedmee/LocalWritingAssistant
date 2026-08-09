"""
Metin Duzeltici Ajan (text_corrector_agent.py)
Word belgesindeki paragrafları AI ile denetler ve düzeltir.

- Her paragraf ayrı ayrı işlenir (lokal AI) veya batch halinde (online AI)
- İmla, noktalama, dilbilgisi, profesyonel Türkçe üslup
- İnşaat/hidrolik mühendisliği terimleri ve parantezler KORUNUR
- Paragraf/madde/tablo formatları KORUNUR
- Başlıklar, şekil captions, kısa etiketler atlanır
"""
import sys
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception: pass

import os
import re
import time
import copy
import json as _json
from lxml import etree as _etree
from docx import Document
from . import ai_backend

# ─── SİSTEM PROMPTLARI ───

# ── Kaynaktan uyarlanan numaralı batch formatı ──
# JSON format (eski): modeller markdown blok sarıyor, yorum ekliyor → parse başarısız
# Numaralı format: _parse_numbered ile güvenle parse edilir, çok daha güvenilir
SYSTEM_PROMPT_REWRITE_ONLINE = (
    "Sen deneyimli bir Türk dili ve teknik rapor editörüsün. "
    "Aşağıdaki numaralı paragrafları TDK yazım kurallarına göre düzelt.\n\n"

    "── UYGULA ──────────────────────────────────────────────\n"
    "• İmla ve yazım hataları (yanlış yazılan Türkçe kelimeler)\n"
    "• Eksik veya yanlış noktalama: virgül, nokta, noktalı virgül, iki nokta, tire\n"
    "• Büyük/küçük harf: cümle başı küçük harf, özel isim küçük harf düzelt\n"
    "• Yanlış kısaltma: v.b.→vb.  v.s.→vs.\n"
    "• Dilbilgisi: yanlış çekim eki, fiil/özne uyumsuzluğu, cümle düşüklüğü\n"
    "• Yanlış bitişik yazılmış kelimeler: "
    "'1.4'teiseçeşitlisu' → '1.4'te ise çeşitli su'\n"
    "• Gayri resmi ifadeleri profesyonel Türkçeye dönüştür\n\n"

    "── KESİNLİKLE DOKUNMA ──────────────────────────────────\n"
    "• İnşaat ve hidrolik terimleri: debi, savak, mansap, memba, kot, kapasite,\n"
    "  taşkın, drenaj, orifis, derivasyon, gölet, baraj, kret, batardö,\n"
    "  HEC-RAS, DSİ, EİE, Q100, Q500, T=100, TS 825 vb.\n"
    "• Parantez içindeki TÜM ifadeler (birimler, değerler, formüller) — AYNEN bırak\n"
    "• Sayılar, ölçü birimleri, koordinatlar, kot değerleri\n"
    "• Şekil/Tablo/Resim/Ek referansları (Şekil 3.1, Tablo 2.1 vb.)\n"
    "• Özel isimler, proje adları, kurum adları, yer adları\n\n"

    "── ÇIKTI FORMAT (başka HİÇBİR ŞEY ekleme, yorum yazma) ─\n"
    "[1]\ndüzeltilmiş paragraf\n\n"
    "[2]\ndüzeltilmiş paragraf\n\n"
    "Değişiklik yoksa paragrafı AYNEN yaz. Metin uzunluğu orijinale yakın kalmalı."
)

# ── LWA yerel modeli ── numaralı batch, basit format
SYSTEM_PROMPT_REWRITE_LOCAL = (
    "Aşağıdaki numaralı paragrafları TDK yazım kurallarına göre, imla, noktalama "
    "ve dilbilgisi hatalarını düzelterek profesyonel biçimde yeniden yaz.\n\n"
    "UYGULA: imla, noktalama, dilbilgisi hatalarını düzelt; "
    "yanlış bitişik yazılmış kelimeleri ayır "
    "(örn. '1.4'teiseçeşitlisu' → '1.4'te ise çeşitli su').\n\n"
    "DOKUNMA:\n"
    "• İnşaat ve hidrolik mühendisliği terimleri "
    "(debi, savak, mansap, memba, kot, kapasite, taşkın, HEC-RAS, DSİ, Q100 vb.)\n"
    "• Parantez içindeki ifadeler (birimler, değerler, açıklamalar) — AYNEN bırak\n"
    "• Sayılar, kısaltmalar, Şekil/Tablo referansları\n\n"
    "Her paragraf için aynı numarayı kullanarak sadece düzeltilmiş metni yaz. "
    "Format:\n[1]\ndüzeltilmiş metin\n\n[2]\ndüzeltilmiş metin\n\n"
    "Açıklama, yorum veya başka hiçbir şey ekleme."
)

BATCH_SIZE       = 20  # Upstream batch ayrıştırıcı uyumluluğu
BATCH_SIZE_LOCAL = 5   # Lokal AI için (context penceresi gözetilerek)

# ─── GARBAGE / SAÇMALI ÇIKTI TESPİTİ ───

_GARBAGE_MARKERS = [
    'do not touch', 'dokunma:', 'teknik terimler', '* input:',
    '* output:', 'original text:', 'corrected text:', '---p',
    'düzelt:', '* görev:', 'system prompt', 'sistemin komutu',
    '###0###', '###1###', '###2###',
    '* kural', 'step 1', 'step 2',
    'self-correction', '*self-correction',
    '\noriginal:', '\ncorrected:',
    'original:', 'corrected:',
    '\n* ', '**original', '**corrected',
    '---düzeltme', '--- düzeltme',
    'wait,', '*wait,',
    'actually,', '*actually,',
    # Qwen / Gemma chain-of-thought İngilizce adımları
    '**analyze', 'analyze the input', 'analyze the original',
    'analyze the sentence', '1.  **', '2.  **', '3.  **',
    'determine the intended', 'intended meaning',
    'the corrected sentence', 'the corrected text',
    'here is the corrected', 'here is the revised',
    'the input is:', 'the sentence is:',
    'note:', '**note:', '**correction:',
    # LaTeX / matematik notasyonu (model ekledi)
    '$n_', '$m_', '$q_', '$h_', '$k_', r'\frac', r'\sqrt', r'\cdot',
]

_EN_WORDS = frozenset({
    # Yardımcı fiiller ve belirteçler (Türkçede standalone kelime olarak geçmez)
    'the', 'is', 'are', 'was', 'were', 'has', 'have', 'had', 'been',
    'will', 'would', 'can', 'could', 'should',
    'this', 'that', 'these', 'those', 'which',
    # Düzeltme/analiz ile ilgili
    'input', 'output', 'analyze', 'determine', 'meaning', 'sentence',
    'original', 'correction', 'corrected', 'revised', 'rewrite', 'translate',
    'following', 'above', 'below', 'here', 'note', 'step',
    # Sık kullanılan İngilizce fiiller/sıfatlar
    'calculated', 'determined', 'completed', 'complete', 'reported',
    'based', 'shown', 'given', 'used', 'made', 'found',
})


# ─── YARDIMCI FONKSİYONLAR ───

def _para_text(para):
    return "".join(r.text for r in para.runs)


def _should_correct(text, style_name):
    """Bu paragraf düzeltme için uygun mu?"""
    stripped = text.strip()

    if len(stripped) < 20:
        return False

    # Sadece sayı/sembol/birim
    if re.match(r'^[\d\s.,;:\-/()%m³²]+$', stripped):
        return False

    # Çok az kelime (başlık/etiket)
    if len(stripped.split()) <= 3:
        return False

    # Tablo veri/hesap satırı: 2+ sekme içeriyor
    # Örn: "Qtas:\tÇakıl Geçidi Tasarım Debisi (m³/s)\t8.90"
    #      "m\tnb\tn1\tn2\tn3\tn4\tn"
    if stripped.count('\t') >= 2:
        return False

    # Büyük harf oranı yüksek → resmi başlık/kurum adı
    letters = [c for c in stripped if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.75:
        return False

    # Heading stili
    if style_name and "Heading" in style_name:
        return False

    # İçindekiler / çok noktalı satır
    if stripped.count("..") > 4:
        return False

    # Şekil / Tablo / Resim caption (SEQ alanı içerir) → tamamen atla
    if re.match(r'^(Şekil|Tablo|Fotoğraf|Grafik|Resim|Ek)\s+[\d.]+', stripped):
        return False

    return True


def _is_field_run(run):
    """
    Bu run Word alan kodu içeriyor mu?
    (çapraz başvuru, sayfa numarası, REF alanı vb.)

    python-docx'ta r.text = "..." setter'ı tüm çocuk elemanları siler;
    fldChar / instrText elemanları da yok olur → çapraz başvuru patlar.
    Bu tür run'lara ASLA r.text ataması yapılmamalı.
    """
    W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    r_elem = run._r
    return (r_elem.find(f'{{{W}}}fldChar')   is not None or
            r_elem.find(f'{{{W}}}instrText') is not None)


def _get_field_run_indices(runs):
    """
    Paragraftaki TÜM alan kodu çalışmalarının indeks kümesini döner.

    Word alan kodu zinciri:
      fldChar(begin) → instrText → fldChar(separate) → görüntü metni → fldChar(end)

    Görüntü metni çalışmaları (fldChar-begin ile fldChar-end arasındaki düz metin
    run'ları, örn. "Şekil 1-2") da korunur — bunlara da r.text ataması
    yapılmamalıdır çünkü alan yenilendiğinde Word bu metni kendisi günceller.
    """
    W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    result   = set()
    in_field = False

    for i, r in enumerate(runs):
        r_elem = r._r
        fld   = r_elem.find(f'{{{W}}}fldChar')
        instr = r_elem.find(f'{{{W}}}instrText')

        if fld is not None:
            # fldCharType: namespace'li veya namespace'siz form (toleranslı)
            fld_type = (fld.get(f'{{{W}}}fldCharType')
                        or fld.get('fldCharType')
                        or '')
            result.add(i)
            if fld_type == 'begin':
                in_field = True
            elif fld_type == 'end':
                in_field = False
        elif instr is not None:
            result.add(i)
        elif in_field:
            # fldChar-begin ile fldChar-end arasındaki görüntü metni run'u
            result.add(i)

    return result


def _extract_local_correction(text, orig_len):
    """
    Lokal modellerin verbose yanıtlarından düzeltilmiş metni çıkarmaya çalışır.
    """
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    candidates = []

    for line in lines:
        m = re.match(
            r'^[\*\-]*\s*(Draft|Final|Corrected|Output|Result)[\*\-]*\s*[:\s]+(.*)',
            line, re.IGNORECASE)
        if m:
            candidates.append(m.group(2).strip().strip('"\''))
            continue
        m = re.match(r'^(Corrected|Final|Output|Result)\s*:\s*"?(.+?)"?\.?$',
                     line, re.IGNORECASE)
        if m:
            candidates.append(m.group(2).strip())
            continue
        m = re.match(r'^["""\'](.*)[""\"\'"]\.?$', line)
        if m:
            candidates.append(m.group(1).strip())
            continue

    valid = [c for c in candidates
             if max(10, orig_len * 0.4) <= len(c) <= orig_len * 1.5 + 80
             and c.strip() and not c.strip().startswith(('*', '#', '-'))]

    if not valid:
        for line in reversed(lines[-5:]):
            if (not line.startswith(('*', '#', '-', '(', '['))
                    and max(10, orig_len * 0.4) <= len(line) <= orig_len * 1.5 + 80):
                valid = [line]
                break

    if not valid:
        return None
    return min(valid, key=lambda c: abs(len(c) - orig_len))


def _try_extract(text, orig_len):
    """Verbose / çok satırlı yanıttan temiz düzeltme çıkarmayı dener."""
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    if not lines:
        return None

    first = lines[0]
    m = re.match(r'^["""\'](.*)["""\']\.?$', first)
    first_clean = m.group(1).strip() if m else first
    if (first_clean
            and not re.match(r'^[\*\-•#]', first_clean)
            and not any(mk in first_clean.lower() for mk in _GARBAGE_MARKERS)
            and max(10, orig_len * 0.4) <= len(first_clean) <= orig_len * 1.5 + 80):
        return first_clean

    candidate = _extract_local_correction(text, orig_len)
    if candidate and not any(mk in candidate.lower() for mk in _GARBAGE_MARKERS):
        return candidate

    return None


def _sanitize(original, response, lenient=False):
    """
    AI yanıtını doğrular ve temizler.
    lenient=True: lokal modeller için daha toleranslı kontroller.
    """
    if not response:
        return None

    text = response.strip()
    orig_len = len(original.strip())
    max_ratio = 2.5 if lenient else 1.5

    # Verbose / çok satırlı → extraction dene
    if '\n' in text or len(text) > orig_len * max_ratio + 80:
        extracted = _try_extract(text, orig_len)
        if extracted:
            text = extracted
        elif len(text) > orig_len * max_ratio + 80:
            return None

    # Garbage detection
    text_lower = text.lower()
    if any(marker in text_lower for marker in _GARBAGE_MARKERS):
        return None

    # Bullet / madde imi ile başlıyorsa açıklama çıktısı
    if re.match(r'^\s*[\*\-•]\s+', text):
        return None

    # İngilizce çıktı kontrolü (Qwen/Gemma thinking leak)
    orig_is_turkish = bool(re.search(r'[ğüşıöçĞÜŞİÖÇ]', original))
    if orig_is_turkish:
        # Noktalama işaretlerini soy, saf kelimeleri karşılaştır
        words_lower = set(re.findall(r'\b[a-z]+\b', text_lower))
        if len(words_lower & _EN_WORDS) >= 2:
            return None

    # LaTeX $ notasyonu: orijinalde yoksa reddet
    if '$' in text and '$' not in original:
        return None

    # Şekil/Tablo/Resim referans numarası değişmişse reddet
    # AI "Şekil 1-5" → "Şekil 1.5" veya "Tablo 1.2" → "Tablo 1-2" gibi
    # format dönüşümü yapamasın; tutarsızlık ve field bozulması riski.
    _ref_re = re.compile(
        r'\b(?:Şekil|Tablo|Resim|Fotoğraf|Grafik|Ek)\s+[\d]+(?:[.\- ][\d]+)*',
        re.IGNORECASE
    )
    orig_refs = sorted(_ref_re.findall(original),  key=str.lower)
    corr_refs = sorted(_ref_re.findall(text),       key=str.lower)
    if orig_refs and orig_refs != corr_refs:
        return None

    # Preamble temizle
    text = re.sub(
        r'^(i[şs]te\s+)?(d[üu]zeltilmi[şs]\s+(metin|paragraf|versiyon)'
        r'|corrected\s+text|here\s+is|d[üu]zeltme|revised)[:\s]*',
        '', text, flags=re.IGNORECASE
    ).strip()

    for marker in ('SONRA:', 'AFTER:', 'Düzeltilmiş:', 'Revised:', 'OUTPUT:'):
        if marker in text:
            parts = text.split(marker, 1)
            if len(parts) == 2 and parts[1].strip():
                text = parts[1].strip()
                break

    # Uzunluk kontrolleri
    if len(text) > orig_len * max_ratio + 80:
        return None
    if len(text) < max(10, orig_len * 0.3):
        return None
    if text == original.strip():
        return None

    # Kesik/yarım metin tespiti: terminal noktalama yoksa ve orijinalden çok kısaysa reddet
    # Hem online hem lokal için geçerli; eşik online'da daha katı (0.85), lokalda daha gevşek (0.6)
    cutoff_ratio = 0.6 if lenient else 0.85
    if len(text) < orig_len * cutoff_ratio and not re.search(r'[.!?:;…»"\')\])]$', text.rstrip()):
        return None

    return text


# ─── FORMATLAMA KORUYUCU UYGULAMA ───

def _apply_correction(para, corrected_text):
    """
    Düzeltilmiş metni paragrafa uygular; stili, inline format ve
    Word çapraz başvurularını (field code) korur.

    Alan kodu içeren run'lara (fldChar / instrText) r.text ataması yapılmaz —
    python-docx setter tüm çocuk elemanları sildiğinden çapraz başvuru patlar.

    Döner:
        True  → belgeye gerçekten yazıldı (düzeltme kaydedilmeli)
        False → hiçbir şey değiştirilmedi (düzeltme kaydedilmemeli)
    """
    runs = para.runs
    if not runs:
        return False

    original = "".join(r.text for r in runs)
    if original.strip() == corrected_text.strip():
        return False

    # Alan kodu içeren TÜM run'lar: fldChar, instrText ve görüntü metni dahil
    field_indices = _get_field_run_indices(runs)
    has_field     = bool(field_indices)

    if len(runs) == 1:
        if not has_field:
            runs[0].text = corrected_text
            return True
        return False  # Tek alan kodu run'u — dokunulamaz

    def run_fmt(r):
        color = None
        try:
            if r.font.color and r.font.color.type:
                color = str(r.font.color.rgb)
        except Exception:
            pass
        hl = None
        try:
            hl = r.font.highlight_color
        except Exception:
            pass
        return (bool(r.bold), bool(r.italic), bool(r.underline), color, hl)

    fmts = [run_fmt(r) for r in runs]

    if len(set(fmts)) == 1 and not has_field:
        # Tekdüze format + alan kodu yok → güvenle birleştir
        runs[0].text = corrected_text
        for r in runs[1:]:
            r.text = ""
        return True

    if has_field:
        # Alan kodu var: _word_diff kelime hizalamasını bozar.
        # _try_substring_correction güvenli: skip_indices aracılığıyla field
        # run'larına hiç dokunmaz; değişim bloğu field alanına denk gelirse
        # (AI referans metnini değiştirdi) otomatik olarak False döner.
        return _try_substring_correction(runs, original, corrected_text, field_indices)

    # Word-level diff — alan kodu yok
    if _word_diff(runs, original, corrected_text, skip_indices=field_indices):
        return True
    # Fallback: karakter bazlı, tek-run değişimleri güvenle uygular.
    return _try_substring_correction(runs, original, corrected_text, field_indices)


def _try_substring_correction(runs, original, corrected_text, skip_indices):
    """
    _word_diff yetersiz kaldığında karakter bazlı fallback.

    Stratejisi:
      • difflib ile orijinal ve düzeltilmiş metin arasındaki değişim bloklarını bul.
      • Her blok tek bir run içine tamamen sığıyorsa → o run'a yaz.
      • Blok run sınırını aşıyorsa ya da alan kodu run'unu kapsıyorsa → False dön.
      • Uygulama sağdan sola: daha önce yapılan değişiklikler sol taraftaki
        indeksleri etkilemez.

    Döner: True (en az bir değişiklik uygulandı) | False (uygulanamadı / riskli).
    """
    import difflib
    if skip_indices is None:
        skip_indices = set()

    ops = [
        (tag, i1, i2, j1, j2)
        for tag, i1, i2, j1, j2
        in difflib.SequenceMatcher(None, original, corrected_text, autojunk=False).get_opcodes()
        if tag != 'equal'
    ]

    if not ops:
        return False
    # Çok fazla değişiklik bloğu → bütünlüklü rewrite gerekiyor, burada riskli
    if len(ops) > 6:
        return False

    # Run'ların orijinal metin içindeki başlangıç konumları
    run_starts = []
    pos = 0
    for r in runs:
        run_starts.append(pos)
        pos += len(r.text)
    run_starts.append(pos)  # sentinel: toplam uzunluk

    # Her op'un hangi run içine düştüğünü belirle
    op_run = []
    for _, i1, i2, j1, j2 in ops:
        # Tek bir blokta çok büyük değişiklik → riskli, atla
        if max(i2 - i1, j2 - j1) > 120:
            return False
        found = None
        for ri in range(len(runs)):
            if ri in skip_indices:
                continue
            rs = run_starts[ri]
            re_ = run_starts[ri + 1]
            # Değişim bloğu tamamen bu run içinde mi?
            if rs <= i1 and i2 <= re_:
                found = ri
                break
        if found is None:
            # Blok birden fazla run'u kesiyor → sınır var, uygulanamaz
            return False
        op_run.append(found)

    # Sağdan sola uygula: düşük indeksli run'ların konumu kaymamasını sağlar
    applied = False
    for (tag, i1, i2, j1, j2), ri in zip(reversed(ops), reversed(op_run)):
        new_chunk = corrected_text[j1:j2]
        local_s   = i1 - run_starts[ri]
        local_e   = i2 - run_starts[ri]
        r         = runs[ri]
        r.text    = r.text[:local_s] + new_chunk + r.text[local_e:]
        applied   = True

    return applied


def _word_diff(runs, original, corrected, skip_indices=None):
    """
    Minimal kelime değişikliklerini uygun run'lara yazar.
    skip_indices: alan kodu içeren run indeksleri (atlanır, değiştirilmez).
    Başarısızsa False döner.

    Güvenlik: her run'un kelimeleri paragraf tam metninin split()
    karşılığıyla birebir uyuşmalı. Run sınırı boşluksuz olduğunda
    ("BalıklarPerde", "(orifislerden)" gibi token ortaları) pos kayar
    ve yanlış kelimeler yanlış run'lara atanır → bu durumda False dön.
    """
    import difflib
    if skip_indices is None:
        skip_indices = set()

    orig_words = original.split()
    corr_words = corrected.split()

    # Kelime bazlı hizalama doğrulaması:
    # Her run'un split() kelimeleri, paragraf tam metninin split()'indeki
    # karşılığıyla birebir uyuşmalı.
    # Uyuşmazlık → run sınırı boşluksuz → token ortasında bölünme var:
    #   "Balıklar"(run1) + "Perde"(run2)  → orig_words: "BalıklarPerde"  (FARK!)
    #   "("(run1) + "orifislerden"(run2)   → orig_words: "(orifislerden)" (FARK!)
    # Bu durumda pos kayar ve yanlış kelimeler yanlış run'lara atanır → çık.
    _chk = 0
    for _i, _r in enumerate(runs):
        if _i in skip_indices:
            _chk += len(_r.text.split())
            continue
        _w = _r.text.split()
        if orig_words[_chk: _chk + len(_w)] != _w:
            return False
        _chk += len(_w)
    if _chk != len(orig_words):
        return False

    # Birleşik kelime düzeltmeleri (örn. 'teiseçeşitlisu' → 4 kelime) için
    # eşiği paragraf uzunluğuna göre ölçeklendir
    limit = max(6, len(orig_words) // 3)

    if abs(len(orig_words) - len(corr_words)) > limit:
        return False
    changes = sum(1 for tag, *_ in
                  difflib.SequenceMatcher(None, orig_words, corr_words).get_opcodes()
                  if tag != 'equal')
    if changes > limit:
        return False

    pos = 0
    for i, r in enumerate(runs):
        if i in skip_indices:
            # Alan kodu run'u: kelime sayısını ilerlet, metne dokunma
            pos += len(r.text.split())
            continue
        w = r.text.split()
        new_w = corr_words[pos: pos + len(w)]
        leading  = r.text[: len(r.text) - len(r.text.lstrip())]
        trailing = r.text[len(r.text.rstrip()):]
        r.text = leading + " ".join(new_w).strip() + trailing
        pos += len(w)
    return True


# ─── ÇAPRAZ BAŞVURU EKLEYİCİ ─────────────────────────────────────────────────

# Word XML namespace sabitleri (yeni element oluştururken)
_WNS  = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
_XMNS = 'http://www.w3.org/XML/1998/namespace'

# Caption başlangıcı: "Şekil 1-5: ..." — KOLON zorunlu.
# Kolon yoksa cümle başı referans olabilir ("Şekil 1-5 ve Tablo 2.1'de...")
# yanlışlıkla caption sayılmasın.
_CAPTION_RE = re.compile(
    r'^(Şekil|Tablo|Resim|Fotoğraf|Grafik|Ek)\s+([\d]+(?:[.\-][\d]+)*)\s*:',
    re.IGNORECASE
)

# Paragraf içi düz metin referansı: "Şekil 1-5", "Tablo 2.1" vb.
# (?<![_\w]) → kelime ortasında tetiklenmesin
_REFPAT = re.compile(
    r'(?<![_\w])(Şekil|Tablo|Resim|Fotoğraf|Grafik|Ek)\s+([\d]+(?:[.\-][\d]+)*)',
    re.IGNORECASE
)


def _ck(ref_type, ref_num):
    """Normalize edilmiş caption anahtarı: "Şekil 1-5" formatında."""
    return f"{ref_type.capitalize()} {ref_num}"


def _bk_for(key):
    """Caption anahtarından deterministik, tekrar üretilebilir bookmark adı."""
    import hashlib
    h = hashlib.md5(key.encode('utf-8')).hexdigest()[:9].upper()
    return f"_Ref{h}"


def _max_bk_id(doc):
    """Belgede kullanılan en büyük w:bookmarkStart id değerini döner."""
    max_id = 0
    for bk in doc.element.body.iter(f'{{{_WNS}}}bookmarkStart'):
        try:
            max_id = max(max_id, int(bk.get(f'{{{_WNS}}}id', 0)))
        except (ValueError, TypeError):
            pass
    return max_id


def _has_ref_bk(para_elem):
    """Paragrafta _Ref ile başlayan bir w:bookmarkStart var mı?"""
    for bk in para_elem.iter(f'{{{_WNS}}}bookmarkStart'):
        if (bk.get(f'{{{_WNS}}}name') or '').startswith('_Ref'):
            return True
    return False


def _add_bk(para_elem, bk_name, bk_id):
    """
    Paragraf elementine bookmarkStart (pPr'den hemen sonra) ve
    bookmarkEnd (paragraf sonuna) ekler.
    """
    bk_s = _etree.Element(f'{{{_WNS}}}bookmarkStart')
    bk_s.set(f'{{{_WNS}}}id',   str(bk_id))
    bk_s.set(f'{{{_WNS}}}name', bk_name)

    bk_e = _etree.Element(f'{{{_WNS}}}bookmarkEnd')
    bk_e.set(f'{{{_WNS}}}id', str(bk_id))

    children = list(para_elem)
    ppr_idx  = next((i for i, c in enumerate(children)
                     if c.tag == f'{{{_WNS}}}pPr'), -1)
    para_elem.insert(ppr_idx + 1, bk_s)
    para_elem.append(bk_e)


def _scan_captions(doc):
    """
    Tüm paragrafları ve tablo hücrelerini tara.
    Döner: {caption_key: bookmark_name}
    Örn:  {"Şekil 1-5": "_RefABC123456", "Tablo 2.1": "_RefDEF789012"}

    Eğer paragrafta zaten _Ref bookmark'ı varsa onu kullan;
    yoksa deterministik MD5 tabanlı isim üret.
    """
    caption_map = {}

    # Body + tablo hücreleri
    all_paras = list(doc.paragraphs)
    seen_tc = set()
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                tc_id = id(cell._tc)
                if tc_id in seen_tc:
                    continue
                seen_tc.add(tc_id)
                all_paras.extend(cell.paragraphs)

    for para in all_paras:
        text = _para_text(para).strip()
        m = _CAPTION_RE.match(text)
        if not m:
            continue
        key = _ck(m.group(1), m.group(2))
        if key in caption_map:
            continue  # Aynı numara tekrar geçiyorsa (hata) ilkini kullan

        # Mevcut _Ref bookmark adını al (varsa)
        existing = None
        for bk in para._p.iter(f'{{{_WNS}}}bookmarkStart'):
            bk_name = bk.get(f'{{{_WNS}}}name') or ''
            if bk_name.startswith('_Ref'):
                existing = bk_name
                break

        caption_map[key] = existing if existing else _bk_for(key)

    return caption_map


def _make_field_runs(bk_name, display_text, rpr_elem=None):
    """
    5 run elementi döner: begin → instrText → separate → display → end

    rpr_elem: kopyalanacak <w:rPr> (None ise sade run).
    """
    def _r(rpr=None):
        r = _etree.Element(f'{{{_WNS}}}r')
        if rpr is not None:
            r.append(copy.deepcopy(rpr))
        return r

    # begin
    r_begin = _r(rpr_elem)
    fld = _etree.SubElement(r_begin, f'{{{_WNS}}}fldChar')
    fld.set(f'{{{_WNS}}}fldCharType', 'begin')

    # instrText: " REF _RefXXX \h "
    r_instr = _r(rpr_elem)
    ins = _etree.SubElement(r_instr, f'{{{_WNS}}}instrText')
    ins.set(f'{{{_XMNS}}}space', 'preserve')
    ins.text = f' REF {bk_name} \\h '

    # separate
    r_sep = _r(rpr_elem)
    fld = _etree.SubElement(r_sep, f'{{{_WNS}}}fldChar')
    fld.set(f'{{{_WNS}}}fldCharType', 'separate')

    # display text
    r_disp = _r(rpr_elem)
    t = _etree.SubElement(r_disp, f'{{{_WNS}}}t')
    t.set(f'{{{_XMNS}}}space', 'preserve')
    t.text = display_text

    # end
    r_end = _r(rpr_elem)
    fld = _etree.SubElement(r_end, f'{{{_WNS}}}fldChar')
    fld.set(f'{{{_WNS}}}fldCharType', 'end')

    return [r_begin, r_instr, r_sep, r_disp, r_end]


def _convert_para_refs(para, caption_map, dry_run=False, collect=None):
    """
    Paragraftaki düz metin referanslarını (Şekil X, Tablo Y vb.)
    REF field zincirine çevirir.

    Caption paragrafları (altyazılar) atlanır.
    Bir run'da birden fazla referans varsa en sağdakili işler;
    diğerleri bir sonraki çağrıda ele alınır.

    collect: verilirse, gerçekleşen her dönüşüm için
        {"konum": <paragraf önizlemesi>, "referans": "Şekil 1-5"} eklenir
        (diff raporunda göstermek için — dry_run'da eklenmez).

    Döner: dönüştürülen referans sayısı (dry_run'da da doğru sayar).
    """
    # Caption satırını atla
    if _CAPTION_RE.match(_para_text(para).strip()):
        return 0

    field_indices = _get_field_run_indices(para.runs)
    count = 0

    # Sondan başa: run silince önceki indeksler etkilenmesin
    for run_i in reversed(range(len(para.runs))):
        if run_i in field_indices:
            continue

        run      = para.runs[run_i]
        run_text = run.text
        if not run_text:
            continue

        matches = list(_REFPAT.finditer(run_text))
        if not matches:
            continue

        # En sağdaki bilinen referansı bul
        hit = None
        for m in reversed(matches):
            bk_name = caption_map.get(_ck(m.group(1), m.group(2)))
            if bk_name:
                hit = (m, bk_name)
                break

        if not hit:
            continue

        count += 1
        if dry_run:
            continue

        m, bk_name    = hit
        display_text  = m.group(0)        # "Şekil 1-5" (olduğu gibi)
        if collect is not None:
            collect.append({
                "konum":    _para_text(para)[:120].strip(),
                "referans": display_text,
            })
        prefix        = run_text[:m.start()]
        suffix        = run_text[m.end():]
        rpr           = run._r.find(f'{{{_WNS}}}rPr')
        p_elem        = para._p
        run_pos       = list(p_elem).index(run._r)

        # Yeni run listesi: [prefix?] + [field×5] + [suffix?]
        new_elems = []

        def _txt_run(text, rpr=None):
            r = _etree.Element(f'{{{_WNS}}}r')
            if rpr is not None:
                r.append(copy.deepcopy(rpr))
            t = _etree.SubElement(r, f'{{{_WNS}}}t')
            t.set(f'{{{_XMNS}}}space', 'preserve')
            t.text = text
            return r

        if prefix:
            new_elems.append(_txt_run(prefix, rpr))

        new_elems.extend(_make_field_runs(bk_name, display_text, rpr))

        if suffix:
            new_elems.append(_txt_run(suffix, rpr))

        # Orijinal run'u kaldır, yenilerini yerine ekle
        p_elem.remove(run._r)
        for offset, elem in enumerate(new_elems):
            p_elem.insert(run_pos + offset, elem)

    return count


def add_cross_references(doc, dry_run=False):
    """
    Belgede eksik çapraz başvuruları tespit edip ekler:
      1. Caption paragraflarını tara → bookmark haritası oluştur
      2. Bookmark'ı olmayan caption'lara w:bookmark ekle
      3. Tüm paragraflarda düz metin referanslarını REF field zincirine çevir

    dry_run=True → belgeye dokunmadan sadece istatistik basar.
    Döner: {"captions": N, "bookmarks_added": N, "refs_converted": N}
    """
    tag = "[DRY-RUN] " if dry_run else ""
    print(f"\n[CrossRef] {tag}Çapraz başvuru analizi başlıyor...")

    # ── 1. Caption haritası ───────────────────────────────────────────────────
    caption_map = _scan_captions(doc)
    if not caption_map:
        print("[CrossRef] Caption bulunamadı — işlem atlandı.")
        return {"captions": 0, "bookmarks_added": 0, "refs_converted": 0, "details": []}

    print(f"[CrossRef] {len(caption_map)} caption bulundu.")

    # ── 2. Bookmark eksik olan caption'lar ───────────────────────────────────
    need_bk   = []
    seen_tc   = set()
    all_paras = list(doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                tc_id = id(cell._tc)
                if tc_id in seen_tc:
                    continue
                seen_tc.add(tc_id)
                all_paras.extend(cell.paragraphs)

    for para in all_paras:
        text = _para_text(para).strip()
        m    = _CAPTION_RE.match(text)
        if not m:
            continue
        key = _ck(m.group(1), m.group(2))
        if key not in caption_map:
            continue
        if not _has_ref_bk(para._p):
            need_bk.append((para, key, caption_map[key]))

    print(f"[CrossRef] Bookmark eklenecek: {len(need_bk)} caption")

    bookmarks_added = 0
    if not dry_run:
        bk_id = _max_bk_id(doc) + 1
        for para, key, bk_name in need_bk:
            _add_bk(para._p, bk_name, bk_id)
            bk_id           += 1
            bookmarks_added += 1
            print(f"  + Bookmark {bookmarks_added}/{len(need_bk)} eklendi")

    # ── 3. Düz metin referansları → REF field ────────────────────────────────
    refs_total   = 0
    conversions  = []   # {"konum","referans"} — diff raporunda göstermek için
    seen_tc2     = set()
    body_paras = list(doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                tc_id = id(cell._tc)
                if tc_id in seen_tc2:
                    continue
                seen_tc2.add(tc_id)
                body_paras.extend(cell.paragraphs)

    for para in body_paras:
        n = _convert_para_refs(para, caption_map, dry_run=dry_run, collect=conversions)
        if n and not dry_run:
            print(f"  → {n} ref dönüştürüldü")
        refs_total += n

    # ── Özet ─────────────────────────────────────────────────────────────────
    if dry_run:
        print(f"[CrossRef] DRY-RUN: {len(caption_map)} caption | "
              f"{len(need_bk)} bookmark eklenecek | "
              f"{refs_total} referans dönüştürülecek")
    else:
        print(f"[CrossRef] Tamamlandı: {bookmarks_added} bookmark eklendi | "
              f"{refs_total} referans dönüştürüldü")

    return {
        "captions":        len(caption_map),
        "bookmarks_added": bookmarks_added if not dry_run else len(need_bk),
        "refs_converted":  refs_total,
        "details":         conversions,
    }



# ─── LOKAL AI: BATCH (numaralı liste) ───

def _strip_think(text):
    """<think>...</think> veya benzeri düşünme bloklarını çıkar."""
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<thinking>.*?</thinking>', '', text, flags=re.DOTALL | re.IGNORECASE)
    return text.strip()


def _parse_numbered(raw, n_items):
    """
    Numaralı paragraf yanıtını parse eder → {0-tabanlı idx: text}

    Desteklenen formatlar (modeller farklı stil kullanabiliyor):
      [1] metin       [1]\nmetin
      1. metin        1)\nmetin
      **1** metin     ###1### metin
    """
    # Önce düşünme bloklarını temizle
    raw = _strip_think(raw)

    result = {}
    # Tüm yaygın numaralama biçimlerini tek regex ile yakala
    pattern = re.compile(
        r'(?:^|\n)\s*(?:\[(\d+)\]|\*\*\[?(\d+)\]?\*\*|###(\d+)###|(\d+)[.):])\s*\n?(.*?)(?=\n\s*(?:\[\d+\]|\*\*\[?\d+\]?\*\*|###\d+###|\d+[.):])|\Z)',
        re.DOTALL
    )
    for m in pattern.finditer(raw):
        # Hangi grup yakaladı?
        num_str = m.group(1) or m.group(2) or m.group(3) or m.group(4)
        if not num_str:
            continue
        num  = int(num_str) - 1   # 0-tabanlıya çevir
        text = m.group(5).strip()
        if 0 <= num < n_items and text and len(text) > 5:
            result[num] = text

    return result


def _correct_batch_local(items):
    """
    Lokal AI için numaralı batch: [N]\nmetin formatı.
    Döner: {local_idx: corrected_text}
    Parse başarısız → tek tek fallback.
    """
    parts = []
    for i, (_, _, _, text) in enumerate(items):
        parts.append(f"[{i+1}]\n{text}")
    user_prompt = "\n\n".join(parts)

    total_chars = sum(len(t) for _, _, _, t in items)
    raw = ai_backend.generate(
        system_prompt=SYSTEM_PROMPT_REWRITE_LOCAL,
        user_prompt=user_prompt,
        max_tokens=int(total_chars * 2.0) + 400
    )

    if not raw:
        print("  [BatchLocal] Model boş yanıt döndürdü — tek tek işleniyor...")
        return _fallback_single_local(items)

    parsed = _parse_numbered(raw, len(items))
    print(f"  [BatchLocal] Parse sonucu: {len(parsed)}/{len(items)} paragraf")

    # Sanitize
    cleaned = {}
    for idx, text in parsed.items():
        original = items[idx][3]
        clean = _sanitize(original, text, lenient=True)
        if clean:
            cleaned[idx] = clean
        elif (text.strip()
              and len(text.strip()) >= max(10, len(original) * 0.4)
              and re.search(r'[ğüşıöçĞÜŞİÖÇ]', text)):
            # Sanitize reddetti ama Türkçe karakter içeriyor → kabul et
            cleaned[idx] = text.strip()

    # Herhangi biri başarılıysa dön (eşik düşürüldü: 1 yeterli)
    if cleaned:
        return cleaned

    print(f"  [BatchLocal] Parse başarısız — tek tek işleniyor...")
    return _fallback_single_local(items)


def _fallback_single_local(items):
    """Her paragrafı ayrı ayrı gönderir."""
    single_prompt = (
        "Aşağıdaki inşaat mühendisliği raporu paragrafını TDK yazım kurallarına göre "
        "imla, noktalama ve dilbilgisi hatalarını düzelterek profesyonel biçimde yeniden yaz. "
        "İnşaat/hidrolik terimleri ve parantez içindeki ifadeleri AYNEN bırak. "
        "Yalnızca düzeltilmiş paragrafı yaz, başka hiçbir şey ekleme."
    )
    results = {}
    for i, (_, _, _, text) in enumerate(items):
        try:
            r = ai_backend.generate(single_prompt, text,
                                    max_tokens=int(len(text) * 2.0) + 300, task="small")
            if not r:
                continue
            print(f"    [Single {i+1}] Model yanıtı alındı")
            clean = _sanitize(text, r, lenient=True)
            if clean:
                results[i] = clean
            else:
                print(f"    [Single {i+1}] _sanitize reddetti")
        except Exception as ex:
            print(f"    [Single {i+1}] HATA: {ex}")
    return results


# ─── ONLİNE AI: BATCH (numaralı liste) ───

def _is_local_backend():
    return ai_backend._cfg.get("backend") == "lwa"


def _local_fallback_from_online(items):
    """
    Online batch başarısız oldu ve backend lokal'e geçti.
    items'ı BATCH_SIZE_LOCAL'lık alt gruplara böler, lokal prompt ile işler.
    Döner: {global_idx: corrected_text}
    """
    print(f"  [Batch→Lokal] Backend lokal'e geçti — {len(items)} paragraf "
          f"{BATCH_SIZE_LOCAL}'li gruplarla yeniden işleniyor...")
    results = {}
    for sub_start in range(0, len(items), BATCH_SIZE_LOCAL):
        sub = items[sub_start: sub_start + BATCH_SIZE_LOCAL]
        sub_result = _correct_batch_local(sub)
        for local_i, text in sub_result.items():
            results[sub_start + local_i] = text
    return results


class _QuotaExhausted(Exception):
    """Online AI kotası bitince fırlatılır — işlemi durdurur."""
    pass


def _correct_batch(items):
    """
    Online AI ile numaralı batch düzeltme — [N]\nmetin formatı.

    Döner: {local_idx: corrected_text}
    Kota bitince _QuotaExhausted fırlatır (çağıran döngüyü durdurur).
    """
    parts = [f"[{i+1}]\n{text}" for i, (_, _, _, text) in enumerate(items)]
    user_prompt = "\n\n".join(parts)

    total_chars = sum(len(t) for _, _, _, t in items)
    raw = ai_backend.generate(
        system_prompt=SYSTEM_PROMPT_REWRITE_ONLINE,
        user_prompt=user_prompt,
        max_tokens=int(total_chars * 2.0) + 500,
        task="big",
    )

    if not raw:
        if ai_backend._cfg.get("quota_exhausted"):
            raise _QuotaExhausted()
        return {}

    parsed = _parse_numbered(raw, len(items))
    if not parsed:
        print(f"  [Batch] Parse başarısız (0/{len(items)}) — tekil (küçük model) fallback deneniyor")
        return _fallback_single_online(items)

    cleaned = {}
    for idx, text in parsed.items():
        original = items[idx][3]
        clean = _sanitize(original, text)
        if clean:
            cleaned[idx] = clean

    return cleaned


_ONLINE_SINGLE_MAX = 5  # rate limit nedeniyle tekil fallback'te işlenecek azami paragraf


def _fallback_single_online(items):
    """
    _correct_batch batch parse'ı tamamen başarısız olduğunda çağrılır.
    Paragrafları TEK TEK, CLAUDE.md'nin "küçük task" modeliyle (task="small") dener.

    Rate limit (3 istek/dk, 20 sn/istek) yüzünden paragraf başına ≥20 sn sürer;
    bu yüzden azami _ONLINE_SINGLE_MAX paragraf işlenir, gerisi "işlenemedi" sayılır
    (sessizce kaybolmak yerine loglanır).

    Döner: {local_idx: corrected_text}
    Kota bitince _QuotaExhausted fırlatır (çağıranın döngüyü durdurması için).
    """
    single_prompt = (
        "Aşağıdaki inşaat mühendisliği raporu paragrafını TDK yazım kurallarına göre "
        "imla, noktalama ve dilbilgisi hatalarını düzelterek profesyonel biçimde yeniden yaz. "
        "İnşaat/hidrolik terimleri ve parantez içindeki ifadeleri AYNEN bırak. "
        "Yalnızca düzeltilmiş paragrafı yaz, başka hiçbir şey ekleme."
    )

    subset = items[:_ONLINE_SINGLE_MAX]
    if len(items) > _ONLINE_SINGLE_MAX:
        print(f"  [Batch→Tekil] {len(items)} paragraftan yalnızca ilk {_ONLINE_SINGLE_MAX}'i "
              f"tekil olarak denenecek (rate limit) — kalan {len(items) - _ONLINE_SINGLE_MAX} "
              f"paragraf bu turda işlenemedi.")

    results = {}
    for i, (_, _, _, text) in enumerate(subset):
        r = ai_backend.generate(single_prompt, text,
                                 max_tokens=int(len(text) * 2.0) + 300, task="small")
        if not r:
            if ai_backend._cfg.get("quota_exhausted"):
                raise _QuotaExhausted()
            print(f"    [Tekil {i+1}] boş yanıt — atlandı")
            continue
        clean = _sanitize(text, r)
        if clean:
            results[i] = clean
        else:
            print(f"    [Tekil {i+1}] _sanitize reddetti")

    return results


# ─── ANA FONKSİYON ───

def correct_document(input_path, output_path, crossref=False):
    """
    DOCX belgesini paragraf bazlı düzeltir ve output_path'e kaydeder.

    Lokal AI  → 5'li numaralı batch (SYSTEM_PROMPT_REWRITE_LOCAL)
    Online AI → 20'li numaralı batch (SYSTEM_PROMPT_REWRITE_ONLINE)

    crossref: True ise, düz metin "Şekil X"/"Tablo Y" atıflarını Word REF alan
        zincirine çevirir ve eksik caption bookmark'larını ekler (belge XML'ini
        değiştiren, metin-dışı bir dönüşüm). Varsayılan KAPALI — CLAUDE.md
        "başka hiçbir şeyi bozmayan, text tabanlı düzeltme" ilkesi gereği bu
        adım yalnızca açıkça istenirse çalışır. Yapılan dönüşümler diff
        raporuna ayrı bir bölüm olarak yazılır (bkz. sonuçtaki "crossrefs").

    Döner: {status, total, fixed, skipped, corrections:[...], crossrefs:{...}}
    """
    print(f"[TextCorrector] Belge yukleniyor: {os.path.basename(input_path)}")
    doc = Document(input_path)

    total = fixed = skipped = 0
    corrections = []

    is_local = ai_backend._cfg.get("backend") == "lwa"

    print(f"[TextCorrector] Backend: {ai_backend._cfg.get('backend', '?')} "
          f"| Mod: {'Lokal — paragraf bazlı' if is_local else 'Online — batch JSON'}")

    # Paragraf toplayıcı (tablolar dahil, lokal AI hariç)
    all_paras = [(i, p, "body") for i, p in enumerate(doc.paragraphs)]
    if not is_local:
        # Birleştirilmiş hücreleri (merged cells) tekrar saymamak için
        # hücre XML elementinin kimliğini takip et.
        # python-docx, row.cells'de birleşik hücreyi kapsadığı her sütun için
        # ayrı döndürür → aynı metin N kez düzeltilir → seen_tc ile engelle.
        seen_tc = set()
        for t_idx, table in enumerate(doc.tables):
            for r_idx, row in enumerate(table.rows):
                for c_idx, cell in enumerate(row.cells):
                    tc_id = id(cell._tc)
                    if tc_id in seen_tc:
                        continue          # Aynı birleşik hücreyi atla
                    seen_tc.add(tc_id)
                    for p_idx, para in enumerate(cell.paragraphs):
                        all_paras.append(
                            (f"t{t_idx}r{r_idx}c{c_idx}p{p_idx}", para, "table")
                        )

    print(f"[TextCorrector] Toplam paragraf: {len(all_paras)}")

    # Filtrele — düzeltmeye uygun olanları seç
    to_correct = []
    for para_id, para, location in all_paras:
        text  = _para_text(para)
        style = para.style.name if para.style else ""
        if _should_correct(text, style):
            to_correct.append((para_id, para, location, text))
        else:
            skipped += 1

    print(f"[TextCorrector] Duzeltme adayi: {len(to_correct)} | Atlandi: {skipped}")

    if is_local and len(to_correct) > 20:
        n_local_batches = (len(to_correct) + BATCH_SIZE_LOCAL - 1) // BATCH_SIZE_LOCAL
        est_min = n_local_batches * 20 // 60
        print(f"\n  [BİLGİ] Lokal AI: {len(to_correct)} paragraf, "
              f"{n_local_batches} grup ({BATCH_SIZE_LOCAL}'li), "
              f"tahmini ~{max(1, est_min)} dakika")
        print("  Rapor işlemi LWA'nın ortak yerel model kuyruğunda sürdürülecek.\n")

    t_start = time.time()

    # ══════════════════════════════════════════════
    # LOKAL AI: BATCH_SIZE_LOCAL'lık gruplar halinde
    # ══════════════════════════════════════════════
    if is_local:
        total = len(to_correct)
        n_batches_loc = (total + BATCH_SIZE_LOCAL - 1) // BATCH_SIZE_LOCAL

        for b_idx in range(n_batches_loc):
            if ai_backend.is_stop_requested():
                print(f"  [Durduruldu] {b_idx}/{n_batches_loc} grup işlendi, kullanıcı durdurdu.")
                break

            batch = to_correct[b_idx * BATCH_SIZE_LOCAL: (b_idx + 1) * BATCH_SIZE_LOCAL]
            print(f"  Grup {b_idx+1}/{n_batches_loc} ({len(batch)} paragraf)...", flush=True)

            try:
                raw_map = _correct_batch_local(batch)
            except Exception as e:
                print(f"  Grup {b_idx+1} HATA: {e}")
                raw_map = {}

            for local_idx, (para_id, para, location, text) in enumerate(batch):
                corrected = raw_map.get(local_idx)
                if corrected:
                    try:
                        applied = _apply_correction(para, corrected)
                        if applied:
                            corrections.append({
                                "id":        str(para_id),
                                "location":  location,
                                "original":  text,
                                "corrected": corrected,
                                "type":      "rewrite"
                            })
                            fixed += 1
                            print(f"    ✓ [{local_idx+1}] düzeltme uygulandı")
                        else:
                            print(f"    · [{local_idx+1}] format koruma: uygulama atlandı")
                    except Exception as e:
                        print(f"    UYGULAMA HATASI: {e}")
                else:
                    print(f"    · [{local_idx+1}] değişiklik yok")

            # ETA göstergesi
            elapsed = time.time() - t_start
            if elapsed > 3 and b_idx > 0:
                eta_s = elapsed / (b_idx + 1) * (n_batches_loc - b_idx - 1)
                print(f"  ── {b_idx+1}/{n_batches_loc} grup | "
                      f"Geçen: {int(elapsed//60)}:{int(elapsed%60):02d} | "
                      f"Kalan: ~{int(eta_s//60)}:{int(eta_s%60):02d}", flush=True)

    # ══════════════════════════════════════════════
    # ONLİNE AI: Numaralı batch
    # ══════════════════════════════════════════════
    else:
        n_batches = (len(to_correct) + BATCH_SIZE - 1) // BATCH_SIZE
        print(f"\n  [BİLGİ] Online AI: {len(to_correct)} paragraf, "
              f"{n_batches} grup ({BATCH_SIZE}'lik)\n")

        quota_ok = True
        for b_idx in range(n_batches):
            if not quota_ok:
                break
            if ai_backend.is_stop_requested():
                print(f"  [Durduruldu] {b_idx}/{n_batches} batch işlendi, kullanıcı durdurdu.")
                break

            batch = to_correct[b_idx * BATCH_SIZE: (b_idx + 1) * BATCH_SIZE]
            total += len(batch)
            print(f"  Batch {b_idx+1}/{n_batches} ({len(batch)} paragraf)...", flush=True)

            try:
                raw_map = _correct_batch(batch)
            except _QuotaExhausted:
                remaining = sum(len(to_correct[i * BATCH_SIZE: (i + 1) * BATCH_SIZE])
                                for i in range(b_idx, n_batches))
                print(f"\n{'═'*60}")
                print(f"  ⚠  GEMİNİ KOTASI BİTTİ — tüm modeller yanıt vermiyor.")
                print(f"     İşlenen : {b_idx}/{n_batches} batch  |  {fixed} düzeltme")
                print(f"     Kalan   : {remaining} paragraf düzeltilmedi")
                print(f"{'─'*60}")
                print(f"  Seçenekler:")
                print(f"    • Birkaç dakika bekleyip tekrar çalıştırın (kota sıfırlanır)")
                print(f"    • Programı yeniden başlatın ve Mod=2 (Lokal AI) seçin")
                print(f"{'═'*60}\n")
                quota_ok = False
                raw_map  = {}
            except Exception as e:
                print(f"  Batch {b_idx+1} HATA: {e}")
                raw_map = {}

            batch_fixed = 0
            for local_idx, (para_id, para, location, text) in enumerate(batch):
                # _correct_batch içinde zaten _sanitize yapıldı; burada tekrar çağırma
                corrected = raw_map.get(local_idx)

                if corrected:
                    try:
                        applied = _apply_correction(para, corrected)
                        if applied:
                            corrections.append({
                                "id":        str(para_id),
                                "location":  location,
                                "original":  text,
                                "corrected": corrected,
                                "type":      "rewrite"
                            })
                            fixed += 1
                            batch_fixed += 1
                            print(f"    ✓ [{local_idx+1}] düzeltme uygulandı")
                        else:
                            print(f"    · [{local_idx+1}] format koruma: uygulama atlandı")
                    except Exception as e:
                        print(f"    UYGULAMA HATASI [{local_idx+1}]: {e}")

            # ETA göstergesi
            elapsed = time.time() - t_start
            if b_idx > 0 and elapsed > 2:
                eta_s = elapsed / (b_idx + 1) * (n_batches - b_idx - 1)
                print(f"  ── {b_idx+1}/{n_batches} batch | "
                      f"{batch_fixed}/{len(batch)} düzeltme | "
                      f"Geçen: {int(elapsed//60)}:{int(elapsed%60):02d} | "
                      f"Kalan: ~{int(eta_s//60)}:{int(eta_s%60):02d}", flush=True)

    # ── Çapraz başvurular (opt-in — varsayılan kapalı, bkz. correct_document docstring) ──
    if crossref:
        xref = add_cross_references(doc)
    else:
        xref = {"captions": 0, "bookmarks_added": 0, "refs_converted": 0, "details": [],
                "enabled": False}

    # Kaydet
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc.save(output_path)

    print(f"\n[TextCorrector] Tamamlandı: {fixed} düzeltme | {skipped} atlandı")
    if crossref:
        print(f"[CrossRef]      Özet: {xref['captions']} caption | "
              f"{xref['bookmarks_added']} bookmark | {xref['refs_converted']} ref dönüştürüldü")
    else:
        print("[CrossRef]      Kapalı (--crossref / AI_CROSSREF=1 ile açılabilir)")
    print(f"[TextCorrector] Kaydedildi: {output_path}")

    return {
        "status":      "ok",
        "total":       total,
        "fixed":       fixed,
        "skipped":     skipped,
        "corrections": corrections,
        "crossrefs":   xref,
    }




def run(input_path, output_path, mode="3", crossref=False):
    if not ai_backend._cfg["backend"]:
        if not ai_backend.detect_backend(mode):
            print("[TextCorrector] AI backend bulunamadı!")
            return {"status": "no_backend"}
    return correct_document(input_path, output_path, crossref=crossref)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Kullanım: python text_corrector_agent.py <input.docx> <output.docx>")
        sys.exit(1)
    ai_backend.detect_backend("3")
    run(sys.argv[1], sys.argv[2])
