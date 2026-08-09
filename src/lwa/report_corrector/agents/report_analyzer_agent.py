"""
Rapor Analiz Ajani (report_analyzer_agent.py)
Raporu GÜÇLENDİRMEK icin analiz eder ve diff-checker tarzi etkilesimli bir HTML
raporu uretir. Metin DEĞİŞTİRİLMEZ; yalnizca oneriler sunulur.

Kategoriler:
  • ÇELİŞKİLER  — celisen sayisal deger / mantik / zaman + (kural-tabanli) hatali
                  sekil/tablo atiflari ve tutarsiz tekerrur debileri
  • EKSİKLER    — guclu bir DSI raporunda olmasi gereken eksik bolumler  (YESIL)
  • FAZLALIKLAR — gereksiz/tekrarlayan, cikarilabilecek kisimlar          (KIRMIZI)
  • ÜSLUP       — zayif/mugla/pasif ifadeler icin guclendirme onerileri

Ozellikler:
  - Tum raporu kapsayan parcali (chunk) analiz
  - Kural-tabanli (deterministik) sekil/tablo referans + debi tutarlilik denetimi
  - Onem derecesi (Yuksek/Orta/Dusuk) + Rapor Saglik Skoru
  - Kesin konum + birebir alinti
  - Zengin, filtrelenebilir, katlanabilir HTML + ozet checklist TXT

Cikti: output/<ad>_analiz.html  ve  output/<ad>_analiz_ozet.txt
"""
import sys
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception: pass

import os
import re
import json
import time
import datetime
from . import ai_backend
from docx import Document

# src/ dizinini sys.path'e ekle (main.py üzerinden zaten ekli olur; doğrudan
# `python report_analyzer_agent.py` ile çalıştırıldığında da core/ paketine erişim için gerekli)
_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)
from ..core.textutil import split_into_chunks

# Parca basina azami metin ve azami parca sayisi (maliyet/sure dengesi)
CHUNK_CHARS = 20000
MAX_CHUNKS  = None

# DSİ hidrolik/taskin raporunda bulunmasi beklenen standart basliklar (eksik tespiti icin)
DSI_CHECKLIST = (
    "Beklenen standart bölümler: Giriş/Amaç-Kapsam; Proje yeri ve havza tanımı; "
    "Hidroloji (yağış-akış yöntemi, AGİ verileri, tekerrür debileri Q2..Q500 tablosu); "
    "Hidrolik hesap yöntemi (HEC-RAS vb. model kurulumu, sınır şartları); "
    "Manning pürüzlülük katsayısı seçimi ve gerekçesi; Memba/mansap kotları ve enkesitler; "
    "Yapı tasarımı (savak/köprü/ıslah) ve boyutlandırma; Sediment/rusubat değerlendirmesi; "
    "Sonuçlar; Değerlendirme ve Öneriler; Kaynakça/Referanslar."
)

SYSTEM_PROMPT = (
    "Sen DSİ (Devlet Su İşleri) taşkın ve hidrolik proje raporlarında uzman bir teknik "
    "editör ve kıdemli hidrolik mühendisisin. Sana bir teknik raporun (bir bölümünün) metni "
    "veriliyor. Amacın raporu DAHA GÜÇLÜ ve PROFESYONEL hale getirmek için dört açıdan analiz etmek:\n\n"
    "1) ÇELİŞKİLER: Birbiriyle çelişen sayısal değerler (debi, kot, uzunluk, alan), mantık "
    "çelişkileri ('gerekli değildir' vs 'önerilir'), zaman tutarsızlıkları, hatalı şekil/tablo atıfları.\n"
    "2) EKSİKLER: Güçlü bir DSİ raporunda olması gereken ama eksik bölüm/bilgiler. " + DSI_CHECKLIST + "\n"
    "3) FAZLALIKLAR: Gereksiz tekrar eden, konuyu zayıflatan, çıkarılabilecek kısımlar.\n"
    "4) ÜSLUP: Zayıf, muğlak, aşırı pasif veya gayri-resmi cümleler için daha güçlü, "
    "profesyonel DSİ üslubuyla yeniden yazım önerisi.\n\n"
    "Her bulgu için ÖNEM derecesi ver: 'yuksek' (kritik/teknik hata), 'orta', 'dusuk'.\n"
    "Her bulguda KONUM (ilgili bölüm başlığı) ve raporun KENDİ cümlesinden BİREBİR ALINTI ver.\n\n"
    "ÇIKTIYI SADECE şu JSON biçiminde ver (markdown/kod bloğu/açıklama YAZMA):\n"
    "{\n"
    '  "ozet": "raporun genel değerlendirmesi, 2-3 cümle",\n'
    '  "celiskiler": [{"konum","alinti1","alinti2","aciklama","oneri","onem"}],\n'
    '  "eksikler": [{"konum","baslik","onerilen_metin","gerekce","onem"}],\n'
    '  "fazlaliklar": [{"konum","alinti","gerekce","onem"}],\n'
    '  "uslup": [{"konum","mevcut","onerilen","gerekce","onem"}]\n'
    "}\n\n"
    "KURALLAR:\n"
    "- Bulunmayan kategori için boş liste [] ver.\n"
    "- Alıntılar KISA ve raporun KENDİ ifadeleri olsun; UYDURMA.\n"
    "- 'onerilen_metin'/'onerilen' eklenebilecek/yerine konabilecek hazır, profesyonel taslak olsun.\n"
    "- Yalnızca verilen metne dayan."
)


