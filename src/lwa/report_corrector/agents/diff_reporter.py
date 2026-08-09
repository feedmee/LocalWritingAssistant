"""
Diff Reporter (diff_reporter.py)
Orijinal ve düzeltilmiş paragraflar arasındaki farkları raporlar.

Çıktılar:
  - _diff.html : Tarayıcıda renkli görünüm (del=kırmızı, ins=yeşil)
  - _diff.txt  : Terminal/metin okuyucu için [-eski-]{+yeni+} formatı
"""
import re
import difflib
import datetime


# ─── KELIME BAZLI DIFF ───

def _word_diff_spans(old_text, new_text):
    """
    İki metin arasındaki kelime bazlı farkı hesaplar.
    Döner: (old_spans, new_spans)
    Her span: (text, tag)  tag ∈ {"equal","delete","insert","replace"}
    """
    # Boşlukları ayırıcı olarak sakla
    old_tokens = re.split(r'(\s+)', old_text)
    new_tokens = re.split(r'(\s+)', new_text)

    matcher = difflib.SequenceMatcher(None, old_tokens, new_tokens, autojunk=False)
    old_spans = []
    new_spans = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        old_chunk = ''.join(old_tokens[i1:i2])
        new_chunk = ''.join(new_tokens[j1:j2])
        if tag == 'equal':
            old_spans.append((old_chunk, 'equal'))
            new_spans.append((new_chunk, 'equal'))
        elif tag == 'delete':
            old_spans.append((old_chunk, 'delete'))
        elif tag == 'insert':
            new_spans.append((new_chunk, 'insert'))
        elif tag == 'replace':
            old_spans.append((old_chunk, 'replace'))
            new_spans.append((new_chunk, 'replace'))

    return old_spans, new_spans


def _spans_to_html(spans, side):
    """Span listesini HTML'e çevirir. side: 'old' veya 'new'."""
    parts = []
    for text, tag in spans:
        esc = (text.replace('&', '&amp;')
                   .replace('<', '&lt;')
                   .replace('>', '&gt;'))
        if tag == 'equal':
            parts.append(esc)
        elif tag in ('delete', 'replace') and side == 'old':
            parts.append(f'<del>{esc}</del>')
        elif tag in ('insert', 'replace') and side == 'new':
            parts.append(f'<ins>{esc}</ins>')
        # Diğer kombinasyonlar (insert tarafında delete işareti vb.) gösterilmez
    return ''.join(parts)


def _spans_to_txt(old_spans, new_spans):
    """Span listelerini [-eski-]{+yeni+} TXT formatına çevirir."""
    result = []
    old_list = list(old_spans)
    new_list = list(new_spans)
    oi = ni = 0
    while oi < len(old_list) or ni < len(new_list):
        # Eşit token varsa her iki taraftan ilerle
        if oi < len(old_list) and old_list[oi][1] == 'equal':
            result.append(old_list[oi][0])
            oi += 1
            if ni < len(new_list) and new_list[ni][1] == 'equal':
                ni += 1
        elif oi < len(old_list) and old_list[oi][1] in ('delete', 'replace'):
            result.append(f'[-{old_list[oi][0]}-]')
            oi += 1
            # Karşılık gelen insert/replace varsa
            if ni < len(new_list) and new_list[ni][1] in ('insert', 'replace'):
                result.append(f'{{+{new_list[ni][0]}+}}')
                ni += 1
        elif ni < len(new_list) and new_list[ni][1] in ('insert', 'replace'):
            result.append(f'{{+{new_list[ni][0]}+}}')
            ni += 1
        else:
            oi += 1
            ni += 1

    return ''.join(result)


# ─── RAPOR ÜRETİMİ ───

