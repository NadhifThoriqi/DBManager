# Laporan Audit Keamanan — DBManager

| | |
| :--- | :--- |
| **Target** | `DBManager-1.zip` (FastAPI + SQLAlchemy async + vanilla JS), 80 entri / ±40 file kode |
| **Tanggal audit** | 16 Desember 2026 |
| **Jenis audit** | Review kode manual (white-box) + pengujian dinamis pada salinan + analisis statis otomatis |
| **Bahasa/Runtime** | Python 3.12, FastAPI 0.168, Starlette 1.10, SQLAlchemy 2.1, PyJWT 2.15 |

---

## 1. Ringkasan Eksekutif

DBManager adalah konsol admin web untuk SQLite, MySQL, dan PostgreSQL. Kode **bersih dari SQL injection klasik**: filter `where` memakai parameter terikat, identifier divalidasi regex, dan tipe kolom `ALTER` memakai whitelist. Sayangnya **lapisan autentikasi dan kontrol aksesnya bermasalah mendasar**, sehingga aplikasi **tidak aman dipasang di jaringan yang dapat dijangkau pihak tidak tepercaya** (apalagi internet) dalam kondisi sekarang.

**Temuan paling penting:**

1. **Login tidak memeriksa kredensial apa pun** (C-01). Endpoint `/auth/signin` hanya membungkus input menjadi JWT. Siapa saja bisa "login" dengan username/password asal, lalu **membaca, mengubah, membuat, dan menghapus seluruh database SQLite** di server tanpa kredensial valid. Ini sudah dibuktikan dengan pengujian langsung.
2. **Host dan port database dikendalikan penuh oleh pengguna** (H-01), tanpa allowlist maupun timeout. Server dapat dijadikan pemindai port internal / proxy brute-force ke database internal, dan (untuk PostgreSQL) host berawalan `/` ditafsirkan sebagai **unix socket**.
3. **Rate limiting hampir tidak berfungsi** (H-02): batas default 60/menit tidak pernah diterapkan (150 request beruntun lolos semua), dan batas login 5/menit bisa dilewati hanya dengan menambahkan field `username` acak di JSON.
4. Placeholder `SECRET_KEY` dari `.env.example` **lolos validasi startup** (43 karakter ≥ 32), padahal nilainya publik (M-02). Dengan kunci itu, password database di dalam cookie dapat didekripsi dan token dapat dipalsukan.
5. Penentuan folder SQLite memakai `parents[3]` (kelebihan satu level), sehingga folder `sql/` dibuat **di luar direktori proyek** (M-07).

### Rekapitulasi

| Tingkat | Jumlah | ID |
| :--- | :---: | :--- |
| 🔴 Critical | 1 | C-01 |
| 🟠 High | 2 | H-01, H-02 |
| 🟡 Medium | 8 | M-01 … M-08 |
| 🔵 Low | 8 | L-01 … L-08 |
| ⚪ Informasional | 4 | I-01 … I-04 |

**Rekomendasi umum:** jangan expose ke internet sebelum C-01, H-01, H-02, M-02, M-03, dan M-04 diperbaiki. Sambil menunggu perbaikan, batasi akses jaringan (VPN / allowlist IP / basic-auth di Nginx) dan bind ke `127.0.0.1`.

---

## 2. Cakupan dan Metodologi

**Dalam cakupan:** `main.py`, seluruh `backend/` (api, schemas, services, core), seluruh `frontend/` (HTML, JS, CSS), `requirements.txt`, `.env.example`, `README.md`, serta artefak yang ikut ter-commit (`__pycache__`, `frontend.zip`).

**Langkah yang dilakukan:**

1. Daftar isi ZIP diperiksa lebih dulu (tidak ada path traversal / zip-slip), lalu diekstrak ke direktori kerja terpisah.
2. Review kode manual baris per baris untuk backend dan frontend.
3. Perbandingan bytecode `.pyc` dengan source `.py` untuk mencari kode tersembunyi. **Hasil: konsisten, tidak ada backdoor** (semua konstanta dan nama pada `.pyc` ada di source).
4. Pengujian dinamis pada **salinan** aplikasi (in-process dengan `TestClient`, SQLite asli, listener TCP lokal untuk uji koneksi keluar).
5. Analisis statis `bandit` dan audit dependensi `pip-audit`.

**Batasan:**

- Tidak diuji terhadap server MySQL/PostgreSQL sungguhan, dan tidak ada reverse proxy Nginx. Temuan yang bergantung pada keduanya diberi label *"analisis kode"*, bukan *"terbukti"*.
- Pengujian memakai versi dependensi terbaru karena `requirements.txt` tidak di-pin. Hasil `pip-audit` ("tidak ada kerentanan diketahui") hanya valid pada tanggal audit.
- Tidak ada fuzzing dan tidak ada uji beban.

**Legenda status bukti:** ✅ *Terbukti* (diuji langsung) · 🔍 *Analisis kode* (jelas dari source, tidak diuji end-to-end).

---

## 3. Arsitektur Singkat dan Batas Kepercayaan

```
Browser (vanilla JS, localStorage: session + base URL + layout)
   │  fetch(credentials: include)  — cookie access_token (JWT HS256, HttpOnly, SameSite=Strict)
   ▼
FastAPI  ──►  /auth/signin  → membuat JWT {sub, pw(Fernet), db, host, port, exp 12 jam}
         ──►  /database/*   → pakai get_cookie
         ──►  /table/*      → engine dibangun dari isi cookie per request (NullPool)
   ▼
SQLite  : file di folder "sql"  (tanpa kredensial sama sekali)
MySQL / PostgreSQL : host:port:user:password dari cookie (dikontrol pengguna)
```

**Model keamanan yang diasumsikan kode:** "kalau kredensial DB benar, DB sendiri yang menolak/mengizinkan." Model ini cukup untuk MySQL/PostgreSQL *seandainya* host dibatasi. Namun model ini **tidak berlaku untuk SQLite** (tidak ada kredensial) dan **tidak melindungi server DBManager sendiri** (SSRF, DoS, brute-force), dan itulah akar temuan C-01, H-01, dan H-02.

---

## 4. Tabel Semua Temuan

| ID | Tingkat | Judul | Lokasi utama | Bukti |
| :--- | :--- | :--- | :--- | :---: |
| C-01 | 🔴 Critical | Login tidak memverifikasi kredensial; seluruh SQLite terbuka tanpa kredensial | `services/auth.py:43-63`, `api/v1/pydatabase.py`, `api/v1/pytable.py:40-56` | ✅ |
| H-01 | 🟠 High | Host/port DB bebas dikontrol pengguna → SSRF, port-scan, proxy brute-force, unix socket | `schemas/auth.py:14-15`, `services/pydatabase.py:30-50`, `services/pytable.py:73-79` | ✅ |
| H-02 | 🟠 High | Rate limiting tidak efektif (default tak aktif, bypass login, per-worker) | `core/limiter.py`, `main.py:98-108`, `api/v1/auth.py:11` | ✅ |
| M-01 | 🟡 Medium | Tanpa timeout koneksi DB dan tanpa batas konkurensi → DoS | `services/pydatabase.py:47-50` | ✅ |
| M-02 | 🟡 Medium | Placeholder `SECRET_KEY` lolos validasi; satu kunci untuk JWT + Fernet | `services/auth.py:17-25`, `.env.example` | ✅ |
| M-03 | 🟡 Medium | Cookie tanpa `Secure` secara default; bind `0.0.0.0` via HTTP; kredensial DB lewat cleartext | `services/auth.py:20,60`, `main.py:125-131` | ✅ |
| M-04 | 🟡 Medium | Token stateless tidak bisa dicabut; logout semu; password DB tertanam di cookie 12 jam | `services/auth.py:43-86` | ✅ |
| M-05 | 🟡 Medium | "Hapus satu baris" menghapus semua baris yang cocok; risiko salah-baris (BIGINT, tabel tanpa PK) | `services/pytable.py:236-249`, `helpers.js:57-70` | ✅ |
| M-06 | 🟡 Medium | DOM-XSS / HTML injection di frontend (interpolasi tanpa escape) | `dashboardView.js`, `authView.js`, `serverSettings.js`, dll. | 🔍 |
| M-07 | 🟡 Medium | `parents[3]` salah → folder `sql/` berada di luar proyek | `services/pydatabase.py:18-19` | ✅ |
| M-08 | 🟡 Medium | Input tanpa batas ukuran (password 3 MB → Set-Cookie 5,3 MB) | `schemas/auth.py:19`, `main.py:98-108` | ✅ |
| L-01 | 🔵 Low | Regex validasi memakai `$` → nama berakhiran newline lolos | `services/pydatabase.py:16,23` | ✅ |
| L-02 | 🔵 Low | Endpoint baca (`/table/list`) membuat file `.db` baru | `services/pytable.py:67-71` | ✅ |
| L-03 | 🔵 Low | `/docs`, `/openapi.json` terbuka; tanpa header keamanan | `main.py:37-40` | ✅ |
| L-04 | 🔵 Low | Proteksi DB sistem tidak konsisten; tanpa konfirmasi sisi server; `WITH (FORCE)` | `services/pydatabase.py:14-15,159-170` | 🔍 |
| L-05 | 🔵 Low | Tanpa audit log; logging via `print` | `main.py:78-84` | 🔍 |
| L-06 | 🔵 Low | CORS: `allow_credentials=True` + origin dari env tanpa validasi | `main.py:44-55` | ✅ |
| L-07 | 🔵 Low | Base URL API bisa diubah dari UI tanpa validasi | `config.js`, `serverSettings.js` | 🔍 |
| L-08 | 🔵 Low | Pesan `ValueError` dikirim apa adanya ke klien | `main.py:62-65` | ✅ |
| I-01 | ⚪ Info | Dependensi tidak di-pin; `greenlet` hilang; paket tak terpakai | `requirements.txt` | ✅ |
| I-02 | ⚪ Info | Higiene repo: `.pyc`, `frontend.zip` usang, `__ini__.py`, dead code | root | ✅ |
| I-03 | ⚪ Info | Ketidaksesuaian README ↔ kode | `README.md` | ✅ |
| I-04 | ⚪ Info | Triase hasil `bandit` | — | ✅ |