# ─── YAPISAL METİN ÇIKARMA ───

def _normnum(s):
    return s.replace('-', '.').strip()


_DEF_RE = re.compile(
    r'^\s*(Şekil|Sekil|Tablo|Çizelge|Cizelge|Fotoğraf|Fotograf|Resim|Grafik)\s+'
    r'(\d+(?:[.\-]\d+)*)', re.IGNORECASE)
_REF_RE = re.compile(
    r'(Şekil|Sekil|Tablo|Çizelge|Cizelge|Fotoğraf|Fotograf|Resim|Grafik)\s+'
    r'(\d+(?:[.\-]\d+)*)', re.IGNORECASE)

_FIG_FAM = {'şekil', 'sekil', 'fotoğraf', 'fotograf', 'resim', 'grafik'}


def _fam(word):
    return 'fig' if word.lower() in _FIG_FAM else 'tbl'


def _extract_structured(docx_path):
    """Tam metin + tanimli sekil/tablo numaralari + govde referanslarini cikarir."""
    doc = Document(docx_path)
    parts, defined, refs = [], set(), []
    cur_head = "(başlangıç)"

    for p in doc.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        style = (p.style.name if p.style else "") or ""
        if "Heading" in style:
            cur_head = t
            parts.append(f"\n=== {t} ===\n")
            continue

        is_caption = style.lower() in ("caption", "table of figures") or _DEF_RE.match(t)
        if is_caption:
            m = _DEF_RE.match(t)
            if m:
                defined.add((_fam(m.group(1)), _normnum(m.group(2))))
            parts.append(t)
            continue

        # Govde referanslari
        for m in _REF_RE.finditer(t):
            refs.append({"fam": _fam(m.group(1)), "num": _normnum(m.group(2)),
                         "konum": cur_head, "alinti": t[:240]})
        parts.append(t)

    # Tablolar
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append("[ " + " || ".join(cells) + " ]")

    return "\n".join(parts), defined, refs


# ─── DETERMİNİSTİK DENETİMLER ───

def _reference_findings(defined, refs):
    """Hedefi olmayan sekil/tablo atiflarini yakalar (kural-tabanli)."""
    has = {f for f, _ in defined}
    out, seen = [], set()
    for r in refs:
        if r["fam"] not in has:        # bu ailede hic tanim yoksa dogrulayamayiz
            continue
        if (r["fam"], r["num"]) in defined:
            continue
        if (r["fam"], r["num"]) in seen:
            continue
        seen.add((r["fam"], r["num"]))
        label = "Şekil" if r["fam"] == "fig" else "Tablo"
        tur = "şekil" if r["fam"] == "fig" else "tablo"
        out.append({
            "konum": r["konum"],
            "alinti1": r["alinti"],
            "alinti2": "",
            "aciklama": (f"Metinde '{label} {r['num']}' atfı var; ancak belgede bu numarada "
                         f"bir {tur} başlığı (caption) bulunamadı. Atıf numarası hatalı olabilir."),
            "oneri": f"'{label} {r['num']}' atfını gerçek {tur} numarasıyla eşleştirin.",
            "onem": "yuksek", "kaynak": "kural",
        })
    return out


