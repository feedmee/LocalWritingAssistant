"""
Metin Yardımcıları (textutil.py)
Birden fazla ajan tarafından paylaşılan, ajan-bağımsız metin işleme fonksiyonları.

split_into_chunks: uzun belge metnini AI'ya gönderilebilir parçalara böler.
Aslen report_analyzer_agent.py içindeydi (_chunks); contradiction_checker_agent.py
de aynı mantığa ihtiyaç duyduğu için buraya taşındı — kopya mantık kalmasın.
"""
import re


def split_into_chunks(full, chunk_chars=35000):
    """
    Metni başlık sınırlarında (\\n=== Başlık ===) ~chunk_chars'lık parçalara böler.
    Tek bir bölüm chunk_chars'ı aşıyorsa (örn. başlıksız büyük tablo kuyruğu)
    sert bölme ile parçalanır; böylece hiçbir parça aşırı büyümez.

    Böylece hiçbir bölüm sessizce atlanmaz — yalnızca AI'ya gönderilecek
    parça sayısı büyür (çağıran taraf isterse azami parça sayısını sınırlayabilir).
    """
    secs = re.split(r'(?=\n=== )', full)
    pieces = []
    for s in secs:
        if len(s) > chunk_chars:
            for i in range(0, len(s), chunk_chars):
                pieces.append(s[i:i + chunk_chars])
        else:
            pieces.append(s)
    chunks, cur = [], ""
    for s in pieces:
        if cur and len(cur) + len(s) > chunk_chars:
            chunks.append(cur)
            cur = s
        else:
            cur += s
    if cur.strip():
        chunks.append(cur)
    return chunks or [full]