---

## 5. Temuan Detail

### 🔴 C-01 — Login tidak memverifikasi kredensial; seluruh SQLite terbuka tanpa kredensial

| | |
| :--- | :--- |
| **Tingkat** | Critical (estimasi CVSS 3.1: 9.8 — `AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`) |
| **CWE** | CWE-306 (Missing Authentication for Critical Function), CWE-287 |
| **Status bukti** | ✅ Terbukti |
| **Lokasi** | `backend/services/auth.py:43-63` (`masuk`), `backend/services/auth.py:66-80` (`get_cookie`), `backend/api/v1/pydatabase.py:28-33, 53-56, 72-77`, `backend/api/v1/pytable.py:40-56` |

**Deskripsi.** `masuk()` hanya membungkus `user`, `password`, `db`, `host`, `port` dari body menjadi JWT lalu memasangnya sebagai cookie. **Tidak ada satu pun koneksi ke database atau pengecekan password.** `get_cookie()` pun hanya memeriksa tanda tangan JWT, yaitu bahwa token dibuat oleh server ini, bukan bahwa pemiliknya berhak.

Akibatnya untuk **SQLite** (yang memang tidak punya kredensial), tidak ada penghalang sama sekali. Endpoint `/database/create|show|delete/sqlite` hanya bergantung pada `Depends(auth.get_cookie)`, dan cabang SQLite di `_get_engine` tidak memakai `host/user/password`.

Dua masalah turunan dari akar yang sama:

- **Tidak ada pemisahan engine.** Cookie dengan `db=mysql` tetap bisa memanggil `/database/delete/sqlite`; cookie dengan `db=sqlite` bisa memanggil `/database/*/mysql` dan `/database/*/postgresql` dengan host pilihan sendiri (lihat H-01). Komentar di `dashboardView.js:104-105` ("engine lain tidak diotorisasi … akan gagal (401)") **tidak sesuai kenyataan**.
- **Tidak ada isolasi antar pengguna.** Semua orang berbagi satu folder SQLite yang sama.

**Bukti (output pengujian):**

```
[2] signin sqlite kredensial ngawur: 200 "Login berhasil"
[4a] create db:    {'message': "Database SQLite 'korban.db' berhasil dibuat/dihubungkan."}
[4b] create table: {'message': "Sukses: Tabel 'akun' berhasil dibuat!"}
[4c] insert:       {'message': "Sukses: Data berhasil ditambahkan ke tabel 'akun'."}
[4d] baca:         {'rows': [{'id': 1, 'email': 'a@b.c', 'pw': 'rahasia'}]}
[4f] hapus db:     {'message': "Database SQLite 'korban' berhasil dihapus."}
[5]  tanpa cookie: 401        <- hanya ini yang ditolak, dan cookie bisa didapat gratis
```

**Reproduksi minimal** (terhadap instance lokal milik sendiri):

```bash
BASE=http://127.0.0.1:2606
curl -s -c jar.txt -X POST $BASE/auth/signin -H 'Content-Type: application/json' \
  -d '{"user":"siapa_saja","password":"ngawur","db":"sqlite","host":"x"}'
curl -s -b jar.txt $BASE/database/show/sqlite          # daftar semua DB SQLite
```

> Catatan: port `0` (yang dianjurkan README/UI untuk SQLite) ditolak validator `ge=1`; lihat bagian 7. Penyerang cukup tidak mengirim `port`.

**Dampak.** Siapa pun yang dapat menjangkau port aplikasi dapat membaca seluruh data SQLite, menimpanya, atau menghapus semua file `.db`: pembocoran data, perusakan, dan kehilangan data total.

**Rekomendasi.**

1. **Verifikasi kredensial saat sign-in** dan tolak dengan `401` bila gagal:

```python
# services/auth.py
async def verify_credentials(body: SignInRequest) -> None:
    if body.db == TypeDB.SQLITE:
        # SQLite tidak punya kredensial -> wajib kredensial admin aplikasi
        # (hash argon2/bcrypt di env/secret store, bandingkan dengan compare_digest)
        if not admin_login_ok(body.user, body.password):
            raise HTTPException(status_code=401, detail="Kredensial tidak valid.")
        return
    engine = _make_engine(driver_for(body.db), body.host, body.user,
                          body.password, body.port or default_port(body.db))
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=401, detail="Kredensial database tidak valid.") from None
    finally:
        await engine.dispose()
```

2. **Pisahkan engine per sesi** dengan dependency yang membandingkan `payload["db"]` dengan engine endpoint:

```python
def require_engine(expected: TypeDB):
    def dep(payload: dict = Depends(auth.get_cookie)) -> dict:
        if payload.get("db") != expected.value:
            raise HTTPException(status_code=403, detail="Sesi tidak berlaku untuk engine ini.")
        return payload
    return dep

@router.post("/create/sqlite")
async def create_sqlite(body: CreateSQLiteRequest, _=Depends(require_engine(TypeDB.SQLITE))): ...
```

3. Jika SQLite tidak dibutuhkan di produksi, **nonaktifkan** lewat env (`ENABLE_SQLITE=false`) dan daftarkan routernya hanya bila aktif.

---

### 🟠 H-01 — Host/port database dikontrol pengguna: SSRF, port-scan, proxy brute-force, unix socket

| | |
| :--- | :--- |
| **Tingkat** | High (estimasi CVSS 3.1: ≈7.2 — `AV:N/AC:L/PR:N/UI:N/S:C/C:L/I:L/A:N`; PR:N karena cookie didapat gratis, lihat C-01) |
| **CWE** | CWE-918 (SSRF), CWE-20 |
| **Status bukti** | ✅ Terbukti (perilaku koneksi); 🔍 skenario pivot ke DB internal |
| **Lokasi** | `schemas/auth.py:14-15` (`host`, `port` bebas), `services/pydatabase.py:30-50`, `services/pytable.py:73-79`, `api/v1/pydatabase.py:15-24` |

**Deskripsi.** `host` hanyalah `str` 1–255 karakter dan `port` 1–65535. Keduanya dimasukkan ke `URL.create(...)` lalu server **membuka koneksi ke sana**: ke `localhost`, `127.0.0.1`, jaringan privat, hostname internal docker/k8s, atau IP lain.

Yang terbukti:

```
[S1] port tertutup (mysql)         -> HTTP 500 generik, 0.06 s
[S2] port tertutup (postgres)      -> HTTP 500 generik, 0.02 s
[S3a/b] server yang menerima koneksi tetapi diam -> masih menggantung setelah 25 s
[S4a] asyncpg host='/tmp'          -> FileNotFoundError  (dibaca sebagai direktori unix-socket)
[S4b] asyncpg host='tidak-ada.invalid' -> gaierror       (dibaca sebagai hostname)
```

