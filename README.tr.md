# LWA — Yerel Yazım Asistanı

LWA, Windows üzerinde çalışan, gizlilik odaklı yerel bir yazım asistanıdır.
Dikte, seçili metin düzeltme, görsel/ses ekli Chat ve DOCX rapor inceleme
özelliklerini tek PyQt6 uygulamasında ve tek yerel llama.cpp sunucusunda birleştirir.

## Öne çıkanlar

- Yerel Whisper ile Dikte ve yerel metin temizleme.
- Modifier güvenli seçili metin analizi ve düzeltme.
- Her zaman açık yerel görsel ve ses ekleriyle yazılı veya sesli Chat.
- DOCX düzeltme, çelişki kontrolü, diff çıktısı ve salt-okunur analiz yapan
  Rapor Düzeltici.
- Chat, Typing Assistant ve yerel rapor işlemleri için tek Gemma/llama.cpp
  sunucusu ve FIFO istek kuyruğu.
- Telemetri yoktur; kullanıcı metni, clipboard, kayıt, prompt ve rapor içeriği
  açıkça kaydedilmediği sürece bellekte işlenir.

Rapor Düzeltici'nin `Online` ve `Auto` modları belgelenmiş tek bulut istisnasıdır.
Yapılandırıldığında rapor içeriği Google Gemini'ye gönderilebilir. Normal LWA
çalışması yereldir.

## Dil seçimi

LWA ilk açılışta Türkçe gelir. Ayarlar → Dikte → Arayüz dili bölümünden Türkçe
veya İngilizce'yi seçebilirsiniz; seçim sonraki açılış için kaydedilir.

## Rapor Düzeltici

Entegre Rapor Düzeltici birden fazla DOCX dosyasını kabul eder ve kaynak
belgeleri değiştirmez. Düzeltilmiş belge ile HTML/metin diff raporu oluşturabilir,
çelişkileri denetleyebilir, iki işlemi birlikte çalıştırabilir veya salt-okunur
analiz raporu üretebilir. Çapraz başvuru dönüşümü açıkça seçilen isteğe bağlı
bir adımdır. Yerel rapor işlemleri Chat ve Yazım Yardımcısı ile aynı tek
LWA Gemma/llama.cpp sunucusunu ve FIFO kuyruğunu paylaşır.

`Online` ve `Auto` açıkça seçilen Rapor Düzeltici modlarıdır. Seçilip
yapılandırıldığında rapor içeriği Google Gemini'ye gönderilebilir; bu anahtar
başka bir LWA özelliği tarafından kullanılmaz. Entegre kod MIT lisanslı
[feedmee/report-corrector](https://github.com/feedmee/report-corrector)
projesinden uyarlanmıştır; atıf ve lisans için [NOTICE.md](NOTICE.md)'ye bakın.

## Kurulum

GitHub release içindeki `LWA-Windows-1.0.0-Setup.exe` dosyasını indirin,
yanındaki SHA256 dosyasıyla doğrulayın ve kullanıcı bazlı kurulumu çalıştırın.
Installer şu anda imzasızdır; checksum doğrulamasından sonra SmartScreen
uyarısını kabul etmeniz gerekebilir.

Geliştirme komutları için [İngilizce README](README.md) içindeki test, build ve
kurulum bölümüne bakın. Lisans ve katkı kuralları da aynı belgede bağlantılıdır.

## Kısayollar

| İşlem | Varsayılan kısayol |
| --- | --- |
| Dikte | `Ctrl+Shift+D` |
| Yazılı Chat | `Ctrl+Alt+C` |
| Sesli Chat | `Ctrl+Alt+A` |
| Seçili metni analiz et | `Ctrl+Alt+Space` |
| Öneriyi uygula | `Ctrl+Alt+Enter` |
| Öneriyi kapat | `Ctrl+Alt+Backspace` |

## Lisans

LWA [GPL-3.0-only](LICENSE) lisanslıdır. Dikte, GPL lisanslı
[Dikte](https://github.com/yusufipk/dikte) projesinden uyarlanmıştır. Rapor
Düzeltici, MIT lisanslı
[feedmee/report-corrector](https://github.com/feedmee/report-corrector)
kodundan uyarlanmıştır. Ayrıntılar için [NOTICE.md](NOTICE.md) ve
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) dosyalarına bakın.

Telif © 2026 Mustafa Yılmaz.
