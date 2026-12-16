# DBManager

Konsol admin berbasis web untuk mengelola database **SQLite**, **MySQL**, dan **PostgreSQL** dari satu antarmuka, mirip phpMyAdmin versi ringan. Backend dibangun dengan **FastAPI + SQLAlchemy (async)**, frontend berupa **vanilla JavaScript (ES Modules)** tanpa framework dan tanpa proses build.

## Fitur

- **Autentikasi berbasis cookie terenkripsi**: login dengan kredensial server database (user, password, host, port, tipe DB). Sesi disimpan sebagai JWT di cookie `HttpOnly` dengan password database yang terenkripsi (`Fernet`).
- **Rate Limiting**: perlindungan otomatis terhadap brute-force login dan penyalahgunaan API menggunakan `slowapi`.
- **Manajemen database**: buat, lihat daftar, dan hapus database untuk SQLite, MySQL, dan PostgreSQL. Database sistem (`mysql`, `information_schema`, `postgres`, `template0/1`, dll.) dilindungi dari penghapusan.
- **Operasi tabel**:
  - lihat daftar tabel, struktur kolom (termasuk primary key dan foreign key), dan isi data
  - buat tabel baru dengan definisi kolom dan indeks (`primary`, `unique`, `index`, `fulltext`, `spatial`)
  - tambah kolom (`ALTER TABLE`) dengan validasi identifier dan whitelist tipe SQL
  - insert, update, dan hapus baris dengan filter terstruktur (`where`)
  - kosongkan tabel (`DELETE` / `TRUNCATE`) dan hapus tabel (`DROP`)
- **Designer**: diagram relasi antar tabel (kartu tabel dan garis foreign key) yang bisa di-drag, di-pan, dan di-zoom, termasuk pinch-to-zoom di layar sentuh. Posisi kartu diingat per database di `localStorage`.
- **Konversi tipe otomatis**: nilai dari JSON (misalnya string tanggal ISO atau UUID) dikonversi sesuai tipe kolom sebelum dikirim ke database, sehingga driver yang ketat seperti `asyncpg` tidak menolaknya.
- **Dokumentasi API interaktif** bawaan FastAPI di `/docs` dan `/redoc`.

## Struktur Proyek

```text
DBManager/
├── main.py                  # Entry point FastAPI (CORS, rate limiter, static files, router)
├── requirements.txt
├── .env.example             # Contoh konfigurasi environment
├── sql/                     # File database SQLite (dibuat otomatis)
├── backend/
│   ├── router.py            # Menggabungkan semua router backend
│   ├── api/v1/              # Endpoint: auth, pydatabase, pytable
│   ├── core/                # Enum (jenis indeks) & konfigurasi limiter
│   ├── schemas/             # Model request/response (Pydantic)
│   └── services/            # Logika bisnis: auth, pydatabase, pytable
└── frontend/
    ├── __init__.py          # Router yang menyajikan index.html
    ├── index.html
    └── assets/
        ├── css/             # base, layout, components, auth, designer
        └── js/
            ├── app.js       # Entry point, App Shell, dan routing antar view
            ├── config.js    # Base URL API (disimpan di localStorage)
            ├── state.js     # State global sederhana
            ├── api/         # Pembungkus fetch: client, auth, database, table
            ├── ui/          # Modal, toast, ikon, helper
            └── views/       # auth, dashboard, databases, tables, designer
```

Pemisahan tanggung jawab di backend: **api/v1** hanya berisi definisi endpoint, **schemas** berisi validasi input, dan seluruh logika bisnis ada di **services**.

## Prasyarat

- **Python**: `3.11+` (diuji dan berjalan stabil pada **Python 3.12.3**)
- **Server Database** *(opsional untuk SQLite)*: MySQL / MariaDB atau PostgreSQL

## Instalasi

```bash
# 1. Buat dan aktifkan virtual environment
python3.12 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. Install dependensi utama
pip install -r requirements.txt

# 3. Install driver database sesuai kebutuhan (pilih yang dipakai saja)
pip install aiosqlite            # SQLite
pip install asyncmy              # MySQL / MariaDB
pip install asyncpg              # PostgreSQL
```

## Konfigurasi

Salin `.env.example` menjadi `.env`, lalu sesuaikan variabel environment-nya:

```bash
cp .env.example .env
```

```env
SECRET_KEY="ganti_dengan_64_karakter_hex_acak_yang_kuat"
ALLOWED_ORIGINS="http://localhost:2606,http://127.0.0.1:2606"
HTTPS_ONLY="false"
```

Membuat `SECRET_KEY` acak (minimal 32 karakter):

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Aplikasi akan berhenti dengan `RuntimeError` saat startup jika `SECRET_KEY` tidak ditemukan atau kurang dari 32 karakter.