def generate_diff_report(corrections, output_docx_path, suggestions=None, crossrefs=None):
    """
    corrections : [{"id":..., "location":..., "original":..., "corrected":...}]
                  Uygulanmış düzeltmeler → kırmızı/yeşil
    suggestions : [{"id":..., "location":..., "original":..., "suggested":...}]
                  Uygulanmayan öneriler  → sarı (None ise bölüm yok)
    crossrefs   : [{"konum":..., "referans":...}]
                  Düz metin → Word çapraz başvuru (REF) alanına dönüştürülen atıflar
                  (yalnızca crossref=True ile çalıştırıldığında dolu olur; None/boş ise
                  bölüm hiç yazılmaz — bu belgede hiçbir yapısal dönüşüm yapılmadığı anlamına gelir)
    output_docx_path: output/.../rapor_duzeltilmis.docx
    Döner: (html_path, txt_path)
    """
    import os
    base = os.path.splitext(output_docx_path)[0]   # uzantı at
    base = base.replace('_duzeltilmis', '')         # suffix at
    html_path = base + '_diff.html'
    txt_path  = base + '_diff.txt'
    os.makedirs(os.path.dirname(html_path) or '.', exist_ok=True)

    suggestions = suggestions or []
    crossrefs = crossrefs or []
    _write_html(corrections, html_path, suggestions, crossrefs)
    _write_txt(corrections, txt_path, suggestions, crossrefs)

    return html_path, txt_path


def _suggestion_html(old_text, new_text):
    """Öneri için sarı kelime diff HTML'i üretir."""
    old_spans, new_spans = _word_diff_spans(old_text, new_text)
    parts_old = []
    parts_new = []
    for text, tag in old_spans:
        esc = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        if tag in ('replace', 'delete'):
            parts_old.append(f'<mark class="sug-old">{esc}</mark>')
        else:
            parts_old.append(esc)
    for text, tag in new_spans:
        esc = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        if tag in ('replace', 'insert'):
            parts_new.append(f'<mark class="sug-new">{esc}</mark>')
        else:
            parts_new.append(esc)
    return ''.join(parts_old), ''.join(parts_new)


