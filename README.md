# Eksperimen PJU Skala Desa — Desa Bandingan, Kec. Bawang

Perencanaan sebaran lampu PJU + topologi jaringan untuk **satu desa** (Bandingan,
Kec. Bawang, Kab. Banjarnegara), mengikuti aturan teknis yang ditetapkan pengguna:
Permenhub PM 27/2018, SNI 7391:2008, PUIL 2011, skema meterisasi PLN P3.

## Mengapa perlu data tambahan

Layer jalan SIMTARU (dari `Noisesless/exposedland`) hanya memuat jalan
berklasifikasi — untuk Bandingan hanya 1 ruas arteri (0,26 km). Jalan
desa/lingkungan yang justru paling banyak dipasangi PJU tidak ada. Karena itu
jaringan dilengkapi **jalan OpenStreetMap** (`scripts/ambil_osm.py`, Overpass API)
yang dipotong terhadap batas desa: hasilnya 10,25 km jalan dalam desa
(59 bagian ruas: 3 arteri, 2 kolektor, 53 lokal, 1 lingkungan).

## Aturan yang diterapkan

| Kelas jalan | Tinggi tiang | Jarak | Penempatan | Lampu |
|---|---|---|---|---|
| Arteri (SIMTARU + OSM primary) | 10 m | 40 m (3–4×H, rentang 35–50) | Selang-seling (zig-zag) | 100 W |
| Kolektor (secondary/tertiary) | 8 m | 32 m (rentang 30–40) | Selang-seling | 70 W |
| Lokal (unclassified/residential) | 7 m | 28 m (rentang 25–35) | Satu sisi | 60 W |
| Lingkungan (service/track) | 6,5 m | 26 m (rentang 25–35) | Satu sisi | 40 W |

- **Densifikasi 50%** di simpangan (radius 30 m) dan tikungan tajam (belok ≥ 25°).
- **Penempatan selang-seling** — tidak ada dua lampu yang dipasang berhadapan:
  sepanjang satu jalan, tiang selalu bergantian kanan–kiri demi efisiensi
  penerangan; jarak antar lampu seragam mengikuti grid kelas jalan.
- **Panel PHB-PJU**: maks. 650 m jaringan per arah; isi panel — KWH meter P3,
  MCB/MCCB, kontaktor, timer astronomi/photocell, SPD; pembumian ≤ 5 Ω (PUIL).
- **Kabel TIC 2×10 mm²** (naik 2×16 bila drop > 5%); jatuh tegangan dihitung
  akumulatif per cabang dari panel (arus berkurang tiap lampu keluar).
- **Skema tagihan**: meterisasi (kWh riil, 11 jam/malam) dibandingkan dengan
  abonemen (12 jam/hari × 360 jam/bulan, flat per VA).
- Lampu simpangan dinaikkan ke 90 W; prioritas dari kawasan permukiman pola ruang.

## Hasil

| Indikator | Nilai |
|---|---|
| Jalan dalam desa | 10,25 km |
| Titik lampu | 383 (TINGGI 267 · SEDANG 105 · RENDAH 11) |
| Panel PHB-PJU | 41 (348 cabang kabel) — sebaran merata: 6–10 lampu/panel, median 10 |
| Daya terpasang | 23,9 kW (25,2 kVA) |
| Jaringan kabel | 13,18 km — drop maks. 0,61% (batas 5%) |
| Kabel naik kelas 2×16 | 0 panel |
| Investasi indikatif | Rp 6,13 M (tiang 4,98 M + panel 0,82 M + kabel 0,33 M) |
| Listrik meterisasi | Rp 138,9 jt/th (96,2 ribu kWh) |
| Listrik abonemen | Rp 157,4 jt/th — meterisasi hemat ± 12% |

Kandidat PJUTS: 0 panel (seluruh jaringan dalam/tepi permukiman).

## Struktur