def _numeric_findings(full):
    """Ayni tekerrur debisinin (Qxxx) farkli degerlerle gectigi durumlari yakalar."""
    vals = {}
    for m in re.finditer(
            r'Q\s?(\d{1,4})\b[^\dQ\n]{0,25}?(\d{1,4}(?:[.,]\d+)?)\s*m\s*[³3]\s*/\s*s',
            full, re.IGNORECASE):
        label = "Q" + m.group(1)
        v = m.group(2).replace(',', '.')
        vals.setdefault(label, {})
        vals[label][v] = vals[label].get(v, 0) + 1
    out = []
    for label, vv in vals.items():
        if len(vv) > 1:
            pairs = ", ".join(f"{v} m³/s ({c}×)" for v, c in vv.items())
            out.append({
                "konum": "Hidroloji / tekerrür debileri",
                "alinti1": f"{label}: {pairs}",
                "alinti2": "",
                "aciklama": f"{label} tekerrür debisi raporun farklı yerlerinde farklı değerlerle geçiyor.",
                "oneri": f"{label} değerini tüm raporda tek ve doğru değere sabitleyin.",
                "onem": "yuksek", "kaynak": "kural",
            })
    return out


# ─── JSON PARSE (savunmaci) ───

def _loads_tolerant(s):
    try:
        return json.loads(s)
    except json.JSONDecodeError as e:
        s2 = s[:e.pos].rstrip()
        s2 = re.sub(r',\s*"[^"]*"\s*:?\s*$', '', s2)
        s2 = s2.rstrip().rstrip(',')
        s2 += ']' * max(0, s2.count('[') - s2.count(']'))
        s2 += '}' * max(0, s2.count('{') - s2.count('}'))
        try:
            return json.loads(s2)
        except Exception:
            return None
    except Exception:
        return None


def _norm_onem(v):
    v = str(v or "").strip().lower()
    if v.startswith(("yük", "yuk", "high", "kri", "crit")):
        return "yuksek"
    if v.startswith(("düş", "dus", "low")):
        return "dusuk"
    return "orta"


def _parse_json(raw):
    if not raw:
        return None
    text = raw.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    i = text.find('{')
    if i != -1:
        j = text.rfind('}')
        text = text[i:j + 1] if j > i else text[i:]
    data = _loads_tolerant(text)
    if not isinstance(data, dict):
        return None

    def _lst(key):
        return [x for x in (data.get(key) or []) if isinstance(x, dict)]

    out = {
        "ozet": data.get("ozet", "") or "",
        "celiskiler": _lst("celiskiler"),
        "eksikler": _lst("eksikler"),
        "fazlaliklar": _lst("fazlaliklar"),
        "uslup": _lst("uslup"),
    }
    # alan adi uyumu + onem normalize + kaynak=ai
    for c in out["celiskiler"]:
        c.setdefault("alinti1", c.get("ifade1", ""))
        c.setdefault("alinti2", c.get("ifade2", ""))
        c["onem"] = _norm_onem(c.get("onem")); c.setdefault("kaynak", "ai")
    for e in out["eksikler"]:
        e["onem"] = _norm_onem(e.get("onem")); e.setdefault("kaynak", "ai")
    for f in out["fazlaliklar"]:
        f.setdefault("alinti", f.get("metin", ""))
        f["onem"] = _norm_onem(f.get("onem")); f.setdefault("kaynak", "ai")
    for u in out["uslup"]:
        u["onem"] = _norm_onem(u.get("onem")); u.setdefault("kaynak", "ai")
    return out


# ─── PARÇALAMA + BİRLEŞTİRME ───

def _chunks(full):
    """Metni baslik sinirlarinda ~CHUNK_CHARS'lik parcalara boler (core.textutil)."""
    return split_into_chunks(full, ai_backend.chunk_chars("analysis"))


def _dedupe_key(cat, it):
    if cat == "celiskiler":
        main = it.get("alinti1", "")
    elif cat == "eksikler":
        main = it.get("baslik", "")
    elif cat == "uslup":
        main = it.get("mevcut", "")
    else:
        main = it.get("alinti", "")
    return (it.get("konum", "").strip().lower(), main.strip().lower()[:60])


