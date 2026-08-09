"""
Celiski Kontrol Ajani (contradiction_checker_agent.py)
Word belgesinin tümünü okuyup çelişkili ifadeleri tespit eder.
Sonuçlar output/celiskiler.txt dosyasına yazılır.
"""
import sys
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception: pass

import os
import re
from docx import Document
from . import ai_backend

# src/ dizinini sys.path'e ekle (main.py üzerinden zaten ekli olur; doğrudan
# `python contradiction_checker_agent.py` ile çalıştırıldığında da core/ paketine erişim için gerekli)
_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)
from ..core.textutil import split_into_chunks

SYSTEM_PROMPT = """Sen bir teknik rapor editörüsün. Verilen raporu bütünüyle okuyup iç tutarsızlıkları ve çelişkileri tespit et.

KONTROL ET:
1. Sayısal Tutarsızlıklar: Farklı bölümlerde aynı büyüklük (debi, uzunluk, alan vb.) farklı verilmiş mi?
2. Mantık Çelişkisi: Bir bölümde "yapı gerekmez" deniyorken başka bölümde "yapı önerilir" gibi çelişkiler
3. Tekrarlayan/Çelişkili Bulgular: Aynı konu iki bölümde farklı sonuçla verilmiş mi?
4. Eksik Atıflar: Bir bölümde "Bölüm X'e bakınız" denilmiş ama o bölüm yok mu?
5. Zaman Tutarsızlığı: "Yapılacaktır" ile "Yapılmıştır" çelişkisi gibi

ÇIKTI KURALLARI:
- SADECE aşağıdaki formatı kullan, başka açıklama yazma.
- Her çelişki için şu yapıyı kullan (N sıra numarası):

ÇELIŞKI [N]:
Tür: [Sayısal / Mantık / Tekrarlayan / Eksik Atıf / Zaman / Diğer]
Konum: [İlgili bölüm veya paragraf]
Açıklama: [Çelişkinin net açıklaması]
Öneri: [Nasıl düzeltilebilir]

Çelişki bulunamazsa sadece şunu yaz:
RAPORDA BELİRGİN BİR ÇELİŞKİ TESPİT EDİLEMEDİ."""

# LWA'nın yerel bağlamı için belge başlık sınırlarında parçalanır; ilk/orta/son
# kırpması yapılmaz ve belgenin tamamı sırayla taranır.
MAX_CHUNK = 20000  # backward-compatible exported local default
MIN_RESPONSE_LEN = 100  # Çok kısa yanıt → yeniden dene


def extract_full_text(docx_path):
    """Belgenin tüm metnini bölüm başlıkları ile birlikte çıkarır."""
    doc = Document(docx_path)
    parts = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style = para.style.name if para.style else ""
        if "Heading" in style:
            parts.append(f"\n=== {text} ===\n")
        else:
            parts.append(text)

    # Tablolar
    for table in doc.tables:
        for row in table.rows:
            row_texts = []
            for cell in row.cells:
                ct = " | ".join(p.text.strip() for p in cell.paragraphs if p.text.strip())
                if ct:
                    row_texts.append(ct)
            if row_texts:
                parts.append("[ " + " || ".join(row_texts) + " ]")

    return "\n".join(parts)


def _trim_to_complete_entry(text):
    """
    AI yanıtı yarıda kesilebilir. Son tam ÇELIŞKI bloğuna kadar kes.
    Tam olmayan son blok atılır, sonuna not eklenir.
    """
    import re
    # Her çelişki bloğu "ÇELIŞKI" ile başlar
    blocks = re.split(r'(?=\bÇELI[ŞS]K[İI]\s*\[)', text, flags=re.IGNORECASE)
    if len(blocks) <= 1:
        # Çelişki formatı yok (belki "BELİRGİN BİR ÇELİŞKİ YOK" gibi)
        last_line = text.rstrip().rsplit('\n', 1)[-1].strip()
        if last_line and last_line[-1] not in '.!?"':
            return text + "\n[Not: Yanıt burada kesildi]"
        return text

    # Her bloğun 'Öneri:' ile bitip bitmediğini kontrol et
    complete = []
    for block in blocks:
        stripped = block.strip()
        if not stripped:
            continue
        # "ÇELIŞKI [N]:" bloğu 4 alan içermeli: Tür, Konum, Açıklama, Öneri
        if re.search(r'\bÖneri\s*:', stripped, re.IGNORECASE):
            complete.append(stripped)
        elif not re.search(r'\bÇELI[ŞS]K[İI]\s*\[', stripped, re.IGNORECASE):
            # Preamble ya da final note
            complete.insert(0, stripped)

    if not complete:
        return text

    result = "\n\n".join(complete)
    # Son tam bloktan sonra daha fazlası kesilenler için not
    if len(blocks) > len(complete) + 1:
        result += f"\n\n[Not: {len(blocks) - len(complete) - 1} çelişki yanıt kesildiği için gösterilemiyor]"
    return result


