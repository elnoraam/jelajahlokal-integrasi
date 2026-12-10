# Penggunaan Layanan Integrasi di Aplikasi JelajahLokal

## Layar yang memakai API

Panel **Donor darah di sekitar** pada layar **Detail Destinasi** memanggil
`GET /api/nearby/{destination_id}`. ID diambil dari destinasi yang sedang
dibuka. Layanan integrasi mencari jadwal donor DonorKita dalam radius 3 km
dari koordinat destinasi tersebut.

Aplikasi memanggil endpoint ini melalui `ApiService.nearby()` saat detail
dibuka atau saat pengguna menekan **Perbarui jadwal donor**. Alamat layanan
diatur melalui `EXPO_PUBLIC_INTEGRATION_API_URL` dan diakhiri dengan `/api`.
API key DonorKita disimpan di server integrasi.

## Bentuk respons yang digunakan

Contoh respons `GET /api/nearby/3` ketika ada satu kegiatan donor.

```json
{
  "data": [
    {
      "id": "evt_1",
      "name": "Donor Darah",
      "address": "Lokasi contoh",
      "opens_at": "2026-12-12T02:00:00Z",
      "closes_at": "2026-12-12T08:00:00Z",
      "slots_free": 10,
      "distance_m": 1200
    }
  ],
  "meta": {
    "source": "mock",
    "stale": false,
    "updated_at": "2026-12-12T01:00:00Z",
    "total": 1
  }
}
```

Aplikasi menggunakan `id` sebagai identitas item dan `name` sebagai judul
kegiatan. Alamat, waktu mulai dan selesai, slot tersedia, serta jarak
ditampilkan jika datanya tersedia. Waktu ditampilkan dalam WIB dan jarak
dikonversi dari meter ke kilometer.

## Penanganan respons dan gangguan

| Kondisi | Tampilan di aplikasi |
| --- | --- |
| Permintaan sedang berjalan | Panel menampilkan indikator memuat. |
| `data` berupa daftar kosong | Panel menampilkan pesan bahwa belum ada jadwal donor di sekitar destinasi. |
| `meta.source` bernilai `mock` | Panel memberi penanda bahwa jadwal berasal dari data simulasi. |
| `meta.stale` bernilai `true` | Panel menampilkan jadwal terakhir dengan penanda data lama. |
| Permintaan gagal tanpa cache yang bisa dipakai | Panel menampilkan pesan gagal dan tombol **Coba lagi**. Bagian lain pada Detail Destinasi tetap dapat digunakan. |

Jika layanan integrasi gagal dihubungi setelah sebelumnya berhasil,
aplikasi dapat memakai cache lokal yang masih berlaku dan menandainya
sebagai data lama.