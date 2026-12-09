JELAJAHLOKAL - LAYANAN INTEGRASI (Tugas 3)
Kelompok chitato mi goreng: Firanti Naulia Fasya (18224119) dan Rachel Elnora Mannuelle S (18224125)
Tugas Besar II3160 TST x II3140 PWAM

1. APA INI
Layanan baru yang menggabungkan tiga layanan:
  - JelajahLokal (kami)  : detail destinasi wisata, https://chitatomigoreng.stei.site/api
  - KotaSiaga (Smart City): status risiko wilayah, cuaca, dan rute aman, https://2bintang1hati.stei.site/api
  - DonorKita (Health)    : kegiatan donor darah, https://donorkita.stei.site/api
Hasilnya satu "ringkasan perjalanan" untuk sebuah destinasi: seberapa aman dan cuacanya sekarang,
rute teraman dari posisi pengguna, dan kegiatan donor darah di sekitar destinasi.
Layanan ini TIDAK berjalan di STB (sesuai aturan tugas). Aplikasi mobile memanggil layanan ini,
bukan KotaSiaga atau DonorKita langsung, sehingga API key kelompok lain hanya ada di sisi server.

2. ENDPOINT (prefix /api)
  GET /api/health
  GET /api/trip-brief/{destination_id}?from_lat=&from_lon=&radius_m=3000
      destination_id = id dari JelajahLokal. from_lat dan from_lon opsional (harus berpasangan);
      bila diisi, bagian safe_route ikut dihitung. radius_m 100 sampai 10000.
  GET /api/donation-events?lat=&lon=&radius_m=3000
  GET /api/nearby/{destination_id}
      kegiatan donor dalam radius 3 km dari koordinat destinasi; kontrak yang dipakai aplikasi mobile:
      {"data": [kegiatan], "meta": {source, stale, updated_at, total}}. Juga tersedia GET /health.
Dokumentasi interaktif: /docs (Swagger) saat layanan berjalan.

Bentuk respons: {"data": {...}, "meta": {"updated_at", "source": "live|mock", "stale"}}.
Error: {"error": {"code", "message", "request_id"}} dengan kode validation_error (422),
not_found (404), upstream_unavailable (503).

Isi data trip-brief:
  destination      : id, name, category, description, lat, lon, hidden_gem, rating_avg, review_count
  city             : {available, stale, source, data: {risk_level safe|caution|danger, cell_id, weather,
                      active_reports, disaster_signals}}                       (KotaSiaga /status)
  safe_route       : {available, stale, source, data: {recommended_id, distance_m, duration_s,
                      max_risk_level, reasons, geometry, alternatives_count}}   (KotaSiaga /routes/safe)
  donation_events  : {available, stale, source, data: [kegiatan], total}        (DonorKita /donation-events)

3. CARA MENJALANKAN
  python -m venv .venv
  .venv\Scripts\activate              (Windows)   atau   source .venv/bin/activate
  python -m pip install -r requirements.txt
  copy .env.example .env              lalu isi KOTASIAGA_API_KEY dan DONORKITA_API_KEY
  python -m uvicorn app.main:app --env-file .env --port 9000
Cek: http://localhost:9000/api/health dan http://localhost:9000/docs
Contoh:
  curl "http://localhost:9000/api/trip-brief/3?from_lat=-6.9&from_lon=107.6"

Variabel .env (lihat .env.example): CORE_API_URL, KOTASIAGA_API_URL, KOTASIAGA_API_KEY,
DONORKITA_API_URL, DONORKITA_API_KEY, DONORKITA_MOCK, HTTP_TIMEOUT_SECONDS, CACHE_TTL_SECONDS.
.env tidak pernah di-commit.

4. KETAHANAN (API kelompok lain mati, aplikasi tetap jalan)
  - Timeout tiap panggilan (bawaan 8 detik) dan cache (bawaan 120 detik).
  - Bila satu sumber gagal, bagian itu tampil available=false dengan pesan jelas; bagian lain tetap terisi.
  - Bila sumber gagal tetapi ada salinan sebelumnya, salinan itu dipakai dan ditandai stale=true.
  - Bila core JelajahLokal sendiri tidak terjangkau dan tidak ada salinan: HTTP 503 dengan pesan jelas.
  - DONORKITA_MOCK=true memakai data contoh (meta.source=mock) selama hostname DonorKita belum aktif.

5. KESEPAKATAN INTEGRASI (tertulis)
  KotaSiaga
    Kami memakai : GET /status, POST /routes/safe (juga GET /weather dan GET /risk dari core kami)
    Autentikasi  : header X-API-Key (key milik JelajahLokal, disimpan di .env server)
    Format       : {data, meta}; risk_level safe|caution|danger; waktu ISO 8601 UTC; lat/lon WGS84
    Batas        : 10 permintaan/detik per IP (gateway); 429 dengan Retry-After
    Catatan      : area layanan Bandung Raya (lat -7.10..-6.75, lon 107.45..107.80); di luar itu 422
    KotaSiaga memakai dari kami: GET /feed/destinations (X-API-Key), untuk /monitor-points mereka.
  DonorKita
    Kami memakai : GET /donation-events?lat&lon&radius_m
    Autentikasi  : header X-API-Key (key milik JelajahLokal untuk DonorKita, dikirim dari server saja)
    Format       : {data, meta}; id string; lat/lon; waktu ISO 8601 UTC; jarak dalam meter
    Batas        : 10 permintaan/detik per IP; 429 dengan Retry-After
    DonorKita memakai dari kami: GET https://chitatomigoreng.stei.site/api/feed/destinations (X-API-Key).
  JelajahLokal
    Menyediakan  : GET /feed/destinations, dokumentasi di /api/docs dan README.pdf.

6. BUKTI PANGGILAN ANTAR-KELOMPOK
Setiap panggilan keluar dicatat satu baris di log layanan ini:
  xcall service=kotasiaga path=/2bintang1hati.stei.site/api/status status=200 ms=412
Ambil dari terminal tempat uvicorn berjalan (atau simpan: python -m uvicorn ... > integrasi.log 2>&1).
Di sisi JelajahLokal (core di STB): docker compose logs core | grep xcall
Screenshot log dan respons trip-brief ditunjukkan di video.

7. PENGUJIAN
  python -m pytest -q        (13 pengujian: tiga sumber digabung, rute opsional, validasi parameter,
                              404, satu sumber mati, salinan stale, core mati 503, mode mock, format tidak dikenal)
Pengujian memakai sumber tiruan, sehingga tidak butuh jaringan atau key.

8. BATASAN
  - Cache di memori, hilang saat layanan restart.
  - Data DonorKita saat ini mock di sisi mereka sampai mereka beralih ke data live.
  - Rute aman hanya valid di area layanan KotaSiaga.