- **Port-scan buta berbasis waktu.** Pesan error selalu sama (500 generik), tetapi *waktu respons* membedakan port tertutup (cepat), terbuka tetapi bukan DB, dan filtered/diam (menggantung).
- **Proxy brute-force dan pivot.** Penyerang menebak kredensial MySQL/PostgreSQL internal lewat server Anda, dan bila ketemu (atau DB internal memakai `trust`/password kosong) langsung mendapat akses penuh lewat antarmuka DBManager.
- **Unix socket (PostgreSQL/asyncpg).** `host` yang diawali `/` dipakai sebagai direktori socket. Bila PostgreSQL lokal memakai autentikasi `peer`/`trust` di socket dan ada role bernama sama dengan user OS yang menjalankan aplikasi, login **tanpa password** menjadi mungkin. *(Dari perilaku terdokumentasi asyncpg + uji S4; tidak diuji pada PostgreSQL sungguhan.)*
- **Penyalahgunaan koneksi keluar** (serangan ke pihak ketiga dari IP Anda, mis. membuat server Anda terkena ban fail2ban/lockout pada DB internal).

**Rekomendasi.**

1. **Allowlist host** lewat konfigurasi; tolak selain itu. Untuk deployment satu-server, cukup `localhost`/host DB tertentu.

```python
ALLOWED_DB_HOSTS = {h.strip().lower() for h in os.getenv("ALLOWED_DB_HOSTS", "localhost,127.0.0.1").split(",")}

class UserBase(BaseModel):
    host: str = Field(default="localhost", min_length=1, max_length=255, pattern=r"^[A-Za-z0-9.\-]+$")
    @field_validator("host")
    @classmethod
    def _host_allowed(cls, v: str) -> str:
        if v.lower() not in ALLOWED_DB_HOSTS:
            raise ValueError("Host tidak diizinkan.")
        return v
```

   `pattern` di atas otomatis menolak awalan `/` (unix socket), spasi, dan karakter aneh.
2. Bila host bebas memang dibutuhkan: resolve DNS sekali, tolak IP loopback/link-local/privat/metadata (`169.254.169.254`) kecuali ada di allowlist, lalu **koneksi ke IP hasil resolve** (mencegah DNS rebinding).
3. Pasang **timeout koneksi** (lihat M-01) dan **rate limit** efektif (lihat H-02).
4. Verifikasi kredensial saat sign-in (C-01) agar percobaan gagal dapat dihitung dan dikunci.

---

### 🟠 H-02 — Rate limiting tidak efektif

| | |
| :--- | :--- |
| **Tingkat** | High (estimasi CVSS 3.1: ≈7.5 sebagai enabler brute-force; kekuatannya bergantung pada C-01/H-01) |
| **CWE** | CWE-307, CWE-770 |
| **Status bukti** | ✅ (a), (b); 🔍 (c), (d) |
| **Lokasi** | `core/limiter.py:11-23`, `main.py:34-35, 97-108`, `api/v1/auth.py:11` |

README menyatakan perlindungan "otomatis terhadap brute-force login dan penyalahgunaan API". Kenyataannya ada empat masalah:

**(a) Batas default 60/menit tidak pernah berlaku.** `Limiter(default_limits=["60/minute"])` hanya dijalankan oleh `SlowAPIMiddleware`, yang **tidak pernah didaftarkan** di `main.py`. Hanya endpoint ber-dekorator `@limit` (yaitu `/auth/signin`) yang dibatasi. Seluruh `/database/*` dan `/table/*` tanpa batas:

```
[C] 150x GET /database/show/sqlite: {200: 150}      <- tidak ada satu pun 429
```

**(b) Batas login bisa dilewati.** Middleware `extract_login_identifier` mengambil `payload.get("username") or payload.get("user")` dari body mentah, padahal field sebenarnya `user`. Pydantic mengabaikan field ekstra, jadi penyerang mengirim `username` acak di tiap request, sehingga kunci limiter `ip:username` selalu baru:

```
[B1] 8x signin, user sama                    : {200: 5, 429: 3}   <- batas normal bekerja
[B2] 30x signin + field "username" acak      : {200: 30}          <- bypass total
```

**(c) Penyimpanan di memori per proses** (`workers=4` → batas efektif ×4, dan hilang saat restart). Sudah diakui README, tetapi default-nya tetap rapuh. *(analisis kode)*

**(d) Kunci berbasis IP di belakang reverse proxy.** Uvicorn hanya mempercayai `X-Forwarded-For` dari `127.0.0.1` secara default. Bila Nginx berada di host/kontainer lain (atau `FORWARDED_ALLOW_IPS=*` dipasang), semua klien tampak satu IP, atau IP bisa dipalsukan. Kunci `ip:username` juga memungkinkan penguncian akun orang lain (DoS login) dari IP yang sama. *(analisis kode)*

**Dampak.** Tebak-kredensial tanpa batas ke DB internal (dipadukan H-01), sekaligus membuka jalan DoS.

**Rekomendasi.**

```python
# main.py
from slowapi.middleware import SlowAPIMiddleware
app.add_middleware(SlowAPIMiddleware)

# core/limiter.py
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["60/minute"],
    storage_uri=os.environ["REDIS_URL"],       # konsisten antar worker
)
```

- **Hapus** middleware `extract_login_identifier`. Ia membaca seluruh body tanpa batas ukuran (M-08) dan memakai nilai yang dikendalikan penyerang sebagai kunci.
- Untuk limit per-user, jangan percayai body mentah. Hitung **setelah** Pydantic memvalidasi `body.user` di dalam handler, dan hitung hanya **kegagalan autentikasi** (butuh C-01):

```python
from limits import parse
from limits.aio.storage import RedisStorage
from limits.aio.strategies import MovingWindowRateLimiter

_per_user = MovingWindowRateLimiter(RedisStorage(os.environ["REDIS_URL"]))

async def penalize_failed_login(ip: str, host: str, user: str) -> None:
    await _per_user.hit(parse("5/15minute"), "login-fail", f"{ip}|{host}|{user.lower()}")
```

- Jalankan Uvicorn dengan `--proxy-headers --forwarded-allow-ips=<IP-proxy-sebenarnya>` (bukan `*`).

---

### 🟡 M-01 — Tanpa timeout koneksi DB dan tanpa batas konkurensi (DoS)

| | |
| :--- | :--- |
| **CWE** | CWE-400, CWE-770 |
| **Status bukti** | ✅ perilaku tanpa timeout; 🔍 dampak kehabisan file descriptor |
| **Lokasi** | `services/pydatabase.py:47-50` (`kwargs = {"poolclass": NullPool}`), `services/pytable.py:73-79` |

Engine dibuat tanpa `connect_args` timeout. Pengujian dengan server TCP yang menerima koneksi tetapi tidak pernah membalas:

```
[S3a] mysql -> server diam: MASIH MENGGANTUNG saat batas uji 25s
[S3b] pg    -> server diam: MASIH MENGGANTUNG saat batas uji 25s
```

Tiap request ke host "lubang hitam" menahan satu koneksi/coroutine/file descriptor hingga timeout bawaan OS atau driver (asyncpg: 60 detik untuk connect pada konfigurasi bawaannya). Karena cookie gratis (C-01), host bebas (H-01), dan endpoint ini tanpa rate limit (H-02), penyerang cukup membuka ratusan request lambat. Dugaan: batas file descriptor per worker (umumnya 1024) bisa habis sehingga layanan menolak koneksi baru. *(Inferensi, belum diuji beban.)*

**Rekomendasi.**

```python
# PostgreSQL (asyncpg)
create_async_engine(url, poolclass=NullPool,
                    connect_args={"timeout": 5, "command_timeout": 30})
# MySQL (asyncmy) — sesuaikan nama argumen dengan versi driver
create_async_engine(url, poolclass=NullPool,
                    connect_args={"connect_timeout": 5, "read_timeout": 30, "write_timeout": 30})
```

Tambahkan `asyncio.wait_for(...)` di sekitar operasi service, semaphore konkurensi global, dan `uvicorn --limit-concurrency 200 --timeout-keep-alive 5`.

---

### 🟡 M-02 — Placeholder `SECRET_KEY` lolos validasi; satu kunci untuk JWT dan Fernet

| | |
| :--- | :--- |
| **CWE** | CWE-1188 (Insecure Default Initialization), CWE-326 |
| **Status bukti** | ✅ |
| **Lokasi** | `services/auth.py:17-25`, `.env.example:2` |