def _merge(results):
    out = {"ozet": "", "celiskiler": [], "eksikler": [], "fazlaliklar": [], "uslup": []}
    seen = {k: set() for k in ("celiskiler", "eksikler", "fazlaliklar", "uslup")}
    for r in results:
        if r.get("ozet") and not out["ozet"]:
            out["ozet"] = r["ozet"]
        for cat in seen:
            for it in r.get(cat, []):
                k = _dedupe_key(cat, it)
                if k in seen[cat]:
                    continue
                seen[cat].add(k)
                out[cat].append(it)
    return out


def _sort_by_severity(items):
    order = {"yuksek": 0, "orta": 1, "dusuk": 2}
    return sorted(items, key=lambda x: order.get(x.get("onem", "orta"), 1))


def _score(data):
    """Rapor Sağlık Skoru (0-100). Doygunluk (saturating) modeli: çok sayıda
    bulgu skoru sıfıra çakmaz, ayırt edici kalır. Üslup bulguları (iyileştirme)
    hatalardan daha hafif tartılır; çelişkiler en ağır."""
    w = {"yuksek": 5, "orta": 2, "dusuk": 1}
    cat_mult = {"celiskiler": 1.2, "eksikler": 1.0, "fazlaliklar": 0.7, "uslup": 0.4}
    weighted = 0.0
    for cat, mult in cat_mult.items():
        for it in data.get(cat, []):
            weighted += w.get(it.get("onem", "orta"), 2) * mult
    K = 90.0  # weighted=K → skor 50 (temiz rapor 80+, vasat 40-60, sorunlu <40)
    return int(round(100 * K / (K + weighted)))


# ─── HTML ───

def _esc(s):
    return (str(s or "").replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))


_SEV_LBL = {"yuksek": "YÜKSEK", "orta": "ORTA", "dusuk": "DÜŞÜK"}

