"""Enumerasi domain KantinSkuy (nilai string disimpan apa adanya di MySQL)."""
import enum


class Role(str, enum.Enum):
    """Peran pengguna (FR-03, RBAC)."""
    MAHASISWA = "mahasiswa"
    DOSEN = "dosen"
    PENJUAL = "penjual"
    ADMIN = "admin"


class OrderStatus(str, enum.Enum):
    """Status pesanan - SRS bagian 4.2."""
    MENUNGGU_KONFIRMASI = "menunggu_konfirmasi"
    DIPROSES = "diproses"
    SIAP_DIAMBIL = "siap_diambil"
    SELESAI = "selesai"
    DITOLAK = "ditolak"
    DIBATALKAN = "dibatalkan"
    TIDAK_DIAMBIL = "tidak_diambil"

    @property
    def label(self) -> str:
        return {
            "menunggu_konfirmasi": "Menunggu Konfirmasi",
            "diproses": "Diproses",
            "siap_diambil": "Siap Diambil",
            "selesai": "Selesai",
            "ditolak": "Ditolak",
            "dibatalkan": "Dibatalkan",
            "tidak_diambil": "Tidak Diambil",
        }[self.value]


class PaymentStatus(str, enum.Enum):
    """Status pembayaran pada pesanan (FR-23)."""
    BELUM_DIBAYAR = "belum_dibayar"
    SUDAH_DIBAYAR = "sudah_dibayar"


class PaymentMethod(str, enum.Enum):
    """Metode pembayaran (FR-38 bayar di kantin; FR-39 digital - tahap lanjut)."""
    TUNAI = "tunai"                    # bayar tunai di kantin (MVP)
    QRIS_KANTIN = "qris_kantin"        # scan QRIS milik penjual saat ambil (MVP)
    GATEWAY = "gateway"                # QRIS / e-wallet via payment gateway (lanjutan)


class TransactionStatus(str, enum.Enum):
    """Status satu transaksi pembayaran."""
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    EXPIRED = "expired"
    REFUNDED = "refunded"


class NotificationType(str, enum.Enum):
    """Jenis notifikasi dalam aplikasi (FR-28, FR-29)."""
    PESANAN_BARU = "pesanan_baru"          # untuk penjual
    DIPROSES = "diproses"
    SIAP_DIAMBIL = "siap_diambil"
    DITOLAK = "ditolak"
    DIBATALKAN = "dibatalkan"
    TIDAK_DIAMBIL = "tidak_diambil"
    UMUM = "umum"


def enum_values(enum_cls):
    """Simpan nilai (value) enum, bukan nama (name), di kolom database."""
    return [member.value for member in enum_cls]