Validasi startup hanya memeriksa `len(SECRET_KEY) >= 32`. Nilai placeholder di `.env.example` (`ganti_dengan_64_karakter_hex_acak_yang_kuat`) panjangnya **43**, jadi bila `.env.example` hanya disalin tanpa diganti, aplikasi berjalan normal dengan kunci yang **publik**.

Isi cookie juga dapat dibaca siapa pun (JWT hanya ditandatangani, tidak dienkripsi). Hanya field `pw` yang dienkripsi, dengan kunci `SHA-256(SECRET_KEY)`. Dengan placeholder:

```
[A1] payload JWT (tanpa kunci): {'sub': 'admin', 'pw': 'gAAAAABrIkbW...', 'db': 'mysql',
                                 'host': '10.0.0.5', 'port': 3306, 'type': 'access', 'exp': ...}
[A2] password DB terdekripsi memakai placeholder key: P@ssw0rd-DB-asli
[A3] token buatan sendiri diterima: 200
```

Masalah tambahan: kunci yang sama dipakai untuk HMAC JWT **dan** enkripsi password (tanpa pemisahan domain), tidak ada mekanisme rotasi, dan `exp` tidak diwajibkan saat verifikasi (`jwt.decode` tanpa `options={"require": ["exp"]}`; aman hanya selama penerbit selalu menyertakannya).

**Rekomendasi.**

```python
PLACEHOLDERS = {"ganti_dengan_64_karakter_hex_acak_yang_kuat"}
if SECRET_KEY in PLACEHOLDERS or not re.fullmatch(r"[0-9a-fA-F]{64,}", SECRET_KEY):
    raise RuntimeError("SECRET_KEY harus >= 64 karakter hex acak dan bukan placeholder.")

from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
def _derive(info: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=info).derive(SECRET_KEY.encode())

JWT_KEY  = _derive(b"dbmanager-jwt-v1")
_FERNET  = Fernet(base64.urlsafe_b64encode(_derive(b"dbmanager-fernet-v1")))   # atau MultiFernet untuk rotasi

payload = jwt.decode(token, JWT_KEY, algorithms=["HS256"], options={"require": ["exp"]})
```

Kosongkan nilai `SECRET_KEY` di `.env.example` agar aplikasi **menolak start** sampai diisi. Solusi terbaik tetap menghilangkan password dari cookie sama sekali (lihat M-04).

---

### 🟡 M-03 — Cookie tanpa `Secure` secara default; bind `0.0.0.0` lewat HTTP; kredensial DB lewat cleartext

| | |
| :--- | :--- |
| **CWE** | CWE-319, CWE-614 |
| **Status bukti** | ✅ header; 🔍 deployment |
| **Lokasi** | `services/auth.py:20, 54-62, 83-84`, `main.py:125-131`, `.env.example` |

- `IS_HTTPS = os.getenv("HTTPS_ONLY", "false") == "true"`: **aman-opsional**, bukan aman-default. Header hasil uji: `access_token=...; HttpOnly; Max-Age=43200; Path=/; SameSite=strict` (tanpa `Secure`). `HTTPS_ONLY` bahkan tidak ada di `.env.example` (hanya di README).
- `uvicorn.run(host="0.0.0.0", port=2606, workers=4)` mengikat ke semua antarmuka lewat HTTP polos, sehingga port 2606 bisa diakses **langsung, melewati Nginx** (termasuk Basic-Auth/IP-allowlist/TLS yang mungkin dipasang di Nginx). Bandit juga menandainya (B104).
- Form login mengirim **password database** sebagai JSON; bila lewat HTTP, password terbaca di jaringan.
- `delete_cookie` tidak menyertakan atribut `secure`.
- Tidak ada HSTS.

**Rekomendasi.**

- Balik default: `IS_HTTPS = os.getenv("HTTPS_ONLY", "true") != "false"`, dan tolak berjalan tanpa HTTPS di mode produksi.
- Bind ke `127.0.0.1` (Nginx di depannya), atau pasang firewall untuk port 2606.
- Tambah header `Strict-Transport-Security: max-age=31536000; includeSubDomains` di Nginx/aplikasi.
- Pakai nama cookie berawalan `__Host-` (mensyaratkan `Secure`, `Path=/`, tanpa `Domain`).

---

### 🟡 M-04 — Token stateless tidak bisa dicabut; logout semu; password DB tertanam di cookie

| | |
| :--- | :--- |
| **CWE** | CWE-613 (Insufficient Session Expiration), CWE-922 |
| **Status bukti** | ✅ |
| **Lokasi** | `services/auth.py:43-63, 83-86` |

`/auth/logout` hanya menghapus cookie di browser. Token lama **tetap valid hingga 12 jam** karena tidak ada daftar sesi/`jti`/revokasi di server:

```
[D1] logout: {'message': 'Berhasil keluar dari sistem.'}
[D2] cookie lama sesudah logout masih valid: 200
```

Cookie curian (log proxy, perangkat bersama, backup browser, sniffing pada HTTP, lihat M-03) memberi akses penuh 12 jam walaupun korban sudah logout. Password database ikut tersimpan **di sisi klien** (terenkripsi dengan kunci server, lihat M-02) selama itu. Masa berlaku 12 jam tanpa idle-timeout juga panjang untuk konsol admin database.

**Rekomendasi.** Pindah ke **sesi sisi server**: cookie hanya berisi ID acak 256-bit (opaque); data sesi (host, user, password terenkripsi) disimpan di Redis dengan TTL.

- `logout` menghapus record sesi (efek langsung).
- Idle timeout 15–30 menit, TTL absolut ≤ 8 jam, rotasi ID sesi setelah login.
- Respons API bertanda `Cache-Control: no-store`.
- Cookie menjadi kecil (mengatasi juga M-08).

---

### 🟡 M-05 — "Hapus satu baris" menghapus semua baris yang cocok; risiko salah-baris

| | |
| :--- | :--- |
| **CWE** | CWE-681 (konversi numerik), integritas data |
| **Status bukti** | ✅ (penghapusan massal); 🔍 (presisi BIGINT) |
| **Lokasi** | `services/pytable.py:214-249`, `tablesView.js:625-633`, `helpers.js:57-70`, `pytable.py:158-176` |

Fungsi bernama `delete_one_row` mengeksekusi `DELETE ... WHERE <kolom = nilai>` tanpa memeriksa jumlah baris yang terkena. Frontend membangun filter dari primary key, **atau dari semua kolom bila tabel tidak punya PK**. Pada tabel tanpa PK dengan baris duplikat, satu klik "Hapus baris ini?" menghapus semuanya:

```
[G1] baris sebelum: 3
[G2] hapus 1 baris: {'message': "Sukses: 3 baris data berhasil dihapus dari tabel 't'."}
[G3] baris sesudah: 0
```

Hal yang sama berlaku untuk `update_table_data`. Fitur "Create table" hanya membuat PK untuk kolom bernama `id` atau yang diberi indeks `primary`, sehingga tabel tanpa PK mudah terbentuk.

Risiko tambahan *(analisis kode)*: respons JSON diparse `res.json()` dan input diubah dengan `Number()`. Nilai BIGINT di atas 2⁵³−1 kehilangan presisi, sehingga `WHERE id = <nilai terbulatkan>` dapat mengenai baris lain atau tidak mengenai apa pun. Selain itu `coerceValueBySqlType` mengubah string kosong menjadi `NULL` (`helpers.js:59`) dan modal Edit mengirim **semua** kolom (termasuk yang tak diubah), sehingga nilai `''` dapat berubah diam-diam menjadi `NULL`.

**Rekomendasi.**

```python
def _delete(sync_conn):
    tbl = _reflect_table(sync_conn, table_name)
    res = sync_conn.execute(tbl.delete().where(_build_where_clause(tbl, where)))
    if res.rowcount > 1:                       # engine.begin() otomatis ROLLBACK saat exception
        raise ValueError(f"Filter cocok dengan {res.rowcount} baris. Gunakan primary key atau konfirmasi hapus massal.")
    return res.rowcount
```

- Parameter eksplisit `allow_multiple: bool = False` untuk operasi massal yang disengaja; terapkan juga pada `update`.
- Backend mengirim integer > 2⁵³−1 sebagai string; frontend mengirim balik sebagai string (jangan lewat `Number`).
- Modal Edit hanya mengirim kolom yang benar-benar berubah.
- Peringatkan/tolak edit-hapus pada tabel tanpa PK.

