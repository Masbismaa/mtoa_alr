# Access Link Register

[English](../../README.md) · [Bahasa Indonesia](#)

> Aplikasi web internal yang aman untuk mengelola dan membagikan informasi akses bagi tim ICT.

[Ikhtisar](#ikhtisar) · [Tangkapan Layar](#tangkapan-layar) · [Fitur](#fitur) · [Keamanan](#keamanan) · [Arsitektur](#arsitektur) · [Memulai](#memulai)

> [!NOTE]
> ALR dikembangkan untuk penggunaan internal dan dipublikasikan sebagai proyek portofolio atas izin organisasi. Repositori ini tidak memuat data organisasi, kredensial, atau detail infrastruktur.

## Ikhtisar

**Access Link Register (ALR)** adalah aplikasi terpusat untuk menyimpan dan membagikan URL aplikasi, alamat server, alamat perangkat jaringan, serta petunjuk akses singkat bagi tim ICT.

Aplikasi ini dibangun berdasarkan tiga prinsip:

- **Kerahasiaan** — catatan akses sensitif dienkripsi saat disimpan.
- **Akuntabilitas** — perubahan, aktivitas masuk, ekspor, dan tindakan administrasi dicatat.
- **Efisiensi** — layar seleksi, tombol fungsi, varian, dan tabel bergaya SAP yang familiar.

## Ringkasan

| Detail proyek | Informasi |
|---|---|
| Jenis aplikasi | Aplikasi web internal |
| Backend | Python 3.13, Flask 3.1, SQLAlchemy 2.0 |
| Basis data | PostgreSQL 17 dengan Redis |
| Frontend | Jinja, Tabler UI, React 19, Vite |
| Keamanan | Argon2id, Fernet, CSRF, pembatasan laju |
| Pengujian | 780+ pengujian otomatis dan 9 skenario browser |

## Tangkapan Layar

<details open>
<summary><strong>Dasbor</strong></summary>

<table>
  <tr>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="assets/dashboard-admin-dark.png">
        <img src="assets/dashboard-admin-light.png" alt="Dasbor administrator" width="100%">
      </picture>
      <br><strong>Administrator</strong>
    </td>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="assets/dashboard-entry-dark.png">
        <img src="assets/dashboard-entry-light.png" alt="Dasbor User Entry" width="100%">
      </picture>
      <br><strong>User Entry</strong>
    </td>
  </tr>
  <tr>
    <td align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="assets/login-dark.png">
        <img src="assets/login-light.png" alt="Masuk dua langkah" width="100%">
      </picture>
      <br><strong>Masuk Dua Langkah</strong>
    </td>
  </tr>
</table>

</details>

<details>
<summary><strong>Pengelolaan Tautan</strong></summary>

<table>
  <tr>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="assets/links-dark.png">
        <img src="assets/links-light.png" alt="Daftar tautan" width="100%">
      </picture>
      <br><strong>Daftar Tautan</strong>
    </td>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="assets/detail-dark.png">
        <img src="assets/detail-light.png" alt="Detail tautan" width="100%">
      </picture>
      <br><strong>Detail Tautan</strong>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="assets/form-dark.png">
        <img src="assets/form-light.png" alt="Form tambah tautan" width="100%">
      </picture>
      <br><strong>Tambah Tautan</strong>
    </td>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="assets/import-dark.png">
        <img src="assets/import-light.png" alt="Impor Excel" width="100%">
      </picture>
      <br><strong>Impor Excel</strong>
    </td>
  </tr>
</table>

</details>

<details>
<summary><strong>Administrasi dan Kolaborasi</strong></summary>

| Area | Pratinjau |
|---|---|
| Manajemen Pengguna | <picture><source media="(prefers-color-scheme: dark)" srcset="assets/users-dark.png"><img src="assets/users-light.png" alt="Manajemen pengguna" width="100%"></picture> |
| Manajemen Kategori | <picture><source media="(prefers-color-scheme: dark)" srcset="assets/categories-dark.png"><img src="assets/categories-light.png" alt="Manajemen kategori" width="100%"></picture> |
| Pemantauan Tautan | <picture><source media="(prefers-color-scheme: dark)" srcset="assets/monitoring-dark.png"><img src="assets/monitoring-light.png" alt="Pemantauan tautan" width="100%"></picture> |
| Log Audit | <picture><source media="(prefers-color-scheme: dark)" srcset="assets/audit-dark.png"><img src="assets/audit-light.png" alt="Log audit" width="100%"></picture> |
| Detail Grup | <picture><source media="(prefers-color-scheme: dark)" srcset="assets/group-dark.png"><img src="assets/group-light.png" alt="Detail grup" width="100%"></picture> |
| Pengaturan | <picture><source media="(prefers-color-scheme: dark)" srcset="assets/settings-dark.png"><img src="assets/settings-light.png" alt="Pengaturan" width="100%"></picture> |

</details>

## Fitur

### Register Tautan

- URL, host/IP beserta port, atau panduan terstruktur dengan kolom kustom
- Visibilitas privat dan publik
- Kategori bertingkat hingga empat level
- Catatan akses dienkripsi; kata sandi tidak disimpan dalam tautan
- Favorit, arsip, riwayat, impor Excel, dan ekspor hasil pencarian
- Lampiran untuk gambar, PDF, Excel, Word, dan teks

### Kolaborasi

- Undangan grup melalui email
- Berbagi tautan milik sendiri atau tautan publik
- Pembatasan tautan per anggota
- Umpan aktivitas tim dengan tindakan berulang digabungkan
- Notifikasi dalam aplikasi untuk undangan dan peristiwa akun

### Administrasi

- Dasbor dan layar pengelolaan berbasis peran
- Aktivasi akun dan autentikasi dua langkah
- Pengelolaan pengguna, kategori, audit, dan tindakan massal
- Worker khusus untuk pemantauan ketersediaan jaringan

### Alur Bergaya SAP

- Toolbar aplikasi tetap
- Layar seleksi dengan wildcard dan beberapa nilai
- Varian tersimpan
- Tabel bergaya ALV dengan tata letak kolom persisten
- Status bar dan pintasan keyboard

## Kontrol Akses

| Tindakan | User Entry | Administrator |
|---|:---:|:---:|
| Membuat, mengubah, dan menghapus tautan sendiri | ✓ | ✓ |
| Membuat tautan publik | — | ✓ |
| Melihat tautan publik | ✓ | ✓ |
| Melihat tautan privat pengguna lain | — | — |
| Mengimpor dan mengekspor Excel | ✓ | ✓ |
| Mengelola kategori | — | ✓ |
| Mengelola pengguna dan log audit | — | ✓ |
| Menjalankan pemantauan tautan | — | ✓ |

Tautan privat tetap terbatas pada pemilik dan konteks berbagi yang disetujui, meskipun pengguna tersebut memiliki peran administrator.

## Arsitektur

<details>
<summary><strong>Konteks Sistem</strong></summary>

```mermaid
flowchart LR
    Browser -->|HTTPS| Flask
    Flask --> PostgreSQL
    Flask --> Redis
    Flask --> Storage[Penyimpanan Lampiran]
    Worker[Worker Pemantauan] --> PostgreSQL
    Worker -->|HEAD / GET| Targets[Target]
    Flask -->|Email| SMTP
```

Aplikasi web dan worker pemantauan berjalan terpisah serta berkoordinasi melalui PostgreSQL. Pemeriksaan yang berlangsung lama tidak membebani worker permintaan web.

</details>

<details>
<summary><strong>Lapisan Aplikasi</strong></summary>

```mermaid
flowchart TB
    Routes --> Services
    Services --> Security
    Services --> Models
    Models --> PostgreSQL
```

| Modul | Tanggung Jawab |
|---|---|
| `app/routes/` | Batas HTTP, pembacaan permintaan, dan pengalihan |
| `app/services/` | Aturan bisnis, transaksi, impor/ekspor, dan audit |
| `app/security/` | Otorisasi, pembatasan laju, validasi, dan enkripsi |
| `app/models/` | Entitas SQLAlchemy dan relasi basis data |
| `frontend/` | Kode sumber React 19 untuk tabel tautan interaktif |

</details>

<details>
<summary><strong>Model Data Inti</strong></summary>

```mermaid
erDiagram
    USER ||--o{ ACCESS_ENTRY : memiliki
    USER ||--o{ USER_FAVORITE : menandai
    USER ||--o{ SELECTION_VARIANT : menyimpan
    CATEGORY ||--o{ CATEGORY : induk
    CATEGORY ||--o{ ACCESS_ENTRY : mengelompokkan
    ACCESS_ENTRY ||--o{ ATTACHMENT : memiliki
    GROUP ||--o{ GROUP_MEMBER : memiliki
    GROUP ||--o{ GROUP_ENTRY : membagikan
```

</details>

## Keamanan

| Ancaman | Mitigasi |
|---|---|
| Kebocoran basis data | Enkripsi Fernet dan hash kata sandi Argon2id |
| Brute force kredensial | Pembatasan per IP/email dan penguncian akun |
| Pembajakan sesi | Sesi berversi dicabut setelah kata sandi diubah |
| Akses tanpa izin | Predikat visibilitas SQL bersama dan respons 404 |
| XSS dan CSRF | Sanitasi input, CSP, dan token CSRF |
| Unggahan berbahaya | Pemeriksaan tanda tangan, makro, arsip, dan Excel |
| SSRF | Pemblokiran alamat privat, loopback, metadata, dan pengalihan |
| Manipulasi audit | Catatan audit tidak dapat diubah atau dihapus melalui aplikasi |

## Penjaminan Mutu

- 731 pengujian backend
- 6 pengujian konkurensi PostgreSQL
- 46 pengujian frontend
- 9 skenario end-to-end browser
- Pengujian mencakup alur normal, penyalahgunaan, otorisasi, input tidak valid, dan pengiriman ganda

## Struktur Proyek

```text
.
├── app/
│   ├── models/       Entitas SQLAlchemy
│   ├── routes/       Blueprint Flask
│   ├── schemas/      Form dan layar seleksi
│   ├── security/     Perlindungan akses dan input
│   ├── services/     Aturan bisnis dan integrasi
│   ├── static/       Stylesheet, skrip, dan build React
│   └── templates/    Templat Jinja
├── frontend/         Kode sumber React 19
├── migrations/       Migrasi Alembic
├── scripts/e2e/      Skenario pengujian browser
└── tests/            Rangkaian pytest
```

## Memulai

**Prasyarat:** Python 3.13, PostgreSQL 17, dan Node.js 24 untuk pengembangan frontend.

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r requirements-dev.txt
cp .env.example .env

python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Konfigurasikan `SECRET_KEY`, `DATABASE_URL`, dan `ENCRYPTION_KEY`, lalu inisialisasi aplikasi:

```bash
flask --app run db upgrade
flask --app run seed-categories
flask --app run create-admin
flask --app run run
```

### Menjalankan Pengujian

```bash
pytest -q
cd frontend && npm ci && npm test
node scripts/e2e/table.mjs
```

## Penulis

**Mochammad Bisma Prasetya** — [github.com/Masbismaa](https://github.com/Masbismaa)