```
pju-bandingan/
├── data_input/               # batas asli, pola ruang, sungai, arteri SIMTARU,
│                             #   jalan OSM, bangunan OSM
├── scripts/
│   ├── ambil_osm.py          # fetch jalan OSM (Overpass, 3 mirror, CA certifi)
│   ├── ambil_batas_asli.py   # ekstrak batas desa dari data lokal tataruang2
│   ├── ambil_bangunan_osm.py # fetch poligon bangunan OSM (Overpass)
│   ├── generate_pju_desa.py  # titik lampu + topologi panel/kabel/drop
│   ├── buat_peta.py          # peta interaktif 2D web/index.html
│   ├── buat_peta3d.py        # data 3D: DEM tile terrarium AWS + tekstur
│   │                         #   satelit/teknis ESRI
│   ├── harness3d.mjs         # smoke-test scene 3D (node, tanpa browser)
│   ├── cek_peta.mjs          # validasi peta 2D (node)
│   ├── cek_peta3d.mjs        # validasi peta 3D (node)
│   ├── buat_paket.py         # rakit paket_produksi/ (2D+3D satu port)
│   └── server_web.py         # server statis satu port untuk produksi
├── output/
│   ├── pju_bandingan.geojson # 383 titik + atribut (kelas, sisi, zona, panel_id…)
│   ├── panel_phb_pju.geojson # 41 panel PHB
│   ├── jaringan_kabel.geojson# 348 poliline cabang kabel
│   ├── ringkasan_titik.csv
│   ├── statistik.json
│   ├── dem.json              # cache grid DEM (94x61, tile terrarium z15)
│   └── dem_tiles/            # cache tile SRTM mentah
├── web/index.html            # peta interaktif 2D (data tertanam)
└── web3d/
    ├── index.html            # peta 3D (Three.js dari vendor repo)
    ├── app3d.js              # scene: relief, jalan, tiang+kerucut cahaya,
    │                         #   kabel, panel PHB, bangunan desa, pohon
    ├── vendor/               # three.min.js + OrbitControls.js (dari repo)
    └── data/                 # peta3d.json + tanah.jpg + basemap_teknis.jpg
                               #   (citra/teknis ESRI)
```

## Peta 3D

`web3d/index.html` merender eksperimen sebagai scene 3D berskala meter:

- **Relief nyata** — grid DEM 40 m dari tile terrarium AWS (SRTM, elevasi desa
  137–262 mdpl), exaggerasi bisa diatur 1–4×; permukaan bertekstur citra
  satelit ESRI (unduhan lokal, `data/tanah.jpg`).
- **Tiang sesuai standar** — tinggi tiang 6,5–10 m per kelas jalan; kepala lampu
  berwarna prioritas; **kerucut cahaya** (radius 7,5–14 m per kelas) menampilkan
  jejak iluminasi — bisa diskalakan lewat slider.
- **Kabel menggantung** — 86 cabang TIC antar tiang dengan sag sederhana.
- **Panel PHB-PJU** — kotak teal bersuar di malam hari; klik untuk spesifikasi.
- **Mode malam/siang**, auto-rotate, tangkapan layar, kompas utara.
- **Basemap teknis** (kartografi ESRI World Topo) bisa ditukar bolak-balik
  dengan citra satelit.
- **Bangunan desa 3D** dari poligon bangunan OSM (dipotong ke dalam batas,
  tinggi ± 3–4 m sesuai karakter permukiman desa).
- **Navigasi dua arah** dengan peta 2D: tombol "Peta 2D" membuka Leaflet map,
  tombol "Kembali ke Peta 3D" kembali ke sini.
- **Pohon asli** dari dataset 3D repo exposedland (173 pohon dalam area).

Jalankan ulang data 3D: `python scripts/buat_peta3d.py`
(DEM & tekstur di-cache; hapus `output/dem.json` / `web3d/data/tanah.jpg`
untuk mengunduh ulang). Server: `python -m http.server 8767 -d web3d`.

## Menjalankan ulang

```powershell
python scripts/ambil_osm.py            # sekali (atau saat jaringan OSM berubah)
python scripts/ambil_batas_asli.py     # sekali (butuh I:\tataruang2\data_mentah)
python scripts/ambil_bangunan_osm.py   # sekali (poligon bangunan OSM)
python scripts/generate_pju_desa.py    # generate titik + topologi
python scripts/buat_peta.py            # perbarui peta 2D
python scripts/buat_peta3d.py          # perbarui data 3D (DEM & tekstur di-cache)
node scripts/cek_peta.mjs              # validasi 2D (opsional)
node scripts/harness3d.mjs             # smoke-test 3D (opsional)
```

Server lokal: `python -m http.server 8766 -d I:\pjuplan\pju-bandingan\web`
lalu buka `http://127.0.0.1:8766/`. Peta juga bisa dibuka langsung dari file.

## Deploy ke server produksi

Port 8766/8767 hanya untuk pengembangan. Di produksi kedua peta dijadikan
**satu folder statis yang disajikan di satu port** — tidak butuh database,
backend, maupun CDN (Leaflet & three.js sudah dibawa di dalamnya).

```powershell
python scripts/buat_paket.py          # rakit -> paket_produksi/  (~2,1 MB)
```

