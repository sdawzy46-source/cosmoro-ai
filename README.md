# COSMORA AI

FastAPI + Groq tabanlı, mobil uyumlu AI sohbet sitesi.

## Yerelde çalıştırma
1. Python 3.10+ kur.
2. `pip install -r requirements.txt`
3. Ortam değişkeni olarak `GROQ_API_KEY` tanımla.
4. `uvicorn server:app --reload` çalıştır.
5. Tarayıcıda `http://127.0.0.1:8000` aç.

## Render'a yayınlama
1. Projeyi GitHub deposuna yükle.
2. Render'da **New > Blueprint** seçip depoyu bağla.
3. Render Environment bölümünde `GROQ_API_KEY` değerini ekle.
4. Deploy et.

API anahtarını HTML, GitHub veya sohbete koyma. Sadece Render'ın gizli Environment Variables alanına ekle.

## Ücretsiz kullanım notu
Groq ve hosting sağlayıcılarının ücretsiz katmanları kota, hız sınırı ve uykuya geçme koşulları içerebilir. Bu proje sınırsız ücretsiz kullanım garantisi vermez. Ortak API anahtarı kullanıldığından IP başına hız limiti açıktır; daha güçlü koruma ve gerçek kullanıcı hesapları için ek kimlik doğrulama gerekir.

## Şu anki özellik durumu
- Groq üzerinden sohbet: hazır.
- Sohbet geçmişi: SQLite ile sunucuda saklanır.
- PDF/TXT metin çıkarma: hazır; çıkarılan metni sohbete ekleyerek kullan.
- Tarayıcı ses tanıma ve sesli okuma: destekleyen cihaz/tarayıcılarda.
- Görsel üretimi: ayrı bir sağlayıcı endpoint'i ve anahtarı gerektirir; sağlayıcıya göre istek biçimi uyarlanmalıdır.
- Üyelik/şifre sistemi, çok kullanıcılı özel sohbet gizliliği ve yönetici paneli: bu ilk sürümde yoktur. Şu an sohbetler ortak veritabanında tutulur; gerçek kullanıcılara açmadan önce hesap/erişim sistemi eklenmelidir.