def _write_html(corrections, html_path, suggestions=None, crossrefs=None):
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    suggestions = suggestions or []
    crossrefs = crossrefs or []
    rows = []

    for i, c in enumerate(corrections, 1):
        old_text = c.get('original', '')
        new_text = c.get('corrected', '')
        old_spans, new_spans = _word_diff_spans(old_text, new_text)
        old_html = _spans_to_html(old_spans, 'old')
        new_html = _spans_to_html(new_spans, 'new')
        loc = c.get('location', '-')
        pid = c.get('id', '-')
        badge = '<span class="badge-kesin">KESİN</span>' if c.get('type') == 'kesin' else ''

        rows.append(f"""
    <tr>
      <td class="num">{i}</td>
      <td class="loc">{loc}{badge}<br><span class="pid">#{pid}</span></td>
      <td class="before">{old_html}</td>
      <td class="after">{new_html}</td>
    </tr>""")

    # Suggestions bölümü
    sug_rows = []
    for i, s in enumerate(suggestions, 1):
        old_h, new_h = _suggestion_html(s.get('original', ''), s.get('suggested', ''))
        loc = s.get('location', '-')
        pid = s.get('id', '-')
        sug_rows.append(f"""
    <tr>
      <td class="num">{i}</td>
      <td class="loc">{loc}<br><span class="pid">#{pid}</span></td>
      <td class="before">{old_h}</td>
      <td class="after">{new_h}</td>
    </tr>""")

    sug_section = ""
    if sug_rows:
        sug_section = f"""
<h2 class="sec-title sug-title">Alan / Üslup Önerileri
  <span class="sec-sub">(uygulanmadı — mühendislik terimleri, ifade tercihleri)</span></h2>
<p class="legend">
  <span class="leg-sug-old">mevcut ifade</span> &nbsp;
  <span class="leg-sug-new">öneri</span>
</p>
<table>
  <thead>
    <tr>
      <th class="sug-head">#</th><th class="sug-head">Konum</th>
      <th class="sug-head">Mevcut</th><th class="sug-head">Öneri</th>
    </tr>
  </thead>
  <tbody>{''.join(sug_rows)}</tbody>
</table>"""

    # Çapraz başvuru dönüşümleri bölümü (yalnızca crossref=True ile üretildiyse dolu)
    xref_rows = []
    for i, x in enumerate(crossrefs, 1):
        konum = x.get('konum', '-')
        esc_konum = (konum.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
        ref = x.get('referans', '-')
        xref_rows.append(f"""
    <tr>
      <td class="num">{i}</td>
      <td class="before">{esc_konum}</td>
      <td class="after"><mark class="xref-mark">{ref}</mark> → Word çapraz başvuru alanına (REF) dönüştürüldü</td>
    </tr>""")

    xref_section = ""
    if xref_rows:
        xref_section = f"""
<h2 class="sec-title xref-title">Çapraz Başvuru Dönüşümleri
  <span class="sec-sub">(--crossref ile açıldı — belge yapısı değişti, metin değişmedi)</span></h2>
<p class="legend">
  Düz metin "Şekil X / Tablo Y" atıfları Word'ün REF alan zincirine çevrildi;
  görünen metin aynı kalır, ancak numara değişirse Word artık otomatik günceller.
</p>
<table>
  <thead>
    <tr>
      <th class="xref-head">#</th><th class="xref-head">Paragraf</th><th class="xref-head">Dönüşüm</th>
    </tr>
  </thead>
  <tbody>{''.join(xref_rows)}</tbody>
</table>"""

    html = f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<title>Düzeltme Diff Raporu</title>
<style>
  body {{
    font-family: 'Segoe UI', Tahoma, Arial, sans-serif;
    margin: 24px; background: #f7f8fa; color: #222;
  }}
  h1 {{ font-size: 1.3em; color: #2c3e50; margin-bottom: 4px; }}
  h2.sec-title {{ font-size: 1.1em; margin-top: 32px; margin-bottom: 8px; }}
  .sug-title {{ color: #c0561a; }}
  .sec-sub {{ font-size: 0.75em; font-weight: normal; color: #aaa; }}
  .meta {{ color: #888; font-size: 0.85em; margin-bottom: 16px; }}
  .badges {{ margin-bottom: 14px; }}
  .badge {{
    display: inline-block; padding: 4px 10px; border-radius: 4px;
    font-size: 0.84em; font-weight: 600; margin-right: 6px;
  }}
  .badge-applied {{ background: #2c3e50; color: white; }}
  .badge-sug     {{ background: #e67e22; color: white; }}
  table {{
    border-collapse: collapse; width: 100%; background: white;
    box-shadow: 0 1px 4px rgba(0,0,0,.08); border-radius: 6px; overflow: hidden;
    margin-bottom: 8px;
  }}
  thead th {{
    background: #34495e; color: white; padding: 10px 14px;
    text-align: left; font-size: 0.82em; font-weight: 600; letter-spacing: .03em;
  }}
  thead th.sug-head {{ background: #c0561a; }}
  td {{
    padding: 9px 14px; border-bottom: 1px solid #f0f0f0;
    vertical-align: top; font-size: 0.88em; line-height: 1.55;
  }}
  tr:last-child td {{ border-bottom: none; }}
  tr:hover td {{ background: #fafcff; }}
  .num {{ color: #bbb; width: 36px; text-align: right; font-size: 0.8em; }}
  .loc {{ color: #999; width: 80px; font-size: 0.78em; }}
  .pid {{ font-size: 0.72em; color: #ccc; }}
  .before {{ width: 44%; }}
  .after  {{ width: 44%; }}
  del {{
    background: #fde8e8; color: #c0392b;
    text-decoration: line-through; border-radius: 3px;
    padding: 1px 3px; margin: 0 1px;
  }}
  ins {{
    background: #e6f9ee; color: #1e8449;
    text-decoration: none; border-radius: 3px;
    padding: 1px 3px; margin: 0 1px;
  }}
  mark.sug-old {{
    background: #fde5cc; color: #7d3c00;
    text-decoration: line-through; border-radius: 3px;
    padding: 1px 3px; margin: 0 1px;
  }}
  mark.sug-new {{
    background: #fff0e0; color: #7d3c00;
    text-decoration: none; border-radius: 3px;
    padding: 1px 3px; margin: 0 1px;
    border-bottom: 2px dotted #e67e22;
  }}
  .badge-kesin {{
    display: inline-block; background: #e74c3c; color: white;
    font-size: 0.65em; padding: 1px 5px; border-radius: 3px;
    vertical-align: middle; margin-left: 4px;
  }}
  .legend {{
    font-size: 0.82em; color: #666; margin-bottom: 10px;
  }}
  .legend span {{ border-radius: 3px; padding: 1px 6px; }}
  .leg-del {{ background: #fde8e8; color: #c0392b; }}
  .leg-ins {{ background: #e6f9ee; color: #1e8449; }}
  .leg-sug-old {{ background: #fde5cc; color: #7d3c00; }}
  .leg-sug-new {{ background: #fff0e0; color: #7d3c00;
                  border-bottom: 2px dotted #e67e22; }}
  .xref-title {{ color: #2e74b5; }}
  thead th.xref-head {{ background: #2e74b5; }}
  mark.xref-mark {{
    background: #eaf2fb; color: #1c4c7c; border-radius: 3px;
    padding: 1px 3px; margin: 0 1px; font-weight: 600;
  }}
  .badge-xref {{ background: #2e74b5; color: white; }}
</style>
</head>
<body>
<h1>Metin Düzeltme — Diff Raporu</h1>
<div class="meta">Tarih: {now}</div>
<div class="badges">
  <span class="badge badge-applied">{len(corrections)} düzeltme uygulandı</span>
  {'<span class="badge badge-sug">' + str(len(suggestions)) + ' alan/üslup önerisi (uygulanmadı)</span>'
    if suggestions else ''}
  {'<span class="badge badge-xref">' + str(len(crossrefs)) + ' çapraz başvuru dönüşümü</span>'
    if crossrefs else ''}
</div>

<h2 class="sec-title">Uygulanan Düzeltmeler</h2>
<p class="legend">
  <span class="leg-del">kaldırılan</span> &nbsp;
  <span class="leg-ins">eklenen</span>
</p>
<table>
  <thead>
    <tr>
      <th>#</th><th>Konum</th><th>Önce</th><th>Sonra</th>
    </tr>
  </thead>
  <tbody>{''.join(rows) if rows else '<tr><td colspan="4" style="color:#aaa;text-align:center">Düzeltme yok</td></tr>'}
  </tbody>
</table>
{sug_section}
{xref_section}
</body>
</html>"""

    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html)


def _write_txt(corrections, txt_path, suggestions=None, crossrefs=None):
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    suggestions = suggestions or []
    crossrefs = crossrefs or []

    lines = [
        "METIN DUZELTME DIFF RAPORU",
        f"Tarih : {now}",
        f"Uygulanan duzeltme: {len(corrections)}",
        f"Oneri (uygulanmadi): {len(suggestions)}",
        f"Capraz basvuru donusumu: {len(crossrefs)}",
        "=" * 72,
        "",
        "  [-kaldirilan metin-]   {+eklenen metin+}",
        "  {?oneri?} -> degerlendirilmesi onerilen degisiklik",
        "",
    ]

    if corrections:
        lines.append("── UYGULANAN DUZELTMELER " + "─" * 47)
        lines.append("")

    for i, c in enumerate(corrections, 1):
        old_text = c.get('original', '')
        new_text = c.get('corrected', '')
        old_spans, new_spans = _word_diff_spans(old_text, new_text)
        diff_line = _spans_to_txt(old_spans, new_spans)
        loc = c.get('location', '-')
        pid = c.get('id', '-')

        lines.append(f"[{i}] {loc} / Para #{pid}")
        lines.append(f"  ONCE  : {old_text[:300]}")
        lines.append(f"  SONRA : {new_text[:300]}")
        lines.append(f"  DIFF  : {diff_line[:400]}")
        lines.append("")

    if suggestions:
        lines.append("")
        lines.append("── ONERILER (uygulanmadi, degerlendiriniz) " + "─" * 29)
        lines.append("")
        for i, s in enumerate(suggestions, 1):
            old_text = s.get('original', '')
            new_text = s.get('suggested', '')
            loc = s.get('location', '-')
            pid = s.get('id', '-')
            # Her edit pair'i listele
            edits_str = " | ".join(
                f"{old!r} -> {new!r}"
                for old, new in s.get('raw_edits', [])
            )
            lines.append(f"[{i}] {loc} / Para #{pid}")
            lines.append(f"  METIN : {old_text[:300]}")
            lines.append(f"  ONERI : {edits_str[:300]}")
            lines.append("")

    if crossrefs:
        lines.append("")
        lines.append("── CAPRAZ BASVURU DONUSUMLERI (--crossref) " + "─" * 29)
        lines.append("  Not: belge yapisi degisti, gorunen metin degismedi.")
        lines.append("")
        for i, x in enumerate(crossrefs, 1):
            lines.append(f"[{i}] {x.get('konum', '-')}")
            lines.append(f"  REFERANS : {x.get('referans', '-')} -> Word REF alanina donusturuldu")
            lines.append("")

    with open(txt_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