---

### 🟡 M-06 — DOM-XSS / HTML injection di frontend (interpolasi tanpa escape)

| | |
| :--- | :--- |
| **CWE** | CWE-79 |
| **Status bukti** | 🔍 Analisis kode (tidak dijalankan di browser sungguhan) |
| **Prasyarat** | Penyerang dapat menulis `localStorage` origin ini, atau mengontrol teks respons API |

Frontend sudah memakai `escapeHtml` dengan baik untuk **data dari database** (nama DB/tabel/kolom, isi sel), dan itu poin positif. Namun beberapa sink memasukkan data lain apa adanya ke `innerHTML`:

| Lokasi | Ekspresi tanpa escape | Sumber data |
| :--- | :--- | :--- |
| `dashboardView.js:21, 38` | `${s?.user}` | `localStorage['dbmanager.session']` |
| `dashboardView.js:52` | `${s?.host}` / `${s.port}` | idem |
| `dashboardView.js:45`, `databasesView.js:16`, `tablesView.js:45`, `designerView.js:97` | `badge--${engine}` (class) | `state.session.db` dari localStorage |
| `authView.js:85` | `${getApiBaseUrl()}` | `localStorage['dbmanager.apiBaseUrl']` |
| `authView.js:135` | `${message}` | teks respons API (`client.js:63-66` mengembalikan **body mentah** untuk respons non-JSON, mis. halaman error 502 Nginx) |
| `serverSettings.js:17` | `value="${getApiBaseUrl()}"` (keluar dari atribut) | localStorage |
| `designerView.js:295` | `left:${pos.x}px; top:${pos.y}px` | `localStorage['dbmanager.designerLayout.<db>']` |
| `modal.js:57` | `<div>${message}</div>` | parameter pemanggil (saat ini semua pemanggil sudah escape, tetapi API-nya rawan salah pakai) |

Contoh sink (disimulasikan secara logika, bukan di browser): menyimpan `{"user":"<img src=x onerror=alert(1)>","db":"sqlite","host":"h","port":0}` pada kunci `dbmanager.session` akan mengeksekusi skrip begitu dashboard dirender.

**Mengapa tetap Medium.** Prasyaratnya nyata (skrip lain di origin yang sama, aplikasi tetangga pada origin bersama seperti `/thorix/`, ekstensi, atau respons yang dikendalikan penyerang lewat L-07), tetapi dampaknya besar: skrip di origin ini dapat memanggil seluruh API dengan cookie `HttpOnly` korban (HttpOnly tidak menghentikan `fetch` dari halaman itu sendiri), yaitu kendali penuh atas database. **Tidak ada CSP** sebagai lapis pertahanan kedua (L-03).

**Rekomendasi.**

- Escape semua interpolasi, atau bangun DOM dengan `textContent`/`el()`; buat tagged-template `html\`...\`` yang auto-escape agar escape tidak bergantung pada disiplin manual.
- Validasi data dari `localStorage` saat dibaca: `db ∈ {sqlite, mysql, postgresql}`, `Number.isFinite(pos.x)`, dan seterusnya.
- Ubah `confirmDialog({ message })` menjadi `messageText` (di-escape di dalam) atau namai `messageHtml` secara eksplisit.
- Pasang CSP ketat (halaman ini tidak memakai skrip inline; favicon memakai `data:`):

```
Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline';
  img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'
```

---

### 🟡 M-07 — `parents[3]` salah: folder `sql/` berada di luar direktori proyek

| | |
| :--- | :--- |
| **CWE** | CWE-668 (Exposure of Resource to Wrong Sphere) |
| **Status bukti** | ✅ |
| **Lokasi** | `backend/services/pydatabase.py:18-19` |

```python
DIREKTORI_DB: Path = Path(__file__).resolve().parents[3] / "sql"
DIREKTORI_DB.mkdir(parents=True, exist_ok=True)       # dieksekusi saat import
```

Berkas ada di `backend/services/pydatabase.py`, sehingga `parents[2]` adalah root proyek dan `parents[3]` adalah **induknya**. Hasil uji:

```
DIREKTORI_DB = /tmp/sql   |   root proyek = /tmp/dbm_test
```

Dampak:

- File `.db` tersimpan di luar proyek, sedangkan README (dan struktur proyeknya) menyebut `sql/` di dalam proyek.
- Bila proyek berada di `/var/www/DBManager`, data disimpan ke `/var/www/sql`: bisa berbagi folder dengan aplikasi lain (yang `.db`-nya lalu ikut terdaftar, terbaca, dan **terhapus** lewat C-01), berada di bawah web-root/jalur backup yang tak dikira, atau memicu `PermissionError` saat import bila induknya tidak dapat ditulis.
- Efek samping `mkdir` pada saat import (juga ketika dijalankan oleh alat lain yang meng-import modul).

**Rekomendasi.** Gunakan `parents[2]` atau, lebih baik, direktori yang dikonfigurasi eksplisit:

```python
DIREKTORI_DB = Path(os.getenv("SQLITE_DIR", Path(__file__).resolve().parents[2] / "sql")).resolve()

def ensure_sqlite_dir() -> None:            # panggil dari lifespan, bukan saat import
    DIREKTORI_DB.mkdir(mode=0o700, parents=True, exist_ok=True)
```

Pastikan folder dimiliki user non-root, bukan symlink, dan di luar web-root.

---

### 🟡 M-08 — Input tanpa batas ukuran

| | |
| :--- | :--- |
| **CWE** | CWE-770 |
| **Status bukti** | ✅ |
| **Lokasi** | `schemas/auth.py:19`, `main.py:97-108`, `schemas/table.py` (`dict[str, Any]`), `services/pytable.py:145-155` |

`password: str = Field(default="")` tidak punya `max_length`, dan middleware login membaca **seluruh body** ke memori sebelum validasi. Hasil uji:

```
[J] signin dengan password 3 MB: 200 | panjang Set-Cookie: 5333730 karakter
```

Server menerima, mengenkripsi, menandatangani, dan mengirim header `Set-Cookie` sebesar 5,3 MB. Browser akan membuang cookie > ~4 KB sehingga login tampak berhasil namun semua request berikutnya `401`. Biaya CPU/memori dibayar server di setiap percobaan.

Tidak ada batas pada `where`, `data`, `update_values`, `columns_def` (jumlah kunci), dan `/table/content` (limit 1000 baris tanpa pemotongan isi sel) menghasilkan respons dengan ukuran tak terbatas.

**Rekomendasi.** `password: str = Field(max_length=512)`; `client_max_body_size 256k;` di Nginx; validator jumlah kunci (`columns_def` ≤ 200, `data`/`update_values`/`where` ≤ 500); potong nilai sel panjang (mis. 10 ribu karakter) di server; tolak penerbitan cookie bila `len(token) > 3500` (atau pakai sesi server-side, M-04).

---

### 🔵 L-01 — Regex validasi memakai `$`: nama berakhiran newline lolos

| | |
| :--- | :--- |
| **CWE** | CWE-185 (Incorrect Regular Expression), CWE-20 |
| **Status bukti** | ✅ |
| **Lokasi** | `services/pydatabase.py:16, 23` |

`_IDENTIFIER_RE.match(name)` dengan pola `^...$`: di Python, `$` cocok juga **sebelum newline di akhir string**.

```
validate_db_name('abc')      -> 'abc'
validate_db_name('abc\n')    -> 'abc\n'        <- lolos dan dikembalikan apa adanya
create sqlite db 'nl\n'      -> 200, terbentuk file bernama "nl\n.db"
create table 't\n'           -> 200, tetapi daftar tabel menampilkan 't'; operasi berikutnya
                                pada 't\n' gagal (InvalidRequestError → 500)
```

Penyebabnya berlapis: `IdentifierPreparer` SQLAlchemy memakai pola `^[A-Z0-9_$]+$` yang juga menoleransi newline akhir, sehingga nama itu **tidak di-quote** dan DB memperlakukan newline sebagai spasi. Hasilnya dua nama berbeda yang mengacu ke objek yang sama, ditambah file/tabel "yatim".

Saat ini **tidak dapat dieksploitasi menjadi SQL injection** (hanya satu karakter `\n` yang bisa ditambahkan), tetapi regex ini adalah *satu-satunya* penghalang sebelum string f-string DDL seperti ``CREATE DATABASE IF NOT EXISTS `{self.db_name}` `` (`pydatabase.py:86, 98, 154, 167`). Perbandingan daftar proteksi (`"mysql\n"` tidak ada di `_PROTECTED_MYSQL_DBS`) juga jadi tidak konsisten. Identifier yang di-quote membuatnya tidak bisa menembus proteksi sekarang, tetapi ini rapuh.