_CSS = """
  body{font-family:'Segoe UI',Tahoma,Arial,sans-serif;margin:0;background:#f4f6f9;color:#222;}
  .wrap{max-width:1000px;margin:0 auto;padding:24px;}
  h1{font-size:1.4em;color:#2c3e50;margin:0 0 2px;}
  .meta{color:#888;font-size:.85em;margin-bottom:14px;}
  .top{display:flex;gap:18px;align-items:stretch;flex-wrap:wrap;margin-bottom:16px;}
  .score{flex:0 0 150px;background:#fff;border-radius:10px;text-align:center;padding:16px 10px;
         box-shadow:0 1px 5px rgba(0,0,0,.08);}
  .score .v{font-size:2.4em;font-weight:800;line-height:1;}
  .score .l{font-size:.78em;color:#888;margin-top:4px;}
  .sg{color:#1e8449;} .sa{color:#c0851a;} .sr{color:#c0392b;}
  .summary{flex:1;min-width:280px;background:#fff;border-left:4px solid #2c3e50;padding:12px 16px;
           border-radius:8px;box-shadow:0 1px 5px rgba(0,0,0,.06);}
  table.sum{border-collapse:collapse;margin-top:10px;font-size:.85em;width:100%;}
  table.sum th,table.sum td{border:1px solid #e3e6ea;padding:4px 9px;text-align:center;}
  table.sum th{background:#34495e;color:#fff;font-weight:600;}
  table.sum td.cat{text-align:left;font-weight:600;color:#444;}
  .nav{margin:6px 0 4px;font-size:.9em;}
  .nav a{color:#2c3e50;text-decoration:none;margin-right:14px;border-bottom:1px dotted #aaa;}
  .filters{margin:10px 0 18px;}
  .fbtn{border:1px solid #ccc;background:#fff;border-radius:16px;padding:4px 13px;cursor:pointer;
        font-size:.82em;margin-right:6px;color:#555;}
  .fbtn.active{background:#2c3e50;color:#fff;border-color:#2c3e50;}
  .warn{background:#fff3cd;color:#8a6d00;padding:8px 12px;border-radius:6px;font-size:.85em;margin:10px 0;}
  h2.sec{font-size:1.12em;margin:26px 0 10px;padding-bottom:5px;border-bottom:2px solid #e3e6ea;}
  .cnt{color:#aaa;font-size:.8em;}
  .card{background:#fff;border-radius:8px;padding:0;margin-bottom:12px;box-shadow:0 1px 4px rgba(0,0,0,.07);overflow:hidden;}
  .card.cel{border-left:4px solid #f1c40f;} .card.add{border-left:4px solid #1e8449;}
  .card.rem{border-left:4px solid #c0392b;} .card.sty{border-left:4px solid #2e74b5;}
  .card-head{display:flex;align-items:center;gap:9px;padding:11px 15px;cursor:pointer;}
  .card-head:hover{background:#fafcff;}
  .num{background:#34495e;color:#fff;min-width:22px;height:22px;border-radius:50%;
       display:inline-flex;align-items:center;justify-content:center;font-size:.76em;}
  .loc{color:#444;font-weight:600;font-size:.9em;flex:1;}
  .sev{font-size:.68em;font-weight:800;padding:2px 7px;border-radius:4px;letter-spacing:.03em;}
  .sev-yuksek{background:#fde8e8;color:#c0392b;} .sev-orta{background:#fff3cd;color:#8a6d00;}
  .sev-dusuk{background:#eef2f7;color:#5a6b7b;}
  .tag{font-size:.68em;font-weight:700;padding:2px 7px;border-radius:4px;}
  .tag-cel{background:#fff3cd;color:#8a6d00;} .tag-add{background:#e6f9ee;color:#1e8449;}
  .tag-rem{background:#fde8e8;color:#c0392b;} .tag-sty{background:#eaf2fb;color:#2e74b5;}
  .src{font-size:.62em;color:#999;border:1px solid #ddd;border-radius:3px;padding:1px 5px;}
  .chev{color:#bbb;font-size:.9em;transition:transform .15s;}
  .card.collapsed .chev{transform:rotate(-90deg);}
  .card-body{padding:0 15px 13px;}
  .card.collapsed .card-body{display:none;}
  .two{display:flex;gap:12px;margin-bottom:8px;flex-wrap:wrap;}
  .box{flex:1;min-width:200px;padding:9px 12px;border-radius:5px;font-size:.9em;line-height:1.5;}
  .box-lbl{font-size:.68em;font-weight:700;color:#8a6d00;margin-bottom:3px;}
  .box-a,.box-b{background:#fffbea;border:1px solid #f6e6a8;}
  .sub-title{font-weight:700;color:#1e6e3c;margin:2px 0 6px;}
  .ins{background:#e6f9ee;color:#14532d;padding:9px 12px;border-radius:5px;line-height:1.55;font-size:.92em;}
  .del{background:#fde8e8;color:#7d1f1f;padding:9px 12px;border-radius:5px;line-height:1.55;font-size:.92em;}
  .del.strike{text-decoration:line-through;}
  .exp{color:#444;font-size:.86em;margin-top:7px;line-height:1.5;}
  .fix{color:#1e6e3c;font-size:.86em;margin-top:4px;line-height:1.5;}
  .empty{color:#aaa;font-style:italic;}
  @media print{.filters,.nav{display:none;} .card.collapsed .card-body{display:block;} body{background:#fff;}}
"""

_JS = """
function filterSev(s,btn){
  document.querySelectorAll('.card').forEach(function(c){
    c.style.display=(s==='all'||c.dataset.onem===s)?'':'none';
  });
  document.querySelectorAll('.fbtn').forEach(function(b){b.classList.remove('active');});
  if(btn)btn.classList.add('active');
}
function toggleCard(h){h.parentElement.classList.toggle('collapsed');}
function toggleAll(collapse){
  document.querySelectorAll('.card').forEach(function(c){
    if(collapse)c.classList.add('collapsed'); else c.classList.remove('collapsed');
  });
}
"""


def _sev(onem):
    return f'<span class="sev sev-{onem}">{_SEV_LBL.get(onem, "ORTA")}</span>'


def _src(it):
    return '<span class="src">kural</span>' if it.get("kaynak") == "kural" else ''


def _cel_card(i, c):
    a1 = _esc(c.get("alinti1", ""))
    a2 = _esc(c.get("alinti2", ""))
    boxes = f'<div class="box box-a"><div class="box-lbl">İFADE 1</div>{a1}</div>'
    if a2:
        boxes += f'<div class="box box-b"><div class="box-lbl">İFADE 2</div>{a2}</div>'
    return f"""
    <div class="card cel" data-onem="{c.get('onem','orta')}">
      <div class="card-head" onclick="toggleCard(this)">
        <span class="num">{i}</span><span class="loc">{_esc(c.get('konum','-'))}</span>
        {_sev(c.get('onem','orta'))}<span class="tag tag-cel">ÇELİŞKİ</span>{_src(c)}
        <span class="chev">▼</span></div>
      <div class="card-body">
        <div class="two">{boxes}</div>
        <div class="exp"><b>Neden çelişki:</b> {_esc(c.get('aciklama',''))}</div>
        <div class="fix"><b>Öneri:</b> {_esc(c.get('oneri',''))}</div>
      </div>
    </div>"""