def check_contradictions(full_text, output_txt_path):
    """
    AI ile tüm belgeyi çelişki açısından kontrol eder.

    Belgenin TAMAMI taranır — eskiden 12.000 karakteri aşan belgelerde yalnızca
    ilk+orta+son kırpması gönderiliyordu (tipik bir DSİ raporunun ~%35'i sessizce
    atlanıyordu). Artık MAX_CHUNK'ı aşan belgeler başlık sınırlarında parçalanır
    (split_into_chunks) ve HER parça AI'ya gönderilir; hiçbir bölüm atlanmaz.
    """
    chunks = split_into_chunks(full_text, ai_backend.chunk_chars("contradictions"))
    multi_chunk = len(chunks) > 1

    all_results = []

    for chunk_idx, chunk in enumerate(chunks):
        if ai_backend.is_stop_requested():
            all_results.append(f"[Not: kullanıcı durdurdu — {len(chunks) - chunk_idx} parça analiz edilmedi]")
            break

        user_prompt = f"Aşağıdaki teknik raporu çelişkiler açısından incele:\n\n{chunk}"

        print(f"  [ÇelişkiKontrol] Parça {chunk_idx+1}/{len(chunks)} AI'ya gönderiliyor "
              f"({len(chunk)} karakter)...")
        result = None
        for attempt in range(2):  # max 2 deneme
            result = ai_backend.generate(
                system_prompt=SYSTEM_PROMPT,
                user_prompt=user_prompt,
                max_tokens=4000,
                task="big",
            )
            if result and len(result.strip()) >= MIN_RESPONSE_LEN:
                break
            if attempt == 0:
                print(f"  [ÇelişkiKontrol] Yanit cok kisa ({len(result) if result else 0} kar), yeniden deneniyor...")

        # Ön ek temizle ("İşte rapordaki...", "Aşağıda..." gibi)
        if result:
            result = re.sub(
                r'^(i[şs]te\s+|a[şs]a[ğg][ıi]da\s+|here\s+is\s+|below\s+)[^\n]*\n',
                '', result.strip(), flags=re.IGNORECASE
            ).strip()

        if result and len(result.strip()) >= MIN_RESPONSE_LEN:
            result = _trim_to_complete_entry(result.strip())
            all_results.append(result)
        else:
            all_results.append(f"[HATA: Parça {chunk_idx+1} analiz edilemedi]")

    final_text = "\n\n".join(all_results)
    if multi_chunk:
        final_text += (
            f"\n\n[Not: Rapor {len(chunks)} parçaya bölünerek AI'ya gönderildi; "
            f"belgenin TAMAMI tarandı. Yalnızca çok uzak bölümler arasındaki "
            f"(farklı parçalara düşen) çelişkiler kaçırılmış olabilir.]"
        )

    os.makedirs(os.path.dirname(output_txt_path), exist_ok=True)
    with open(output_txt_path, 'w', encoding='utf-8') as f:
        f.write("RAPOR ÇELİŞKİ ANALİZİ\n")
        f.write("=" * 60 + "\n\n")
        f.write(final_text)
        f.write("\n")

    print(f"  [ÇelişkiKontrol] Kaydedildi: {output_txt_path}")
    return final_text


def run(docx_path, output_txt_path, mode="3"):
    print(f"[ÇelişkiKontrol] Belge analiz ediliyor: {os.path.basename(docx_path)}")

    if not ai_backend._cfg["backend"]:
        if not ai_backend.detect_backend(mode):
            print("[ÇelişkiKontrol] AI backend bulunamadi!")
            return {"status": "no_backend"}

    full_text = extract_full_text(docx_path)
    print(f"  Toplam metin: {len(full_text)} karakter")

    result = check_contradictions(full_text, output_txt_path)
    return {"status": "ok", "output": output_txt_path, "result": result}


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("Kullanim: python contradiction_checker_agent.py <input.docx> <output_dir>")
        sys.exit(1)
    ai_backend.detect_backend("3")
    out = os.path.join(sys.argv[2], "celiskiler.txt")
    run(sys.argv[1], out)