**Rekomendasi.** `_IDENTIFIER_RE.fullmatch(name)` (atau `\Z`), dan tetap quote identifier memakai `dialect.identifier_preparer.quote()` di semua DDL, bukan f-string manual.

---

### 🔵 L-02 — Endpoint "baca" membuat file `.db` baru

| | |
| :--- | :--- |
| **CWE** | CWE-770 |
| **Status bukti** | ✅ |
| **Lokasi** | `services/pytable.py:67-71` (`GetEngine.sqlite`) |

```
[F] POST /table/list {"db_name":"hantu_baca_saja"} -> 200 | file baru: {'hantu_baca_saja.db'}
```

SQLite membuat file saat dibuka. Endpoint `list/structure/content` dengan nama sembarang akan membuat file baru, sehingga daftar database tercemar dan, dipadukan dengan C-01 + H-02, disk/inode bisa diisi tanpa batas.

**Rekomendasi.** Untuk operasi selain `create`, periksa `Path.exists()` atau buka dengan mode baca-tulis tanpa-buat: `sqlite+aiosqlite:///file:{path}?mode=rw&uri=true`.

---

### 🔵 L-03 — `/docs`, `/openapi.json` terbuka; tanpa header keamanan

| | |
| :--- | :--- |
| **CWE** | CWE-200, CWE-693, CWE-1021 |
| **Status bukti** | ✅ |
| **Lokasi** | `main.py:37-40` |

```
[I1] /docs tanpa login:          200
[I2] /openapi.json tanpa login:  200 (23 path)
[I3] CSP / X-Frame-Options / X-Content-Type-Options / HSTS / Referrer-Policy / Cache-Control: semuanya tidak ada
```

Skema API lengkap terbuka bagi siapa pun (membantu rekognisi). Tanpa `frame-ancestors`/`X-Frame-Options`, clickjacking hanya tertahan oleh `SameSite=Strict`. Respons berisi data database tanpa `Cache-Control: no-store`.

