# Panduan Setup Lokal MTOA ALR

Panduan ini buat laptop developer (Windows, PowerShell). Untuk server Linux (uji coba / production), lihat [deploy.md](deploy.md).

## 1. Python & library

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

`requirements-dev.txt` = library aplikasi (`requirements.txt`) + alat test (pytest). Server production cukup `requirements.txt`.
Versi library dikunci persis. Jangan `pip install` paket lain di venv ini tanpa ikut mengunci versinya.

## 2. File `.env`

```powershell
Copy-Item .env.example .env
```

Isi **tiga** nilai wajib berikut. Aplikasi menolak jalan kalau salah satunya kosong.

| Isian | Cara bikin |
|---|---|
| `SECRET_KEY` | `.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"` |
| `DATABASE_URL` | `postgresql+psycopg://USER:PASSWORD@localhost:5432/NAMA_DB` |

Access note disimpan sebagai teks biasa (isinya petunjuk akses, bukan password), jadi ga ada kunci enkripsi.
Database lama yang masih terenkripsi: isi `ENCRYPTION_KEY` lama selama `flask --app run db upgrade`, abis itu hapus.
Isian lain boleh dibiarkan sesuai `.env.example` untuk development (email & kode reset dicetak ke terminal, rate limit di memori).

**Preview Word** (tombol Preview di lampiran .docx) ditampilkan apa adanya (logo header, gambar EMF, font, tata letak)
dengan mengubahnya ke PDF lewat LibreOffice. Pasang di server Ubuntu:
`sudo apt install -y libreoffice-writer-nogui fonts-crosextra-carlito fonts-crosextra-caladea`
(Carlito/Caladea = pengganti Calibri/Cambria dengan ukuran huruf yang sama, biar baris & halaman ga bergeser).
Di Windows pasang LibreOffice biasa. Kalau ga ketemu otomatis, isi `SOFFICE_PATH` (path lengkap `soffice`).
Tanpa LibreOffice preview Word tetap jalan, tapi tampilannya perkiraan (gambar format lama/EMF bisa ga muncul).
PDF hasil konversi disimpan di `uploads/.preview` dan ikut terhapus saat lampirannya dihapus.

**Backup & Restore** (menu admin, atau `flask --app run backup` / `flask --app run restore FILE`) butuh `pg_dump` dan `pg_restore`
dengan versi minimal sama dengan server PostgreSQL. Kalau belum masuk PATH, isi `PG_BIN_DIR` (misal `C:\Program Files\PostgreSQL\17\bin`).
Backup dipisah dua jenis, masing-masing punya folder sendiri di dalam `BACKUP_FOLDER` (default `backups/`):

| Jenis | Folder | Isi | Restore |
|---|---|---|---|
| Database | `backups/database/alr-db-*.zip` | dump PostgreSQL | timpa seluruh database (backup database sekarang dibikin dulu otomatis) |
| Website | `backups/website/alr-web-*.zip` | semua lampiran (`uploads/`) | cuma nambahin lampiran yang hilang, file yang ada ga diubah |

`flask --app run backup` bikin dua-duanya (`--only database` / `--only website` buat salah satu).
Di server, command ini dijalankan otomatis setiap hari jam 08:00, 12:00, dan 16:30 WIB lewat `alr-backup.timer` (lihat `docs/deploy.md`).
`flask --app run restore FILE` milih jenisnya dari nama file.
Restore database ikut ngembaliin Audit Logs ke isi backup. Catatan sesudah backup dibuat tetap ada di backup pengaman yang otomatis dibikin sebelum restore.
Database besar sebaiknya di-restore lewat `flask --app run restore FILE`: lewat menu web, reverse proxy bisa timeout duluan
(restore-nya tetap jalan sampai selesai dalam satu transaksi, tapi halamannya error, jadi jangan diklik ulang).

## 3. Database (PostgreSQL)

```powershell
createdb -U postgres db_mtoa_alr
.\.venv\Scripts\python.exe -m flask --app run db upgrade
.\.venv\Scripts\python.exe -m flask --app run seed-categories
.\.venv\Scripts\python.exe -m flask --app run create-admin
```

## 4. Menjalankan aplikasi

Butuh **dua terminal**:

```powershell
# terminal 1: web
.\.venv\Scripts\python.exe -m flask --app run run

# terminal 2: worker pemeriksaan link (tombol "Cek Semua" di Link Monitoring cuma ngantrekan, worker ini yg ngerjain)
.\.venv\Scripts\python.exe -m flask --app run monitor-worker
```

Buka http://127.0.0.1:5000. Cek kesehatan:
- http://127.0.0.1:5000/health: proses web hidup
- http://127.0.0.1:5000/health/ready: database, penyimpanan rate limit, dan folder lampiran siap

Email (link aktivasi & kode reset password) muncul di terminal 1 (mode `OTP_DELIVERY_MODE=console`).

## 5. Test

```powershell
.\.venv\Scripts\python.exe -m pytest -q
# komponen React (butuh Node.js 24, cuma kalau ngubah frontend/)
cd frontend; npm ci; npm test
```

## Catatan
- Gunakan `python -m pip` dan `python -m flask`, bukan `pip`/`flask` langsung (lebih aman di Windows).
- File `.env` berisi data rahasia dan tidak boleh di-commit.
- Dokumentasi requirement: `docs/requirements.md`. Frontend React: `docs/frontend-react.md`.
