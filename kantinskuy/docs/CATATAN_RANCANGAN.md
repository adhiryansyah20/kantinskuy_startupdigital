# Catatan Rancangan Database KantinSkuy

## ERD

```mermaid
erDiagram
    users ||--o| tenants : "memiliki (role=penjual)"
    users ||--o{ orders : "memesan (mahasiswa)"
    users ||--o{ notifications : menerima
    users ||--o{ password_reset_tokens : punya
    tenants ||--o{ menus : menjual
    tenants ||--o{ pickup_slots : membuka
    tenants ||--o{ orders : menerima
    categories ||--o{ menus : mengelompokkan
    pickup_slots ||--o{ orders : dipilih
    orders ||--|{ order_items : berisi
    menus ||--o{ order_items : dipesan
    orders ||--|{ order_status_history : mencatat
    orders ||--o{ notifications : memicu
    orders ||--o{ payments : dibayar
```

## Pemetaan SRS 3.5 -> tabel

| Entitas SRS | Tabel | Catatan |
|---|---|---|
| Pengguna | `users` | `role` = mahasiswa / penjual / admin; `is_active` untuk FR-34/35; kata sandi di-hash (FR-04) |
| Penjual | `tenants` | 1 user penjual = 1 kios (`user_id` UNIQUE); `is_open` untuk FR-25 |
| Menu | `menus` | `is_available` (FR-10), `photo` (FR-11), soft delete via `deleted_at` |
| Slot pengambilan | `pickup_slots` | `quota` NULL = tanpa batas (FR-19) |
| Pesanan | `orders` | `order_number` unik, `status`, `payment_status`, `rejection_reason` |
| Item pesanan | `order_items` | `unit_price` = harga saat dipesan |
| Riwayat status | `order_status_history` | satu baris per perubahan status (FR-27) |
| Notifikasi | `notifications` | `is_read`, `order_id` |

## Penambahan di luar tabel SRS 3.5 (mohon dikonfirmasi tim)

1. **`payments` (Transaksi)** - Anda meminta entitas Transaksi; SRS hanya punya kolom `status pembayaran` di pesanan. Tabel ini mencatat transaksi (metode, nominal, waktu, siapa yang mengonfirmasi) sehingga FR-23/38/39 siap dipakai. `orders.payment_status` tetap ada sesuai SRS dan diperbarui otomatis oleh `Payment.mark_paid()`.
2. **`categories`** - SRS hanya menyebut atribut `kategori`; dibuat tabel agar filter FR-09 konsisten.
3. **`orders.pickup_date`** - slot di SRS hanya berisi jam, padahal kuota per slot (FR-19) dan pesanan PO butuh tanggal.
4. **`password_reset_tokens`** - untuk FR-06 (opsional).
5. **Soft delete** (`menus.deleted_at`, `users.deleted_at`) - menu yang pernah dipesan dan akun yang dihapus (NFR-12) tidak boleh merusak riwayat pesanan.

## Aturan bisnis yang ditegakkan di model

| Aturan | Di mana |
|---|---|
| BR-01 satu pesanan = satu penjual | `Order.add_item()` |
| BR-02 toko buka & menu tersedia | `Order.submit()`, `Menu.is_orderable` |
| BR-03 batal hanya saat Menunggu Konfirmasi | alur `ALLOWED_TRANSITIONS` + aktor = pemesan |
| BR-04 penolakan wajib alasan | `Order.change_status()` + CHECK constraint `ck_orders_reject_reason` |
| BR-05 status tak boleh melompat/mundur | `ALLOWED_TRANSITIONS` (SRS 4.2) |
| BR-06 tidak diambil | `Order.is_pickup_overdue()`; penandaan otomatis dibuat di tahap service/scheduler |
| FR-27 riwayat status | `change_status()` selalu menulis `order_status_history` |
| FR-28/29 notifikasi | dibuat otomatis oleh `change_status()` |

## Keputusan teknis

- Enum disimpan sebagai **VARCHAR** (bukan ENUM native MySQL) agar menambah status baru tidak butuh `ALTER` rumit.
- Uang memakai `DECIMAL(12,2)`; waktu disimpan **UTC** tanpa zona (tampilan dikonversi ke Asia/Jakarta di lapisan tampilan).
- `CHECK` constraint butuh **MySQL 8.0.16+** / MariaDB 10.2+ (di versi lama dilewati tanpa error, aturan tetap dijaga oleh kode Python).