def _eks_card(i, e):
    return f"""
    <div class="card add" data-onem="{e.get('onem','orta')}">
      <div class="card-head" onclick="toggleCard(this)">
        <span class="num">{i}</span><span class="loc">{_esc(e.get('konum','-'))}</span>
        {_sev(e.get('onem','orta'))}<span class="tag tag-add">+ EKLENMELİ</span>
        <span class="chev">▼</span></div>
      <div class="card-body">
        <div class="sub-title">{_esc(e.get('baslik',''))}</div>
        <div class="ins">{_esc(e.get('onerilen_metin',''))}</div>
        <div class="exp"><b>Neden gerekli:</b> {_esc(e.get('gerekce',''))}</div>
      </div>
    </div>"""


def _faz_card(i, f):
    return f"""
    <div class="card rem" data-onem="{f.get('onem','orta')}">
      <div class="card-head" onclick="toggleCard(this)">
        <span class="num">{i}</span><span class="loc">{_esc(f.get('konum','-'))}</span>
        {_sev(f.get('onem','orta'))}<span class="tag tag-rem">− ÇIKARILMALI</span>
        <span class="chev">▼</span></div>
      <div class="card-body">
        <div class="del strike">{_esc(f.get('alinti',''))}</div>
        <div class="exp"><b>Neden çıkarılmalı:</b> {_esc(f.get('gerekce',''))}</div>
      </div>
    </div>"""


def _sty_card(i, u):
    return f"""
    <div class="card sty" data-onem="{u.get('onem','orta')}">
      <div class="card-head" onclick="toggleCard(this)">
        <span class="num">{i}</span><span class="loc">{_esc(u.get('konum','-'))}</span>
        {_sev(u.get('onem','orta'))}<span class="tag tag-sty">ÜSLUP</span>
        <span class="chev">▼</span></div>
      <div class="card-body">
        <div class="del">{_esc(u.get('mevcut',''))}</div>
        <div class="ins" style="margin-top:6px">{_esc(u.get('onerilen',''))}</div>
        <div class="exp"><b>Gerekçe:</b> {_esc(u.get('gerekce',''))}</div>
      </div>
    </div>"""


def _sec(anchor, title, rows, empty_msg):
    body = "".join(rows) if rows else f'<p class="empty">{empty_msg}</p>'
    return (f'<h2 class="sec" id="{anchor}">{title} '
            f'<span class="cnt">({len(rows)})</span></h2>{body}')


def _count_sev(items):
    c = {"yuksek": 0, "orta": 0, "dusuk": 0}
    for it in items:
        c[it.get("onem", "orta")] = c.get(it.get("onem", "orta"), 0) + 1
    return c