## Menjalankan

```bash
python main.py
```

Atau jalankan langsung melalui Uvicorn CLI (disarankan untuk produksi / `systemd`):

```bash
uvicorn main:app --host 0.0.0.0 --port 2606 --workers 4 --root-path /thorix
```

| Alamat | Fungsi |
| :--- | :--- |
| `http://127.0.0.1:2606/` | Antarmuka web |
| `http://127.0.0.1:2606/docs` | Swagger UI |
| `http://127.0.0.1:2606/health` | Health check |

Server dikonfigurasi dengan `--root-path /thorix` agar sinkron dengan reverse proxy Nginx pada path `/thorix/`. Aset frontend pada `frontend/index.html` juga dimuat lewat prefix tersebut. Jika dijalankan tanpa reverse proxy atau menggunakan path lain, sesuaikan parameter `root_path` pada `uvicorn` dan tautan aset di `frontend/index.html`.

## Cara Pakai

1. Buka antarmuka web dan login dengan memilih **tipe database**, mengisi **host**, **port**, **username**, dan **password**.
   - SQLite tidak memakai kredensial server (isi port `0`).
   - Port bawaan: MySQL `3306`, PostgreSQL `5432`.
2. Buka **Databases** untuk membuat atau menghapus database.
3. Buka **Tables**, pilih database lalu tabel, kemudian gunakan tab *Data*, *Struktur*, *Insert Row*, *Tambah Kolom*, atau *Danger Zone*.
4. Buka **Designer** untuk melihat relasi antar tabel.

Jika API berjalan di alamat lain, ubah lewat tombol **Server** di topbar. Nilainya disimpan di `localStorage` browser.

## Ringkasan API

Semua endpoint selain `/auth/signin` dan `/health` membutuhkan cookie `access_token`.

**Auth**

| Method | Endpoint | Fungsi |
| :--- | :--- | :--- |
| POST | `/auth/signin` | Login dan set cookie sesi |
| POST | `/auth/logout` | Hapus cookie sesi |

**Database**

| Method | Endpoint | Fungsi |
| :--- | :--- | :--- |
| POST | `/database/create/{sqlite\|mysql\|postgresql}` | Buat database |
| GET | `/database/show/{sqlite\|mysql\|postgresql}` | Daftar database |
| DELETE | `/database/delete/{sqlite\|mysql\|postgresql}` | Hapus database |

**Tabel** (body selalu memuat `db_name`)

| Method | Endpoint | Fungsi |
| :--- | :--- | :--- |
| POST | `/table/list` | Daftar tabel |
| POST | `/table/structure` | Struktur kolom |
| POST | `/table/content` | Isi tabel (`limit` 1–1000) |
| POST | `/table/create` | Buat tabel |
| POST | `/table/column/add` | Tambah kolom |
| POST | `/table/insert` | Insert satu baris |
| PUT | `/table/update` | Update baris dengan filter `where` |
| DELETE | `/table/row` | Hapus baris dengan filter `where` |
| DELETE | `/table/clear` | Kosongkan tabel |
| DELETE | `/table/drop` | Hapus tabel permanen |

Contoh request update baris:

```json
{
  "db_name": "toko_db",
  "table_name": "produk",
  "update_values": { "stok": 50, "harga": 11000000.0 },
  "where": { "id": 1 }
}
```

## Catatan Keamanan

Proyek ini adalah alat administrasi database. Perhatikan poin berikut sebelum men-deploy ke server publik:

- **HTTPS**: Set `HTTPS_ONLY="true"` di `.env` saat berjalan di balik HTTPS agar cookie `access_token` hanya dikirim lewat koneksi terenkripsi.
- **CORS**: Pastikan `ALLOWED_ORIGINS` di `.env` hanya berisi domain/origin frontend yang tepercaya.
- **Multi-Worker Rate Limiting**: Secara default `slowapi` menyimpan hitungan di memori per proses worker. Untuk pembatasan yang konsisten di seluruh worker pada produksi, hubungkan ke Redis melalui `storage_uri`.
- **Operasi Destruktif**: Endpoint `clear`, `drop`, dan `delete` database bersifat permanen dan tidak dapat dibatalkan.

## Teknologi

- **Backend:** Python 3.12.3, FastAPI, Uvicorn, SQLAlchemy async, SQLModel, Pydantic, PyJWT, Cryptography (Fernet), SlowAPI, Jinja2
- **Driver:** aiosqlite, asyncmy, asyncpg
- **Frontend:** Vanilla JavaScript (ES Modules), CSS murni

## Lisensi

MIT License