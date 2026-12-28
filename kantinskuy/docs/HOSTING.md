# Hosting KantinSkuy (Render + Neon)

Aplikasi ini server Python (FastAPI), jadi tidak bisa di Netlify. Cara yang dipakai: **Render** (menjalankan aplikasi,
gratis) dan **Neon** (database Postgres, gratis) agar data tidak hilang saat server restart.

## 1. Database di Neon
1. Daftar di https://neon.tech lalu buat project baru. Pilih region Singapura bila ada.
2. Salin **connection string** (awalan `postgresql://...`). Simpan, dipakai di langkah 2.

## 2. Aplikasi di Render
1. Daftar di https://render.com, klik **New > Web Service**, hubungkan repo GitHub, pilih cabang `main`.
2. Isi:

| Kolom | Isi |
|---|---|
| Root Directory | `kantinskuy/backend` |
| Runtime | Python 3 |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"` |
| Instance Type | Free |
| Health Check Path | `/health` |

3. Di **Environment** tambahkan:

| Key | Isi |
|---|---|
| `DATABASE_URL` | connection string dari Neon |
| `SECRET_KEY` | teks acak panjang |
| `ADMIN_PASSWORD` | sandi admin yang kuat |
| `HTTPS_ONLY` | `1` |
| `SLOT_OPEN_HOUR` | `7` |
| `SLOT_CLOSE_HOUR` | `17` |
| `SEED_DEMO_DATA` | `1` untuk demo (kios dan akun contoh), `0` untuk pemakaian sungguhan |

4. Klik **Create Web Service**. Setelah selesai, aplikasi terbuka di `https://nama-layanan.onrender.com`.

`--forwarded-allow-ips="*"` wajib: tanpa itu semua pengunjung terbaca satu IP, sehingga batas pesanan dan login gagal berlaku bersama.

## Catatan
- Paket gratis Render tidur setelah 15 menit tanpa trafik; buka pertama setelahnya butuh sekitar 1 menit. Data aman di Neon.
- Setiap `git push` ke cabang yang terhubung otomatis men-deploy ulang.
- Akun demo (mis. `penjual123`) tertulis di README. Untuk pemakaian sungguhan isi `SEED_DEMO_DATA=0`, lalu buat penjual lewat menu admin.
- Menjalankan tes di Postgres: `TEST_DATABASE_URL=postgresql://user:pass@localhost/db python -m pytest backend/tests`.
