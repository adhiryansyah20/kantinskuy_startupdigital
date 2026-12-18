# Kesesuaian MVP dengan Proposal, Pitch Deck, dan Dokumen Identifikasi

Acuan: Proposal UTS (Bab IV 4.2), Pitch Deck, dan Dokumen Identifikasi (F-01 s.d. F-14).

## Pemetaan kebutuhan fungsional

| Kode | Kebutuhan | Status di MVP | Bukti (endpoint / tes) |
|---|---|---|---|
| FR01 / F-01 | Registrasi dan login | **Diubah:** pelanggan memesan tanpa akun; login hanya penjual dan admin (akun dibuat admin) | `/api/auth/login`; `test_only_seller_and_admin_can_log_in...` |
| FR02 / F-02, F-03 | Katalog per kios; menu habis bertanda Habis; kios tutup tidak bisa dipesan | Ada | `/api/menu`, `/api/tenants`; `test_closed_stall...` |
| FR03 / F-04, F-05 | Keranjang, jam ambil wajib, kirim pesanan | Ada. Slot 15 menit, pesanan hari yang sama, satu kios per pesanan, nama pemesan wajib | `/api/orders`, `/api/tenants/{id}/slots`; `test_order_validation_rules_from_srs` |
| FR04 / F-06 | Terima/tolak, ubah status; penolakan tercatat | Ada (alasan penolakan opsional) | `PATCH /api/orders/{id}/status` |
| FR05 / F-07 | Status dan notifikasi Siap Diambil (target ≤ 1 menit) | Ada. Pelanggan: pembaruan tiap 10 detik + pemberitahuan di layar saat status berubah (hanya saat halaman terbuka). Penjual: notifikasi pesanan baru | `/api/my/orders`, `/api/notifications` |
| FR06 / F-09 | Penjual kelola menu dan buka/tutup kios | Ada | `/api/seller/*`; `test_seller_manages_own_menu` |
| FR07 / F-08 | Riwayat pesanan | Ada: pelanggan per perangkat/browser, penjual dan admin lengkap dengan riwayat status | tabel `kantinskuy_order_status_history` |
| FR08 / F-10 | Admin kelola akun penjual dan pantau pesanan | Ada, ditambah ringkasan dan aktif/nonaktif akun | `/api/admin/*` |
| FR09 / F-11 | Pembayaran digital | **Sebagian:** Tunai dan QRIS statis milik kios (penjual unggah gambar QRIS, konfirmasi bayar manual). Payment gateway otomatis belum ada | `PUT /api/seller/qris`; `test_qris_requires_kios_qris...` |
| F-12 s.d. F-14 | Ulasan, laporan penjualan, voucher | Belum ada (pengembangan lanjut sesuai dokumen) | - |

## Kebutuhan non-fungsional

| Aspek | Status |
|---|---|
| Keamanan penjual/admin: hash kata sandi, peran, CSRF | Ada. Ditambah pembatas login gagal (5 kali per 10 menit, di memori proses) |
| Pelanggan tanpa akun | Pesanan hanya terlihat oleh perangkat pemiliknya (ID acak 128 bit). Pembatas: 3 pesanan berjalan per perangkat, 60 pesanan per IP per 10 menit (bisa diatur di `.env`) |
| Pembayaran QRIS | Tidak ada verifikasi otomatis: penjual mengecek bukti bayar lalu menandai sudah dibayar. Gambar QRIS disimpan di database (maks. ±450 KB, dikecilkan di browser) |
| Data pribadi (UU PDP) | Dikumpulkan seminimal mungkin: nama dan HP (opsional) per pesanan, tanpa akun |
| HTTPS | Perlu saat deploy; set `HTTPS_ONLY=1` agar cookie sesi penjual/admin hanya lewat HTTPS |
| Kinerja (katalog ≤ 3 detik, uji 50 pengguna) | **Belum diuji** |
| Skalabilitas (5 kios, ±200 pesanan/hari) | **Belum diuji**; kapasitas slot membatasi beban per kios |
| Usability (≤ 5 langkah, uji 5-10 mahasiswa) | **Belum diuji**; alur: pilih kios, pilih menu, jam ambil + nama, kirim |
| Backup database berkala | **Belum ada** (salin berkas SQLite / jadwalkan dump) |
| PWA (dapat dipasang ke layar utama) | Ada: manifest, ikon, service worker untuk aset statis |

## Perbedaan yang perlu diputuskan dan diperbarui di dokumen

1. **Tanpa akun pelanggan (perubahan terbesar).** Dokumen menulis FR01 "mahasiswa registrasi dan login", ERD punya tabel
   `pengguna` untuk mahasiswa, dan prototipe 34 layar memuat layar akun mahasiswa. Revisi: FR01 hanya untuk penjual dan admin;
   tabel `pesanan` menyimpan `nama_pemesan`, `no_hp` (opsional), dan `device_id` sebagai pengganti `mahasiswa_id`;
   riwayat pesanan pelanggan bergantung pada browser yang sama. Konsekuensi: pelanggan tidak mendapat notifikasi saat browser
   ditutup, dan pesanan iseng lebih mudah dibuat sehingga perlu pembatas (sudah ada) dan pantauan penjual.
2. **Stack:** proposal (Bab IV 4.4, Bab VI) menulis Laravel + MySQL + Blade/Livewire, sedangkan MVP ini FastAPI + SQLite
   + HTML/JS biasa. Sesuaikan teks proposal/pitch deck, atau port ke Laravel. MySQL dapat dipakai lewat `DATABASE_URL`
   (belum diuji).
3. **Status tambahan** yang tidak tercantum di dokumen: *Tidak Diambil* (untuk metrik pilot "pesanan tidak diambil ≤ 10%")
   dan pembatalan oleh pemesan (ada tombol Batalkan di prototipe, hanya saat Menunggu Konfirmasi).
4. **Aturan slot** adalah asumsi teknis: slot 15 menit pukul 07.00-17.00 WIB (bisa diubah di `.env`), dapat dipesan bila sisa
   waktu sampai akhir slot ≥ estimasi waktu siap kios; kapasitas bawaan 10 pesanan per slot (strategi S-T "batasi pesanan per jam ambil").
5. **Data contoh** diselaraskan dengan mockup: 3 kios pilot (Warung Bu Sari, Mie Ayam Pak Joko, Kedai Kopi Aren), dengan
   menu yang sama (mis. Es Teh Manis) di beberapa kios dengan harga berbeda.
6. **Peran Dosen dan akun mahasiswa dihapus** dari MVP karena pelanggan tidak login.

## Yang masih kurang untuk pilot sungguhan

- Reset kata sandi penjual; wawancara penjual dan uji pengguna (dokumen menandainya belum selesai).
- Foto menu, jam operasional per kios, pengingat bila pesanan tidak diambil, notifikasi saat browser pelanggan tertutup
  (butuh push notification atau WhatsApp).
- Pembatas login/pesanan hanya berlaku per proses server; backup, pemantauan, dan deployment HTTPS belum disiapkan.
