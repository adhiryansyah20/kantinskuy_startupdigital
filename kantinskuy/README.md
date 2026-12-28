# KantinSkuy

Aplikasi web (responsif/PWA) pre-order makanan kantin kampus dengan pengambilan mandiri:
**pesan dulu, ambil saat siap**. **Pelanggan (mahasiswa/dosen/umum) memesan langsung tanpa akun.**
Hanya **penjual** dan **admin** yang masuk (login). Backend FastAPI, database SQLite,
tampilan HTML/CSS/JS yang dilayani backend yang sama.

## Menjalankan (Windows PowerShell / VS Code Terminal)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env      # lalu ubah SECRET_KEY dan ADMIN_PASSWORD
uvicorn app.main:app --reload --port 8000
```

- `http://localhost:8000/` : halaman pelanggan (tanpa login)
- `http://localhost:8000/login` : masuk penjual/admin
- `/docs` : dokumentasi API, `/health` : status

**Penting:** jika folder berisi `db.sqlite3` versi lama, hapus dulu. Aplikasi akan menolak
database lama yang masih mewajibkan akun pelanggan, dan data contoh baru dibuat otomatis.

**Demo di luar jam kantin:** slot jam ambil hanya dibuka 07.00-17.00 WIB. Untuk demo malam hari,
isi di `.env`: `SLOT_OPEN_HOUR=0` dan `SLOT_CLOSE_HOUR=24`.

### Akun demo (dibuat otomatis bila `SEED_DEMO_DATA=1`)

| Peran | Email | Kata sandi |
|---|---|---|
| Admin | `admin@kantinskuy.local` | nilai `ADMIN_PASSWORD` (bawaan `admin12345`) |
| Penjual | `busari@kantinskuy.local` (Warung Bu Sari), `pakjoko@kantinskuy.local` (Mie Ayam Pak Joko), `kopiaren@kantinskuy.local` (Kedai Kopi Aren) | `penjual123` |

Pelanggan tidak punya akun: cukup buka halaman utama.

## Alur sesuai proposal

1. Pelanggan membuka halaman utama, **memilih kios**, lalu melihat menu, harga, dan stok kios itu
   (menu **Habis** tetap tampil, kios **Tutup** tidak bisa dipesan). Menu yang sama boleh dijual di banyak kios
   dengan harga masing-masing.
2. Memilih menu dari satu kios, lalu mengisi **nama** (HP opsional), **jam ambil** (slot 15 menit, ada batas kapasitas), dan catatan.
3. Penjual menerima/menolak, lalu mengubah status: Menunggu Konfirmasi -> Diproses -> Siap Diambil -> Selesai
   (atau Ditolak, Dibatalkan oleh pemesan, Tidak Diambil). Setiap perubahan tercatat di riwayat status.
4. Pelanggan memantau di menu **Pesanan saya** (diperbarui tiap 10 detik, muncul pemberitahuan saat status berubah).
   Pesanan dikenali lewat ID acak yang disimpan di browser; menghapus data situs berarti daftar pesanan hilang.
   Pembayaran: **Tunai** di kantin, atau **QRIS** (penjual mengunggah gambar QRIS kiosnya di menu Jadwal pickup;
   pelanggan scan, lalu penjual menandai sudah dibayar secara manual, tanpa payment gateway).
5. Penjual mengelola menu (tambah, ubah, hapus, Tersedia/Habis), buka/tutup kios, estimasi waktu siap, dan kapasitas slot.
6. Admin membuat akun penjual (profil kios otomatis), mengaktifkan/menonaktifkan akun, dan memantau pesanan.

Pencegahan pesanan iseng (karena tanpa akun): wajib nama, maksimal 3 pesanan berjalan per perangkat,
batas pesanan per IP, dan slot berkapasitas. Pemetaan kebutuhan dan perbedaan dengan dokumen ada di
`docs/KESESUAIAN_DOKUMEN.md`.

## API utama

Metode yang mengubah data oleh penjual/admin memerlukan header `X-CSRF-Token` (dari respons login).
Pelanggan memakai header `X-Device-Id` (ID acak 16-64 karakter yang dibuat browser).

- Publik: `GET /api/tenants`, `GET /api/menu`, `GET /api/tenants/{id}/slots`
- Pelanggan: `POST /api/orders` (metode `Tunai` atau `QRIS`), `GET /api/my/orders`, `POST /api/orders/{id}/cancel`, `GET /api/tenants/{id}/qris`
- Auth penjual/admin: `POST /api/auth/login`, `/logout`, `GET /api/auth/me`
- Penjual: `GET /api/orders`, `PATCH /api/orders/{id}/status`, `PATCH /api/orders/{id}/payment`, `GET /api/notifications`,
  `GET/PATCH /api/seller/tenant`, `PUT/DELETE /api/seller/qris`, `GET /api/seller/slots`, `GET/POST /api/seller/menus`, `PATCH/DELETE /api/seller/menus/{id}`
- Admin: `GET /api/admin/summary`, `GET/POST /api/admin/accounts`, `PATCH /api/admin/accounts/{id}`

## Pengaturan akun penjual dan tombol Kembali

- Penjual membuka **Pengaturan akun** (menu kiri, atau klik nama akun di kanan atas) untuk mengunggah **foto kios** (profil bulat di daftar kios pelanggan) dan **QRIS**. Jadwal pickup kini hanya berisi estimasi waktu siap, kapasitas, dan pemakaian slot.
- Setiap halaman (kecuali halaman awal) punya tombol **Kembali**. Tombol back browser/HP memakai riwayat yang sama.
- API: `GET /api/tenants/{id}/photo` (publik), `PUT/DELETE /api/seller/photo`.

## Pengujian

```powershell
python -m pip install -r backend\requirements-dev.txt
python -m pytest backend\tests
```

Folder `app/` (Flask), `config/`, `kantin/` (Django), dan `tests/` di root adalah sisa percobaan awal yang
tidak dipakai backend ini (kecuali `app/static/` yang dilayani FastAPI). Aman dihapus setelah tim sepakat.