Hasil paket:

```text
paket_produksi/
  index.html          peta 2D  (https://host/)
  vendor/             Leaflet
  3d/                 peta 3D  (https://host/3d/)
  server_web.py       server statis bawaan
  nginx-pju.conf      konfigurasi nginx (opsi B)
```

Link silang antar peta otomatis diubah menjadi relatif (peta 2D → `3d/`,
peta 3D → `../`), sehingga cukup satu domain.

### Cara menyajikan (pilih salah satu)

Panel hosting seperti **CloudPanel/cPanel/Plesk**: saat membuat situs pilih
tipe **Static** (bukan Node.js/PHP), lalu isi docroot (`htdocs/<domain>/`)
dengan isi `paket_produksi/` dan aktifkan SSL Let's Encrypt dari panel.

**A. Server bawaan (tanpa instalasi apa pun, Windows/Linux):**

```powershell
cd paket_produksi
python server_web.py --port 80 --host 0.0.0.0
```

**B. nginx (Linux VPS) — paling ringan, tanpa proses tambahan.** Konfigurasi
siap pakai ikut dalam paket (`nginx-pju.conf`):

```bash
# --- di komputer lokal: rakit & unggah ---
python scripts/buat_paket.py
Compress-Archive -Path paket_produksi/* -DestinationPath pju.zip -Force
scp pju.zip user@IP_VPS:/tmp/

# --- di VPS (Ubuntu/Debian) ---
sudo apt update && sudo apt install -y nginx unzip
sudo mkdir -p /var/www/pju-bandingan
sudo unzip -o /tmp/pju.zip -d /var/www/pju-bandingan
sudo cp /var/www/pju-bandingan/nginx-pju.conf /etc/nginx/sites-available/pju
sudo sed -i 's/pju.example.id/NAMA_DOMAIN_ANDA/' /etc/nginx/sites-available/pju
sudo ln -s /etc/nginx/sites-available/pju /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
sudo ufw allow 'Nginx Full'                      # bila ufw aktif
```

Buka `http://IP_VPS/` (peta 2D) dan `http://IP_VPS/3d/` (peta 3D).

HTTPS opsional (butuh domain yang sudah mengarah ke VPS):

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d NAMA_DOMAIN_ANDA
```

Pembaruan data berikutnya cukup ulangi `buat_paket.py` → unggah → unzip;
tidak ada layanan yang perlu di-restart (nginx hanya membaca file).

**C. Reverse proxy tetap dua layanan (bila tidak ingin rakit paket):**

```nginx
location /     { proxy_pass http://127.0.0.1:8766; }   # peta 2D
location /3d/  { proxy_pass http://127.0.0.1:8767/; }  # peta 3D (perhatikan garis miring)
```

Cara ini tetap butuh dua proses berjalan; cara A/B cukup satu folder salinan.

**D. Layanan systemd (Linux, dipakai bersama cara A):**

```ini
# /etc/systemd/system/pju-peta.service
[Unit]
Description=Peta PJU Desa Bandingan
After=network.target

[Service]
WorkingDirectory=/var/www/pju-bandingan
ExecStart=/usr/bin/python3 server_web.py --host 127.0.0.1 --port 8080
Restart=always

[Install]
WantedBy=multi-user.target
```

lalu `systemctl enable --now pju-peta` dan arahkan nginx (cara B/C) ke port 8080.

### Catatan jaringan

- **Peta dasar 2D** memuat tile dari internet (OSM/Esri/Carto). Peta 3D
  sepenuhnya lokal (tekstur basemap teknis ikut dalam paket).
- Jika server intranet tanpa internet, peta 2D tetap membuka (titik, panel,
  kabel tampil) hanya basemap kartografi yang kosong; gunakan basemap teknis
  di peta 3D sebagai dasar kerja.
- Buka port di firewall (80/443); di belakang HTTPS cukup proxy_pass ke satu port.

## Batasan & langkah survei

- Orientasi sisi tiang mengikuti arah digitasi, bukan kondisi lapangan.
- 0 titik JTR PLN tersedia dalam data — lokasi panel adalah usulan geometric
  (tengah segmen, snapped ke tiang); wajib survei trafo/JTR terdekat.
- Simpangan dideteksi dari geometri jaringan (endpoint & pertemuan ≤ 10 m);
  simpangan tak terpetakan di OSM bisa terlewat.
- Perlu verifikasi lapangan: pohon rindang, jembatan, drainase, jarak tempuh
  kabel aktual (bukan euclidean sepanjang jalan), dan jumlah lampu eksisting.
