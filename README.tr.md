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