**Rekomendasi.** `FastAPI(docs_url=None, redoc_url=None, openapi_url=None)` di produksi (atau lindungi dengan autentikasi); middleware header: `Content-Security-Policy` (lihat M-06), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` untuk `/auth`, `/database`, `/table`, `X-Frame-Options: DENY`.

---

### 🔵 L-04 — Proteksi DB sistem tidak konsisten; konfirmasi hanya di sisi klien; `WITH (FORCE)`

| | |
| :--- | :--- |
| **Status bukti** | 🔍 |
| **Lokasi** | `services/pydatabase.py:14-15, 149-170`, `modal.js:49-111` |

- Daftar `_PROTECTED_*` hanya dicek pada **drop database**. Endpoint tabel menerima `db_name` seperti `mysql` atau `information_schema` tanpa pembatasan (`POST /table/drop {"db_name":"mysql","table_name":"user"}` lolos validasi; ditolak/diizinkan hanya oleh hak akses akun DB).
- "Ketik nama untuk melanjutkan" hanya ada di JavaScript. Panggilan API langsung tidak dimintai konfirmasi apa pun.
- PostgreSQL: `DROP DATABASE ... WITH (FORCE)` **memutus paksa semua sesi lain** yang sedang memakai database tersebut (PG 13+).
- SQLite tidak punya perlindungan sama sekali.

**Rekomendasi.** Blokir operasi tulis ke skema sistem di semua endpoint tabel (`mysql`, `information_schema`, `performance_schema`, `sys`, `pg_catalog`); wajibkan field `confirm_name` yang dicocokkan di backend untuk `drop`, `clear`, dan `delete database`; jadikan `FORCE` opt-in eksplisit.

---

### 🔵 L-05 — Tanpa audit log; logging via `print`

| | |
| :--- | :--- |
| **CWE** | CWE-778 |
| **Status bukti** | 🔍 |
| **Lokasi** | `main.py:21-26, 78-84` |

Tidak ada catatan siapa (user@host), dari IP mana, dan kapan melakukan login atau operasi destruktif (drop, clear, delete, update). `print` dari 4 worker bercampur tanpa struktur. Baris `[INTERNAL ERROR]` memuat `repr(exc)` yang dapat berisi host/port internal (terlihat pada uji S1), jadi log harus diperlakukan sensitif.

**Rekomendasi.** Pakai modul `logging` (JSON) dengan request-id, dan buat *audit event* untuk login sukses/gagal serta semua operasi tulis/destruktif (user, host, IP, DB, tabel, jumlah baris). Jangan pernah mencatat password atau cookie.

---

### 🔵 L-06 — CORS: `allow_credentials=True` dengan origin dari env tanpa validasi

| | |
| :--- | :--- |
| **CWE** | CWE-942 |
| **Status bukti** | ✅ (perilaku Starlette pada konfigurasi `*`); konfigurasi default aman |
| **Lokasi** | `main.py:44-55` |

Konfigurasi bawaan aman: preflight dari origin asing ditolak (`400`, tanpa `Access-Control-Allow-Origin`). Namun `ALLOWED_ORIGINS` dibaca dari env tanpa validasi, dan solusi "asal jalan" yang umum adalah `*`. Hasil uji dengan `allow_origins=["*"] + allow_credentials=True`:

```
simple + cookie  -> ACAO: https://evil.example | ACAC: true
preflight+cookie -> ACAO: https://evil.example | ACAC: true | 200
```

Starlette **memantulkan origin apa pun** bersama izin kredensial. Untuk saat ini `SameSite=Strict` meredam dampaknya, tetapi itu satu-satunya penahan.

**Rekomendasi.** Tolak `*` dan origin non-HTTPS saat startup; batasi `allow_headers=["Content-Type"]`.

---

### 🔵 L-07 — Base URL API dapat diubah dari UI tanpa validasi

| | |
| :--- | :--- |
| **CWE** | CWE-20 |
| **Status bukti** | 🔍 |
| **Lokasi** | `config.js:10-18`, `serverSettings.js:10-39`, `client.js:35-61`, `authView.js:111-139` |

Tombol "Server"/"Ubah" menyimpan URL apa pun ke `localStorage`, dan seluruh request (termasuk **form login dengan password database**) dikirim ke sana dengan `credentials: 'include'`. Seseorang yang diperdaya mengubah URL (atau skrip yang menulis `localStorage`, lihat M-06) mengirim kredensial DB ke server penyerang dan dapat mengirim balik HTML (M-06, `authView.js:135`). Karena cookie memakai `SameSite=Strict`, fitur ini praktis hanya berfungsi untuk origin yang satu-situs, jadi manfaatnya kecil dibanding risikonya.

**Rekomendasi.** Hapus fitur ini di build produksi, atau batasi ke allowlist/same-origin, tampilkan peringatan saat origin berbeda, dan escape nilainya (M-06).

---

### 🔵 L-08 — Pesan `ValueError` apa pun dikirim apa adanya ke klien

| | |
| :--- | :--- |
| **CWE** | CWE-209 |
| **Status bukti** | ✅ |
| **Lokasi** | `main.py:62-65`, `services/pytable.py:48` |

`@app.exception_handler(ValueError)` membalas `str(exc)` untuk **setiap** `ValueError` di proses, termasuk yang berasal dari pustaka (`PydanticSerializationError` adalah turunan `ValueError`):

```
[H] BLOB non-UTF8: 400 {"message":"Error serializing to JSON: invalid utf-8 sequence of 1 bytes from index 0"}
```

`coerce_value` juga memantulkan nilai masukan dan teks pengecualian Python. Bocoran detail implementasi memudahkan rekognisi dan, karena pesan dirender ke HTML di `authView.js`, memperbesar dampak M-06.

**Rekomendasi.** Buat `class AppError(Exception)` untuk pesan yang memang untuk pengguna; biarkan `ValueError` biasa jatuh ke handler 500 generik.

---

### ⚪ I-01 — Manajemen dependensi

- `requirements.txt` **tanpa pin versi/hash** dan tanpa lock file: build tidak reproducible dan tidak dapat diaudit.
- **`greenlet` tidak ada.** SQLAlchemy 2.1.10 gagal di-import dengan *"The SQLAlchemy asyncio module requires that the Python 'greenlet' library is installed"* ✅ (terjadi saat uji; di versi/platform lain `greenlet` mungkin ikut terpasang otomatis, sehingga bug ini muncul acak). `sqlalchemy` sendiri tidak dideklarasikan eksplisit, hanya tertarik lewat `sqlmodel`.
- `sqlmodel` **tidak di-import di mana pun**; `types-PyJWT` hanya stub pengetikan (dev-only).
- `jinja2` hanya dipakai untuk menyajikan satu `index.html` statis (nama template konstan, jadi tidak ada SSTI); `FileResponse` cukup dan mengurangi dependensi.
- `pip-audit -r requirements.txt` pada 16 Des 2026: **"No known vulnerabilities found"** (versi terbaru saat itu; hanya valid pada tanggal tersebut).

**Rekomendasi.** `pip-compile --generate-hashes` (atau `uv lock`), deklarasikan `sqlalchemy[asyncio]` eksplisit, hapus paket tak terpakai, jalankan `pip-audit` + Dependabot/Renovate di CI.

### ⚪ I-02 — Higiene repositori

- Folder `__pycache__/*.pyc` ikut ter-commit. Sudah diverifikasi **konsisten dengan source** (tidak ada kode tersembunyi), tetapi tetap sebaiknya dibuang dan dimasukkan `.gitignore`.
- `frontend/frontend.zip` (46 KB) adalah **salinan lama frontend**; 10 file berbeda dari versi aktif (mis. `modal.js`, `toast.js`, `tablesView.js`, `client.js`). Tidak disajikan web (`GET` → 404 ✅), namun berisiko tercampur/terkirim dan membingungkan. Hapus.
- `backend/api/__ini__.py` (typo; seharusnya `__init__.py`); `backend/core`, `backend/schemas`, `backend/services` tanpa `__init__.py` (bergantung pada namespace package implisit yang bisa tertimpa paket `backend` lain di `sys.path`).
- `api/auth.js` memuat `signUp` → `/auth/signup` yang tidak ada di backend (kode mati / komentar usang).
- README menyebut lisensi MIT tetapi tidak ada berkas `LICENSE`; tidak tampak `.gitignore`/`.dockerignore` (risiko `.env` dan `sql/*.db` ikut ter-commit).

### ⚪ I-03 — Ketidaksesuaian README ↔ kode

| README / komentar | Kenyataan |
| :--- | :--- |
| "Rate Limiting … perlindungan otomatis terhadap brute-force login dan penyalahgunaan API" | Batas default tidak aktif; batas login bisa dilewati (H-02) |
| Struktur proyek: `sql/` di dalam proyek | Dibuat di induk proyek (M-07) |
| SQLite: "isi port `0`" | `0` ditolak validator → HTTP 422 (bagian 7) |
| `HTTPS_ONLY` dijelaskan | Tidak ada di `.env.example`; default `false` (M-03) |
| "Database sistem … dilindungi dari penghapusan" | Hanya pada drop database, bukan operasi tabel (L-04) |
| "Indeks `fulltext`, `spatial`" | Keduanya hanya membuat indeks biasa (bagian 7) |
| `dashboardView.js:104` "engine lain … akan gagal (401)" | Tidak ada pemisahan engine (C-01) |

### ⚪ I-04 — Triase hasil `bandit`

| Temuan bandit | Lokasi | Penilaian |
| :--- | :--- | :--- |
| B104 bind semua antarmuka (Medium) | `main.py:127` | **Valid** → M-03 |
| B608 SQL string-based (Medium, confidence rendah) | `pytable.py:257` | Praktis *false positive* (identifier di-quote dan divalidasi), tetapi bergantung pada perbaikan L-01 |
| B107 password default `''` (Low) | `pydatabase.py:54`, `pytable.py:53` | *False positive* (nilai bawaan kosong, bukan rahasia) |
| B110 try/except/pass (Low) | `main.py:106`, `pytable.py:260` | `main.py:106` menelan semua error pada middleware yang terkait H-02(b); `pytable.py:260` sebaiknya dipersempit ke `OperationalError` |

---

## 6. Hal yang Sudah Baik

- **Tidak ada SQL injection yang ditemukan.** Nilai `where/insert/update` lewat SQLAlchemy Core dengan parameter terikat, nama kolom diperiksa terhadap hasil refleksi tabel (`col_name not in table.c`), tipe `ALTER` pakai whitelist regex, dan DDL memakai `identifier_preparer.quote()`. Tidak ada endpoint SQL mentah.
- JWT: algoritma di-pin (`algorithms=["HS256"]`), klaim `type` diperiksa, `exp` dipasang; cookie `HttpOnly` + `SameSite=Strict`.
- **CSRF klasik tertutup:** body JSON dengan `Content-Type: text/plain` ditolak (`422`) ✅, ditambah `SameSite=Strict`.
- Preflight CORS dari origin asing pada konfigurasi bawaan ditolak ✅.
- **Path traversal ke file statis gagal** pada 6 varian uji (`/assets/../main.py`, `%2e%2e`, `..%2f`, dst.) ✅; `.env`, `sql/`, dan `frontend.zip` tidak tersaji ✅.
- Penghapusan file SQLite memakai `resolve()` + pemeriksaan direktori induk; identifier dibatasi 63 karakter.
- Respons 500 generik (tanpa stack trace) dan `update/delete` mewajibkan `where` tidak kosong.
- Frontend memakai `escapeHtml` konsisten untuk data berasal dari database (nama, sel, atribut `data-*`).
- Konfirmasi ketik-nama untuk aksi destruktif di UI, dan README memuat catatan keamanan yang jujur.
- Tidak ada rahasia yang di-hardcode; `.pyc` tidak menyembunyikan kode tambahan ✅; `pip-audit` bersih pada tanggal audit.

---

## 7. Bug Fungsional yang Berdampak pada Integritas / Ketersediaan

| # | Bug | Bukti | Saran |
| :--- | :--- | :---: | :--- |
| B-01 | **Login SQLite lewat UI mustahil.** UI mengirim `port: 0` (`authView.js:120`), backend menolak `ge=1` → `422 Input should be greater than or equal to 1`. README menyuruh mengisi 0. | ✅ | `ge=0`/abaikan port untuk SQLite; UI tidak mengirim `port` |
| B-02 | Semua error DB (password salah, duplikat key, FK, izin) menjadi `500 "Terjadi kesalahan internal"`. Admin tidak tahu penyebabnya. | ✅ | Petakan `OperationalError`→401/502, `IntegrityError`→409 dengan pesan yang disanitasi |
| B-03 | Satu kolom **BLOB/non-UTF-8** membuat seluruh `/table/content` gagal (`400 Error serializing to JSON`). Tabel tak dapat dibuka di UI. | ✅ | Kirim `<BLOB n bytes>` atau base64 |
| B-04 | Tabel tidak ada → `metadata.reflect(only=[...])` melempar `InvalidRequestError` → 500, bukan pesan "tidak ditemukan" (cek `ValueError` di bawahnya tidak pernah tercapai). | ✅ (terlihat di log) | Pakai `inspect(conn).has_table()` lebih dulu |
| B-05 | `Create.postgresql` menangkap **semua** `ProgrammingError` dan menjawab "sudah ada" (termasuk *permission denied*). | 🔍 | Periksa SQLSTATE `42P04` saja |
| B-06 | Indeks `fulltext`/`spatial` hanya membuat indeks biasa (`is_idx` mencakup keduanya); kolom bernama `id` **selalu** dipaksa primary key; tipe tak dikenal diam-diam menjadi `TEXT`. | ✅ (kode) | Tolak/tandai jelas; jangan mengubah pilihan pengguna diam-diam |
| B-07 | Whitelist tipe `ADD COLUMN` memuat `DATETIME` dan `DOUBLE`, yang bukan tipe PostgreSQL yang valid. | 🔍 | Petakan tipe per dialek |
| B-08 | Modal Edit mengirim semua kolom; string kosong → `NULL`; BIGINT > 2⁵³ rusak (lihat M-05). | 🔍 | Kirim hanya kolom yang berubah |
| B-09 | Pratinjau hapus-baris dipotong **setelah** di-escape (`tablesView.js:730-734`) sehingga entitas HTML bisa terpotong (`&am`…). | 🔍 | Potong dulu, baru escape |
| B-10 | Designer: nama tabel FK berisi newline membuat `querySelector` melempar (`cssAttrEscape` tak menangani); tabel bernama `__proto__` (lolos regex) mengubah prototipe objek posisi. | 🔍 | Gunakan `CSS.escape` dan `Map` |

---

## 8. Peta Jalan Perbaikan

| Prioritas | Aksi | Temuan | Perkiraan upaya |
| :--- | :--- | :--- | :--- |
| **P0 — segera** | Jangan expose ke internet. Bind `127.0.0.1`, firewall port 2606, pasang Basic-Auth/VPN/IP-allowlist di Nginx. Buat `SECRET_KEY` baru (≥ 64 hex, **bukan placeholder**). Set `HTTPS_ONLY=true`. Cadangkan folder SQLite. | C-01, M-02, M-03 | < 1 jam |
| **P1 — minggu ini** | Verifikasi kredensial saat sign-in + pemisahan engine; allowlist host + timeout koneksi; daftarkan `SlowAPIMiddleware`, hapus bypass `username`, pindah ke Redis. | C-01, H-01, H-02, M-01 | 1–3 hari |
| **P2 — bulan ini** | Sesi server-side (revokasi, tanpa password di cookie); perbaiki `parents[3]` + direktori terkonfigurasi; batas ukuran input; guard hapus/ubah massal + presisi BIGINT; semua sink XSS + CSP + header keamanan. | M-04, M-07, M-08, M-05, M-06, L-03 | 3–6 hari |
| **P3 — berkelanjutan** | `fullmatch` + quote DDL; audit log; proteksi skema sistem + konfirmasi sisi server; pin dependensi + CI (`bandit`, `pip-audit`); bersihkan repo; perbaiki README; tambahkan tes regresi (lampiran B). | L-01…L-08, I-01…I-04, B-01…B-10 | 2–4 hari |

---

## 9. Lampiran

### A. Ringkasan hasil pengujian dinamis

| Kode | Uji | Hasil |
| :--- | :--- | :--- |
| 1 | Placeholder `SECRET_KEY` vs cek panjang | 43 karakter → **lolos** |
| 2 | `/auth/signin` dengan kredensial karangan (SQLite) | 200, cookie diterbitkan |
| 3 | `/auth/signin` dengan `port: 0` | 422 |
| 4 | create/insert/read/list/delete SQLite dengan cookie tadi | semua sukses |
| 5 | Akses tanpa cookie | 401 |
| 6 / F | `/table/list` pada DB yang belum ada | 200, file `.db` baru dibuat |
| A | Payload JWT terbaca; dekripsi `pw`; token palsu | semua berhasil dengan kunci placeholder |
| B | Rate limit login: 8× user sama / 30× dengan `username` acak | `{200:5, 429:3}` / `{200:30}` |
| C | 150× GET `/database/show/sqlite` | `{200:150}` |
| D | Cookie lama sesudah logout | 200 (masih valid) |
| E | `validate_db_name('abc\n')` / buat DB `nl\n` | lolos / file `nl\n.db` terbentuk |
| G | "Hapus satu baris" pada 3 baris identik | 3 baris terhapus |
| H | Tabel dengan BLOB non-UTF-8 | 400 `Error serializing to JSON` |
| I | `/docs`, `/openapi.json`, header keamanan | terbuka / semua header hilang |
| J | Password 3 MB | 200, `Set-Cookie` 5.333.730 karakter |
| K | Preflight origin asing (konfigurasi bawaan) | 400, tanpa ACAO |
| K′ | CORS `*` + credentials (uji terpisah) | origin dipantulkan + `ACAC: true` |
| L | POST JSON dengan `Content-Type: text/plain` | 422 |
| S1–S2 | Port tertutup MySQL/PG | 500 generik, 0,06 s / 0,02 s |
| S3 | Server TCP yang diam | menggantung > 25 s (tanpa timeout) |
| S4 | asyncpg `host='/tmp'` vs hostname | `FileNotFoundError` vs `gaierror` |
| T | 6 varian traversal / file sensitif | semua 404 |
| pyc | Bandingkan `.pyc` dengan `.py` | konsisten, tanpa kode tersembunyi |

### B. Sketsa tes regresi (pytest) untuk mencegah temuan kembali

```python
# tests/test_security_regression.py
def test_signin_rejects_wrong_credentials(client):                      # C-01
    r = client.post("/auth/signin", json={"user": "x", "password": "salah", "db": "mysql", "host": "localhost"})
    assert r.status_code == 401

def test_sqlite_requires_admin_session(client):                         # C-01
    assert client.get("/database/show/sqlite").status_code == 401

def test_mysql_session_cannot_use_sqlite_endpoints(mysql_client):       # C-01 (pemisahan engine)
    assert mysql_client.get("/database/show/sqlite").status_code == 403

def test_host_allowlist(client):                                        # H-01
    for bad in ["10.0.0.5", "/var/run/postgresql", "169.254.169.254", "evil.example"]:
        r = client.post("/auth/signin", json={"user": "x", "password": "y", "db": "postgresql", "host": bad})
        assert r.status_code in (401, 422)

def test_login_ratelimit_not_bypassable(client):                        # H-02
    codes = [client.post("/auth/signin", json={"user": "root", "username": f"r{i}", "password": "p",
                                               "db": "sqlite", "host": "h"}).status_code for i in range(12)]
    assert 429 in codes

def test_default_ratelimit_applies(authed_client):                      # H-02
    assert 429 in [authed_client.get("/database/show/sqlite").status_code for _ in range(100)]

def test_logout_revokes_session(client, creds):                         # M-04
    client.post("/auth/signin", json=creds); old = client.cookies["access_token"]; client.post("/auth/logout")
    client.cookies.set("access_token", old)
    assert client.get("/database/show/sqlite").status_code == 401

def test_placeholder_secret_rejected(monkeypatch):                      # M-02
    monkeypatch.setenv("SECRET_KEY", "ganti_dengan_64_karakter_hex_acak_yang_kuat")
    with pytest.raises(RuntimeError): importlib.reload(auth_service)

def test_sqlite_dir_inside_project():                                   # M-07
    assert DIREKTORI_DB.parent == PROJECT_ROOT

@pytest.mark.parametrize("name", ["abc\n", "a b", "../x", "x;y"])       # L-01
def test_identifier_rejects(name):
    with pytest.raises(ValueError): validate_db_name(name)

def test_delete_row_refuses_multi_match(authed_client, dup_table):      # M-05
    r = authed_client.request("DELETE", "/table/row", json={**dup_table, "where": {"nama": "sama"}})
    assert r.status_code == 400 and rows_count(dup_table) == 3
```

### C. Ringkasan alat otomatis

- **bandit** (backend + `main.py`): 6 temuan (2 Medium, 4 Low), triase di I-04.
- **pip-audit** (`requirements.txt`, versi terbaru saat audit): *No known vulnerabilities found*.
- Versi uji: Python 3.12.3, FastAPI 0.168.1, Starlette 1.10.0, Uvicorn 0.57.0, SQLAlchemy 2.1.10, Pydantic 2.14.4, PyJWT 2.15.1, cryptography 51.0.1, slowapi 0.1.10, aiosqlite 0.22.1.

### D. Berkas yang ditinjau

`main.py`, `requirements.txt`, `.env.example`, `README.md`, `backend/router.py`, `backend/api/v1/{auth,pydatabase,pytable}.py`, `backend/schemas/{auth,common,database,table}.py`, `backend/services/{auth,pydatabase,pytable}.py`, `backend/core/{enums,limiter}.py`, `frontend/__init__.py`, `frontend/index.html`, `frontend/assets/js/{app,config,state}.js`, `frontend/assets/js/api/{auth,client,database,table}.js`, `frontend/assets/js/ui/{helpers,icons,modal,serverSettings,toast}.js`, `frontend/assets/js/views/{authView,dashboardView,databasesView,designerView,tablesView}.js`, `frontend/frontend.zip` (dibandingkan dengan versi aktif), seluruh `__pycache__/*.pyc` (dibandingkan dengan source). Berkas CSS tidak ditinjau mendalam (tidak relevan untuk keamanan).

> **Catatan:** seluruh pengujian dilakukan pada salinan di lingkungan sandbox, dan semua PoC hanya merupakan permintaan HTTP sederhana terhadap aplikasi milik sendiri untuk memvalidasi temuan. Laporan ini adalah audit teknis, bukan jaminan ketiadaan celah lain. Disarankan menjalankan ulang pengujian setelah perbaikan, dan melakukan uji terhadap MySQL/PostgreSQL asli serta konfigurasi Nginx produksi.