def _write_html(data, out_html, source_name, score, truncated=False, coverage=""):
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    cel = _sort_by_severity(data.get("celiskiler", []))
    eks = _sort_by_severity(data.get("eksikler", []))
    faz = _sort_by_severity(data.get("fazlaliklar", []))
    sty = _sort_by_severity(data.get("uslup", []))

    cel_rows = [_cel_card(i, c) for i, c in enumerate(cel, 1)]
    eks_rows = [_eks_card(i, e) for i, e in enumerate(eks, 1)]
    faz_rows = [_faz_card(i, f) for i, f in enumerate(faz, 1)]
    sty_rows = [_sty_card(i, u) for i, u in enumerate(sty, 1)]

    sc_cls = "sg" if score >= 80 else ("sa" if score >= 50 else "sr")

    # Özet tablosu
    def row(cat_name, items):
        c = _count_sev(items)
        return (f'<tr><td class="cat">{cat_name}</td><td>{c["yuksek"]}</td>'
                f'<td>{c["orta"]}</td><td>{c["dusuk"]}</td><td>{len(items)}</td></tr>')
    sum_table = (
        '<table class="sum"><tr><th>Kategori</th><th>Yüksek</th><th>Orta</th>'
        '<th>Düşük</th><th>Toplam</th></tr>'
        + row("Çelişkiler", cel) + row("Eksikler", eks)
        + row("Fazlalıklar", faz) + row("Üslup", sty) + '</table>')

    trunc_note = (f'<div class="warn">⚠ {_esc(coverage)}</div>' if truncated else '')

    parts = []
    parts.append('<!DOCTYPE html><html lang="tr"><head><meta charset="UTF-8">')
    parts.append(f'<title>Rapor Analizi — {_esc(source_name)}</title>')
    parts.append('<style>' + _CSS + '</style></head><body><div class="wrap">')
    parts.append('<h1>Rapor Analizi — Güçlendirme Önerileri</h1>')
    parts.append(f'<div class="meta">Kaynak: {_esc(source_name)} &nbsp;|&nbsp; Tarih: {now}</div>')
    parts.append(trunc_note)
    parts.append('<div class="top">')
    parts.append(f'<div class="score"><div class="v {sc_cls}">{score}</div>'
                 '<div class="l">RAPOR SAĞLIK<br>SKORU / 100</div></div>')
    parts.append('<div class="summary"><b>Genel Değerlendirme:</b> '
                 + (_esc(data.get("ozet", "")) or "Değerlendirme üretilemedi.")
                 + sum_table + '</div>')
    parts.append('</div>')
    parts.append('<div class="nav"><b>Bölümler:</b> '
                 '<a href="#cel">Çelişkiler</a><a href="#eks">Eksikler</a>'
                 '<a href="#faz">Fazlalıklar</a><a href="#sty">Üslup</a></div>')
    parts.append('<div class="filters"><b>Önem:</b> '
                 '<button class="fbtn active" onclick="filterSev(\'all\',this)">Tümü</button>'
                 '<button class="fbtn" onclick="filterSev(\'yuksek\',this)">Yüksek</button>'
                 '<button class="fbtn" onclick="filterSev(\'orta\',this)">Orta</button>'
                 '<button class="fbtn" onclick="filterSev(\'dusuk\',this)">Düşük</button>'
                 '&nbsp;&nbsp;<button class="fbtn" onclick="toggleAll(true)">Hepsini kapat</button>'
                 '<button class="fbtn" onclick="toggleAll(false)">Hepsini aç</button></div>')
    parts.append(_sec("cel", "Çelişkiler", cel_rows, "Belirgin çelişki tespit edilmedi."))
    parts.append(_sec("eks", "Eklenmesi Önerilenler", eks_rows, "Önemli bir eksik tespit edilmedi."))
    parts.append(_sec("faz", "Çıkarılması Önerilenler", faz_rows, "Gereksiz/fazlalık içerik tespit edilmedi."))
    parts.append(_sec("sty", "Üslup Güçlendirme", sty_rows, "Üslup önerisi yok."))
    parts.append('</div><script>' + _JS + '</script></body></html>')

    os.makedirs(os.path.dirname(out_html), exist_ok=True)
    with open(out_html, 'w', encoding='utf-8') as f:
        f.write("".join(parts))


def _write_txt(data, out_txt, source_name, score):
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    L = ["RAPOR ANALİZİ — ÖZET KONTROL LİSTESİ",
         f"Kaynak : {source_name}", f"Tarih  : {now}",
         f"Rapor Sağlık Skoru: {score}/100", "=" * 60, ""]
    if data.get("ozet"):
        L += ["GENEL DEĞERLENDİRME:", data["ozet"], ""]

    def block(title, items, fmt):
        if not items:
            return
        L.append(f"── {title} ({len(items)}) " + "─" * max(0, 40 - len(title)))
        for it in _sort_by_severity(items):
            L.append(f"[ ] ({_SEV_LBL.get(it.get('onem','orta'))}) {fmt(it)}")
        L.append("")

    block("ÇELİŞKİLER", data.get("celiskiler", []),
          lambda c: f"{c.get('konum','-')} — {c.get('aciklama','')}")
    block("EKLENMESİ ÖNERİLENLER", data.get("eksikler", []),
          lambda e: f"{e.get('konum','-')} — {e.get('baslik','')}")
    block("ÇIKARILMASI ÖNERİLENLER", data.get("fazlaliklar", []),
          lambda f: f"{f.get('konum','-')} — {f.get('gerekce','')}")
    block("ÜSLUP", data.get("uslup", []),
          lambda u: f"{u.get('konum','-')} — {u.get('gerekce','')}")

    with open(out_txt, 'w', encoding='utf-8') as fh:
        fh.write("\n".join(L))


# ─── ANA FONKSİYON ───

def analyze(docx_path, out_html, mode="3"):
    print(f"[RaporAnaliz] Belge analiz ediliyor: {os.path.basename(docx_path)}")

    full, defined, refs = _extract_structured(docx_path)
    print(f"  Metin: {len(full)} karakter | {len(defined)} tanımlı şekil/tablo | "
          f"{len(refs)} atıf")

    # ── Deterministik denetimler (her zaman çalışır, AI'dan bağımsız) ──
    det = _reference_findings(defined, refs) + _numeric_findings(full)
    if det:
        print(f"  [Kural] {len(det)} kesin tespit (hatalı atıf / tutarsız debi)")

    # ── Parçalı AI analizi ──
    chunks = _chunks(full)
    truncated = False
    coverage = ""
    print(f"  AI analizi: {len(chunks)} parça")

    results, t0 = [], time.time()
    for idx, ch in enumerate(chunks, 1):
        if ai_backend.is_stop_requested():
            print(f"    [Durduruldu] {idx-1}/{len(chunks)} parça işlendi, kullanıcı durdurdu.")
            break

        print(f"    [{idx}/{len(chunks)}] parça ({len(ch)} kr) analiz ediliyor...", flush=True)
        prompt = ("Aşağıdaki teknik rapor bölümünü analiz et ve istenen JSON formatında döndür:\n\n"
                  + ch)
        raw = ai_backend.generate(SYSTEM_PROMPT, prompt, max_tokens=16000)
        if not raw:
            if ai_backend._cfg.get("quota_exhausted"):
                print("    Gemini kotası tükendi; kalan parçalar işlenmedi.")
                break
            continue
        parsed = _parse_json(raw)
        if parsed:
            results.append(parsed)
        else:
            print("    · parça JSON çözümlenemedi, atlandı")
        if idx < len(chunks):
            el = time.time() - t0
            eta = el / idx * (len(chunks) - idx)
            print(f"      geçen {int(el)}s | kalan ~{int(eta)}s", flush=True)

    data = _merge(results)
    # Deterministik bulguları çelişkilere ekle (dedupe ederek)
    seen = {_dedupe_key("celiskiler", c) for c in data["celiskiler"]}
    for d in det:
        k = _dedupe_key("celiskiler", d)
        if k not in seen:
            seen.add(k)
            data["celiskiler"].append(d)

    if not results and not det:
        data["ozet"] = data.get("ozet") or "AI analizi alınamadı (kota/bağlantı). Lütfen tekrar deneyin."

    score = _score(data)
    _write_html(data, out_html, os.path.basename(docx_path), score, truncated, coverage)
    out_txt = out_html.replace("_analiz.html", "_analiz_ozet.txt")
    _write_txt(data, out_txt, os.path.basename(docx_path), score)

    # Birleştirilmiş veriyi sakla (AI'sız yeniden render / hata ayıklama için)
    try:
        with open(out_html.replace("_analiz.html", "_analiz_data.json"), "w",
                  encoding="utf-8") as jf:
            json.dump({"data": data, "skor": score}, jf, ensure_ascii=False, indent=2)
    except Exception:
        pass

    nc, ne, nf, nu = (len(data["celiskiler"]), len(data["eksikler"]),
                      len(data["fazlaliklar"]), len(data["uslup"]))
    print(f"  [RaporAnaliz] Skor {score}/100 | {nc} çelişki | {ne} eksik | "
          f"{nf} fazlalık | {nu} üslup")
    print(f"  [RaporAnaliz] HTML : {out_html}")
    print(f"  [RaporAnaliz] Özet : {out_txt}")
    return {"status": "ok", "output": out_html, "ozet_txt": out_txt, "skor": score,
            "celiskiler": nc, "eksikler": ne, "fazlaliklar": nf, "uslup": nu}


def run(docx_path, out_html, mode="3"):
    if not ai_backend._cfg.get("backend"):
        if not ai_backend.detect_backend(mode):
            print("[RaporAnaliz] AI backend bulunamadı!")
            return {"status": "no_backend"}
    return analyze(docx_path, out_html, mode)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Kullanım: python report_analyzer_agent.py <input.docx> <output.html>")
        sys.exit(1)
    ai_backend.detect_backend("1")
    run(sys.argv[1], sys.argv[2])
