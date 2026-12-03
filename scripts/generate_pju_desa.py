"""
Generator PJU skala DESA — Desa Bandingan, Kec. Bawang, Kab. Banjarnegara.

Sumber data:
  - SIMTARU via github.com/Noisesless/exposedland: batas desa, pola ruang
    (permukiman), sungai, arteri (transportasi_simtaru.geojson).
  - OpenStreetMap (scripts/ambil_osm.py): jalan desa/lingkungan/service —
    melengkapi SIMTARU yang hanya memuat jalan berklasifikasi.

Aturan (input pengguna):
  - Permenhub PM 27/2018 & SNI 7391:2008 — jarak = 3-4 x tinggi tiang:
      jalan lokal/lingkungan  H 6-7 m  -> 25-35 m, satu sisi
      jalan kolektor          H 7-9 m  -> 30-40 m, selang-seling
      jalan arteri            H 9-12 m -> 35-50 m, selang-seling zig-zag
      (tanpa lampu berhadapan — aturan pengguna: lampu selalu zig-zag
       kanan-kiri sepanjang jalan demi efisiensi penerangan)
  - Jarak diperapat 50% di simpangan & tikungan tajam (>25 derajat).
  - Panel PHB-PJU maks. 650 m jaringan per arah; 1 KWH meter per panel
    (meterisasi P3). Drop ujung maks. 5% (TIC 2x10, naik 2x16 bila lewat).

Output: pju_bandingan.geojson, panel_phb_pju.geojson, jaringan_kabel.geojson,
        ringkasan_titik.csv, statistik.json, konteks_peta.json.
"""

import csv
import heapq
import json
import math
import os
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data_input")
OUT = os.path.join(ROOT, "output")

# --- parameter eksperimen ---------------------------------------------------
KELAS_OSM = {
    "primary":        {"kode": "kolektor",    "watt": 70, "jarak": 32.0, "tinggi": 8.0,  "sisi": "staggered"},
    "secondary":      {"kode": "kolektor",    "watt": 70, "jarak": 32.0, "tinggi": 8.0,  "sisi": "staggered"},
    "tertiary":       {"kode": "kolektor",    "watt": 70, "jarak": 32.0, "tinggi": 8.0,  "sisi": "staggered"},
    "unclassified":   {"kode": "lokal",       "watt": 60, "jarak": 28.0, "tinggi": 7.0,  "sisi": "satu"},
    "residential":    {"kode": "lokal",       "watt": 60, "jarak": 28.0, "tinggi": 7.0,  "sisi": "satu"},
    "living_street":  {"kode": "lokal",       "watt": 60, "jarak": 28.0, "tinggi": 7.0,  "sisi": "satu"},
    "service":        {"kode": "lingkungan",  "watt": 40, "jarak": 26.0, "tinggi": 6.5,  "sisi": "satu"},
    "track":          {"kode": "lingkungan",  "watt": 40, "jarak": 26.0, "tinggi": 6.5,  "sisi": "satu"},
}
KELAS_SIMTARU = {"Jalan Arteri Primer": {"kode": "arteri", "watt": 100, "jarak": 40.0, "tinggi": 10.0, "sisi": "staggered"}}
NAMA_KELAS = {"arteri": "Arteri", "kolektor": "Kolektor", "lokal": "Lokal",
              "lingkungan": "Lingkungan/desa"}

# Offset tiang dari garis tengah jalan, per kelas. Penempatan selang-seling
# (zig-zag kiri-kanan, tak ada lampu berhadapan); jalan lokal/lingkungan satu
# sisi konsisten sepanjang rantai.
OFFSET_TIANG = {"arteri": 5.0, "kolektor": 4.0, "lokal": 3.0, "lingkungan": 2.3}
LEBAR_SETENGAH_3D = {"arteri": 4.0, "kolektor": 3.0, "lokal": 2.25, "lingkungan": 1.5}
ZONA_SIMPANG = 30.0         # radius diperapat di simpangan (skala desa)
ZONA_TIKUNGAN_DEG = 25.0
FAKTOR_DENSIFIKASI = 0.5
JARAK_PERTEMUAN = 10.0      # jarak antar-ruas dianggap bertemu
JUMLAH_SISI_SISIH = 1
MAKS_RUN_PANEL = 650.0
MIN_PART_M = 25.0           # buang potongan jalan terlalu pendek
FAKTOR_DAYA = 0.95
TEGANGAN = 220.0
R_LOOP_OHM_KM = {"2x10": 3.66, "2x16": 2.30}
DROP_MAKS_PCT = 5.0
JAM_NYALA = 11
JAM_ABONEMEN_BULAN = 360
HARGA_KWH = 1445.0
BIAYA_TITIK = 13_000_000.0
BIAYA_PANEL = 20_000_000.0
BIAYA_KABEL_PER_M = 25_000.0

# ---------------------------------------------------------------------------
# Geometri dasar
# ---------------------------------------------------------------------------
KX, KY = 111_320.0, 110_574.0


def kx_lat(lat):
    return KX * math.cos(math.radians(lat))


def haversine(a, b):
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 2 * 6_371_000 * math.asin(math.sqrt(h))


def panjang_garis(pts):
    return sum(haversine(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def titik_dalam_ring(x, y, ring):
    dalam = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            dalam = not dalam
        j = i
    return dalam


def siapkan_poligon(geom):
    t = geom["type"]
    if t == "Polygon":
        return [geom["coordinates"]]
    if t == "MultiPolygon":
        return geom["coordinates"]
    return []


def bbox_rings(rings):
    xs = [c[0] for c in rings]
    ys = [c[1] for c in rings]
    return (min(xs), min(ys), max(xs), max(ys))


class LayerPoligon:
    def __init__(self, geoms):
        self.items = []
        for geom in geoms:
            for poly in siapkan_poligon(geom):
                self.items.append((poly, bbox_rings(poly[0])))

    def dalam(self, lon, lat):
        for poly, bb in self.items:
            if bb[0] <= lon <= bb[2] and bb[1] <= lat <= bb[3]:
                if titik_dalam_ring(lon, lat, poly[0]):
                    return True
        return False


def muat(nama):
    with open(os.path.join(DATA, nama), encoding="utf-8") as f:
        return json.load(f)


def jarak_titik_ke_garis(p, pts):
    kx_ = kx_lat(p[1])
    px, py = p[0] * kx_, p[1] * KY
    best = float("inf")
    for i in range(len(pts) - 1):
        ax, ay = pts[i][0] * kx_, pts[i][1] * KY
        bx, by = pts[i + 1][0] * kx_, pts[i + 1][1] * KY
        vx, vy = bx - ax, by - ay
        L2 = vx * vx + vy * vy
        t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / L2))
        d = math.hypot(px - (ax + t * vx), py - (ay + t * vy))
        if d < best:
            best = d
    return best


def potong_ke_dalam(pts, layer_desa):
    """Pecah polyline jadi bagian-bagian yang berada di dalam desa."""
    bagian = []
    sekarang = []
    for i in range(len(pts) - 1):
        mid = ((pts[i][0] + pts[i + 1][0]) / 2, (pts[i][1] + pts[i + 1][1]) / 2)
        if layer_desa.dalam(*mid):
            if not sekarang:
                sekarang = [pts[i]]
            sekarang.append(pts[i + 1])
        elif sekarang:
            bagian.append(sekarang)
            sekarang = []
    if sekarang:
        bagian.append(sekarang)
    return [b for b in bagian if panjang_garis(b) >= MIN_PART_M]


def tandai_tikungan(pts, ambang_deg=ZONA_TIKUNGAN_DEG):
    flags = [False] * max(0, len(pts) - 1)
    if len(pts) < 3:
        return flags

    def arah(a, b):
        return (b[0] - a[0], b[1] - a[1])
    for i in range(1, len(pts) - 1):
        d1 = arah(pts[i - 1], pts[i])
        d2 = arah(pts[i], pts[i + 1])
        L1 = math.hypot(*d1)
        L2 = math.hypot(*d2)
        if L1 < 1e-12 or L2 < 1e-12:
            continue
        cos_t = max(-1.0, min(1.0, (d1[0] * d2[0] + d1[1] * d2[1]) / (L1 * L2)))
        if math.degrees(math.acos(cos_t)) >= ambang_deg:
            flags[i - 1] = True
            flags[i] = True
    return flags


def _indeks_segmen(cum, s):
    lo, hi = 0, len(cum) - 2
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if cum[mid] <= s:
            lo = mid
        else:
            hi = mid - 1
    return lo


def langkah_di(part, s_lokal):
    """Langkah lampu pada chainage lokal s: jarak kelas ruas, diperapat 50%
    di tikungan tajam (flag per segmen). Simpangan ditangani terpisah lewat
    pos lampu tambahan tepat di titik temu jalan."""
    jarak = part["kelas"]["jarak"]
    seg_i = _indeks_segmen(part["cum"], min(s_lokal, part["total"]))
    if part["flags"][seg_i]:
        return jarak * FAKTOR_DENSIFIKASI, "tikungan", seg_i
    return jarak, "normal", seg_i


def titik_di(part, s_lokal):
    """Interpolasi (lon, lat, dx, dy) pada chainage lokal s."""
    seg_i = _indeks_segmen(part["cum"], min(s_lokal, part["total"]))
    seg = part["cum"][seg_i + 1] - part["cum"][seg_i]
    t = 0.0 if seg < 1e-9 else (s_lokal - part["cum"][seg_i]) / seg
    a, b = part["pts"][seg_i], part["pts"][seg_i + 1]
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t,
            b[0] - a[0], b[1] - a[1])


# ---------------------------------------------------------------------------
# Topologi jaringan: rantai jalan -> panel PHB-PJU -> kabel & drop
# ---------------------------------------------------------------------------
def kunci_node(p, toleransi=15.0):
    """Kunci simpul jaringan (dedupe jarak dekat) via grid."""
    step = toleransi / 111_320.0
    return (round(p[1] / step), round(p[0] / step))


def bangun_rantai(parts):
    """Gabungkan potongan jalan jadi rantai maksimal melalui simpul bersama.

    Return: list rantai. Tiap rantai: {"urut": [(idx_part, maju: bool)],
            "total": panjang m}. Orientasi dipilih agar ujung bersambung.
    """
    node_of = []
    adjacency = defaultdict(list)
    for i, part in enumerate(parts):
        ka = kunci_node(part["pts"][0])
        kb = kunci_node(part["pts"][-1])
        node_of.append((ka, kb))
        adjacency[ka].append((i, "awal"))
        adjacency[kb].append((i, "akhir"))
    derajat = Counter()
    for ka, kb in node_of:
        derajat[ka] += 1
        derajat[kb] += 1
    terpakai = [False] * len(parts)

    def ujung_lain(i_part, dari_kunci):
        ka, kb = node_of[i_part]
        return kb if dari_kunci == ka else ka

    rantai = []
    urutan_mulai = ([n for n, d in derajat.items() if d == 1] + list(derajat.keys()))
    for mulai in urutan_mulai:
        for (p0, _) in adjacency[mulai]:
            if terpakai[p0]:
                continue
            terpakai[p0] = True
            urut = [(p0, node_of[p0][0] == mulai)]  # maju jika mulai == ujung awal
            kini = ujung_lain(p0, mulai)
            while derajat.get(kini, 0) == 2:
                lanjut = None
                for (pj, _) in adjacency[kini]:
                    if pj != urut[-1][0] and not terpakai[pj]:
                        lanjut = pj
                        break
                if lanjut is None:
                    break
                terpakai[lanjut] = True
                urut.append((lanjut, node_of[lanjut][0] == kini))
                kini = ujung_lain(lanjut, kini)
            rantai.append({"urut": urut})
    # panjang tiap rantai
    for r in rantai:
        total = 0.0
        for i, maju in r["urut"]:
            total += parts[i]["total"]
        r["total"] = total
    return rantai


def rantai_road(parts):
    """Kelompokkan potongan per JALAN (satu nama + kelas) dan urutkan jadi
    rantai berurutan ujung-ke-ujung.

    Unit penempatan lampu adalah jalan itu sendiri, bukan rantai jaringan
    (yang terpotong di simpang berderajat > 2): grid lampu jalan arteri harus
    menerus melewati sambungan antar-potongan, kalau tidak jarak lampu
    melompat di setiap sambungan.
    """
    kel = defaultdict(list)
    for i, p in enumerate(parts):
        kel[(p["nama"], p["kelas"]["kode"])].append(i)
    hasil = []
    for kunci in sorted(kel):
        sisa = set(kel[kunci])
        while sisa:
            i0 = min(sisa)
            urut = [(i0, True)]
            sisa.discard(i0)
            berubah = True
            while berubah:
                berubah = False
                # perpanjang ke depan: ujung terakhir rantai
                u = urut[-1]
                ujung = parts[u[0]]["pts"][-1] if u[1] else parts[u[0]]["pts"][0]
                for j in sorted(sisa):
                    cocok = None
                    if haversine(ujung, parts[j]["pts"][0]) <= JARAK_PERTEMUAN:
                        cocok = True
                    elif haversine(ujung, parts[j]["pts"][-1]) <= JARAK_PERTEMUAN:
                        cocok = False
                    if cocok is not None:
                        urut.append((j, cocok))
                        sisa.discard(j)
                        berubah = True
                        break
                if berubah:
                    continue
                # perpanjang ke belakang: ujung awal rantai
                u = urut[0]
                ujung = parts[u[0]]["pts"][0] if u[1] else parts[u[0]]["pts"][-1]
                for j in sorted(sisa):
                    cocok = None
                    if haversine(ujung, parts[j]["pts"][-1]) <= JARAK_PERTEMUAN:
                        cocok = True
                    elif haversine(ujung, parts[j]["pts"][0]) <= JARAK_PERTEMUAN:
                        cocok = False
                    if cocok is not None:
                        urut.insert(0, (j, cocok))
                        sisa.discard(j)
                        berubah = True
                        break
            hasil.append({"urut": urut})
    return hasil


def titik_terdekat(p, part):
    """(jarak_m, chainage_m) titik p ke polyline part, dalam meter lokal."""
    pts, cum = part["pts"], part["cum"]
    kx_ = kx_lat(sum(q[1] for q in pts) / len(pts))
    px, py = p[0] * kx_, p[1] * KY
    terbaik = (float("inf"), 0.0)
    for k in range(len(pts) - 1):
        ax, ay = pts[k][0] * kx_, pts[k][1] * KY
        bx, by = pts[k + 1][0] * kx_, pts[k + 1][1] * KY
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
        d = math.hypot(px - (ax + t * dx), py - (ay + t * dy))
        if d < terbaik[0]:
            terbaik = (d, cum[k] + t * (cum[k + 1] - cum[k]))
    return terbaik


def potong_segmen(a1, a2, b1, b2):
    """Irisan dua segmen (meter lokal) -> (titik, t_a, t_b) atau None."""
    kx_ = kx_lat((a1[1] + a2[1] + b1[1] + b2[1]) / 4)
    ax, ay = a1[0] * kx_, a1[1] * KY
    bx, by = a2[0] * kx_, a2[1] * KY
    cx, cy = b1[0] * kx_, b1[1] * KY
    ex, ey = b2[0] * kx_, b2[1] * KY
    r_x, r_y = bx - ax, by - ay
    s_x, s_y = ex - cx, ey - cy
    den = r_x * s_y - r_y * s_x
    if abs(den) < 1e-12:
        return None
    t = ((cx - ax) * s_y - (cy - ay) * s_x) / den
    u = ((cx - ax) * r_y - (cy - ay) * r_x) / den
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
        return ((ax + t * r_x) / kx_, (ay + t * r_y) / KY, t, u)
    return None


def sederhanakan(pts, toleransi_m=4.0):
    out = [pts[0]]
    for p in pts[1:]:
        if haversine(out[-1], p) >= toleransi_m:
            out.append(p)
    if out[-1] != pts[-1]:
        out.append(pts[-1])
    return out


def bulatkan_geom(geom, nd=6):
    def r(c):
        return (round(c[0], nd), round(c[1], nd))
    t = geom["type"]
    if t == "Polygon":
        return {"type": t, "coordinates": [[r(c) for c in ring] for ring in geom["coordinates"]]}
    if t == "MultiPolygon":
        return {"type": t, "coordinates": [[[r(c) for c in ring] for ring in poly] for poly in geom["coordinates"]]}
    if t == "LineString":
        return {"type": t, "coordinates": [r(c) for c in geom["coordinates"]]}
    return geom


# ---------------------------------------------------------------------------
def main():
    os.makedirs(OUT, exist_ok=True)

    # --- batas desa ---------------------------------------------------------
    batas = muat("batas_desa.geojson")
    layer_desa = LayerPoligon([ft["geometry"] for ft in batas["features"]])
    nama_desa = (batas["features"][0]["properties"].get("Nama_Desa_")
                 or batas["features"][0]["properties"].get("NAMOBJ") or "Bandingan")
    bb = bbox_rings([c for ft in batas["features"]
                     for poly in siapkan_poligon(ft["geometry"]) for ring in poly for c in ring])
    print(f"Desa: {nama_desa} | bbox {bb}")

    # --- permukiman ---------------------------------------------------------
    pola = muat("pola_ruang.geojson")
    perm_layer = LayerPoligon([ft["geometry"] for ft in pola["features"]
                               if "Permukiman" in (ft["properties"].get("NAMOBJ") or "")])
    print(f"Poligon permukiman: {len(perm_layer.items)}")

    # --- kumpulkan ruas -----------------------------------------------------
    parts = []

    def tambah(pts, kelas, nama, ruas, sumber):
        cum = [0.0]
        for i in range(1, len(pts)):
            cum.append(cum[-1] + haversine(pts[i - 1], pts[i]))
        parts.append({
            "kelas": kelas, "nama": nama, "ruas": ruas, "sumber": sumber,
            "pts": pts, "cum": cum, "total": cum[-1],
            "flags": tandai_tikungan(pts),
        })

    # arteri dari SIMTARU (sudah di dalam desa)
    sim = muat("transportasi_simtaru.geojson")
    for ft in sim["features"]:
        nama = ft["properties"].get("NAMOBJ", "")
        if nama not in KELAS_SIMTARU:
            continue
        geoms = ft["geometry"]["coordinates"] if ft["geometry"]["type"] == "MultiLineString" else [ft["geometry"]["coordinates"]]
        for pts in geoms:
            for bag in potong_ke_dalam(pts, layer_desa):
                tambah(bag, KELAS_SIMTARU[nama], nama, ft["properties"].get("REMARK", ""), "SIMTARU")

    # jalan OSM: potong ke dalam desa, klasifikasi, buang yang duplikat arteri
    osm = muat("jalan_osm.geojson")
    arteri_pts = [p for part in parts for p in part["pts"]]
    dibuang_duplikat = 0
    for ft in osm["features"]:
        hw = ft["properties"].get("highway", "")
        if hw not in KELAS_OSM:
            continue
        pts = ft["geometry"]["coordinates"]
        bagian = potong_ke_dalam(pts, layer_desa)
        if not bagian:
            continue
        if hw in ("primary", "secondary", "tertiary") and arteri_pts:
            sampel = bagian[0][::max(1, len(bagian[0]) // 10)]
            if min(jarak_titik_ke_garis(p, arteri_pts) for p in sampel) < 12.0:
                dibuang_duplikat += 1
                continue
        kelas = KELAS_OSM[hw]
        nama_jalan = ft["properties"].get("nama") or f"Jalan {hw}"
        for bag in bagian:
            tambah(bag, kelas, nama_jalan, hw, "OSM")
    print(f"Bagian jalan dalam desa: {len(parts)} | duplikat arteri dibuang: {dibuang_duplikat}")

    # buang potongan yang hampir seluruhnya menindih potongan lain jalan yang
    # sama (digitalisasi ganda OSM) — tumpang-tindih bikin lampu dobel berjejer
    def persen_tindih(pts_lain, pts_ini):
        sampel = pts_ini[::max(1, len(pts_ini) // 12)]
        dekat = sum(1 for p in sampel if jarak_titik_ke_garis(p, pts_lain) < 6.0)
        return dekat / max(1, len(sampel))

    sisa_parts = []
    dibuang_tindih = 0
    for part in parts:
        target = None
        for lain in sisa_parts:
            if part["nama"] == lain["nama"] and part["kelas"]["kode"] == lain["kelas"]["kode"]:
                if persen_tindih(lain["pts"], part["pts"]) > 0.7:
                    target = lain
                    break
        if target is None:
            sisa_parts.append(part)
        elif part["total"] <= target["total"]:
            dibuang_tindih += 1
        else:
            sisa_parts.remove(target)
            sisa_parts.append(part)
            dibuang_tindih += 1
    if dibuang_tindih:
        print(f"Potongan tumpang-tindih dibuang: {dibuang_tindih}")
    parts = sisa_parts
    print(f"Panjang total: {sum(p['total'] for p in parts) / 1000:.2f} km "
          f"| per kelas: {dict(Counter(p['kelas']['kode'] for p in parts))}")

    # --- simpangan: perpotongan nyata antar ruas -----------------------------
    # Satu entri chainage per titik pertemuan (ujung ruas menyentuh badan
    # ruas lain, atau segmen benar-benar berpotongan). Sampling 8-m yang lama
    # ikut menandai ruas yang sekadar BERPARALEL < 10 m -> rentetan lampu
    # 20 m sepanjang ruas paralel itulah yang membuat sebaran menggerombol.
    zona = defaultdict(list)
    for i in range(len(parts)):
        for j in range(len(parts)):
            if i == j:
                continue
            pi, pj = parts[i], parts[j]
            for uj in (pj["pts"][0], pj["pts"][-1]):
                d, chain = titik_terdekat(uj, pi)
                if d <= JARAK_PERTEMUAN:
                    zona[i].append(chain)
            for si in range(len(pi["pts"]) - 1):
                for sj in range(len(pj["pts"]) - 1):
                    hasil = potong_segmen(pi["pts"][si], pi["pts"][si + 1],
                                          pj["pts"][sj], pj["pts"][sj + 1])
                    if not hasil:
                        continue
                    _, _, t, u = hasil
                    zona[i].append(pi["cum"][si] + t * (pi["cum"][si + 1] - pi["cum"][si]))
                    zona[j].append(pj["cum"][sj] + u * (pj["cum"][sj + 1] - pj["cum"][sj]))
    # dua simpang dalam 12 m dihitung satu titik temu
    for i in list(zona):
        rapat = []
        for z in sorted(zona[i]):
            if not rapat or z - rapat[-1] >= 12.0:
                rapat.append(z)
        zona[i] = rapat
    print(f"Simpangan terdeteksi: {sum(len(v) for v in zona.values())}")

    # --- generate titik lampu ----------------------------------------------
    # Unit penempatan lampu = JALAN utuh (semua potongan satu nama+kelas
    # dirantai berurutan), bukan rantai jaringan yang terpotong di simpang —
    # grid lampu menerus melewati sambungan antar-potongan. Empat tahap per
    # jalan: grid rata -> tambal ruas pendek -> pos simpangan -> zig-zag
    # kiri-kanan global (tanpa lampu berhadapan).
    rantai_jalan = rantai_road(parts)
    rantai_list = bangun_rantai(parts)
    print(f"Rantai jalan (unit lampu): {len(rantai_jalan)} | Rantai jaringan: {len(rantai_list)}")
    lampu = []
    nomor = 0

    part_bbs = [
        (min(p[0] for p in pt["pts"]) - 0.0005, min(p[1] for p in pt["pts"]) - 0.0005,
         max(p[0] for p in pt["pts"]) + 0.0005, max(p[1] for p in pt["pts"]) + 0.0005,
         pt["pts"], LEBAR_SETENGAH_3D.get(pt["kelas"]["kode"], 2.25) + 0.6)
        for pt in parts
    ]

    def jarak_aman_jalan(plon, plat):
        """Jarak minimum (meter) titik ke tepi badan jalan manapun (negatif = masuk jalan)."""
        terdekat = 1e9
        for x0, y0, x1, y1, rpts, min_aman in part_bbs:
            if not (x0 <= plon <= x1 and y0 <= plat <= y1):
                continue
            d = jarak_titik_ke_garis((plon, plat), rpts) - min_aman
            if d < terdekat:
                terdekat = d
        return terdekat

    def tambah_lampu(part, idx_part, s_lokal, tanda, zona_name, rj, c_global):
        nonlocal nomor
        kelas = part["kelas"]
        lon, lat, dx, dy = titik_di(part, s_lokal)
        kx_ = kx_lat(lat)
        mx0, my0 = lon * kx_, lat * KY
        L = math.hypot(dx, dy)
        base_off = OFFSET_TIANG[kelas["kode"]]
        plon, plat = lon, lat
        tanda_pakai = tanda
        if L > 1e-12:
            nx, ny = dy / L, -dx / L
            kandidat = []
            for mult in (1.0, 1.35, 1.75):
                for sgn in (tanda, -tanda):
                    cx = (mx0 + sgn * nx * base_off * mult) / kx_
                    cy = (my0 + sgn * ny * base_off * mult) / KY
                    aman = jarak_aman_jalan(cx, cy)
                    kandidat.append((aman >= 0, -mult, aman, cx, cy, sgn))
            if not any(k[0] for k in kandidat):
                for mult in (1.3, 1.8, 2.5, 3.2):
                    for k_ang in range(8):
                        ang = k_ang * math.pi / 4.0
                        ux, uy = math.cos(ang), math.sin(ang)
                        cx = (mx0 + ux * base_off * mult) / kx_
                        cy = (my0 + uy * base_off * mult) / KY
                        aman = jarak_aman_jalan(cx, cy)
                        sgn = tanda if (ux * nx + uy * ny) >= 0 else -tanda
                        kandidat.append((aman >= 0, -mult - 10, aman, cx, cy, sgn))
            terbaik = max(kandidat, key=lambda t: (t[0], t[1], t[2]))
            plon, plat, tanda_pakai = terbaik[3], terbaik[4], terbaik[5]
        dalam_perm = perm_layer.dalam(plon, plat)
        if zona_name == "simpangan":
            prio, watt, alasan = "TINGGI", max(kelas["watt"], 90), "simpangan (pos di titik temu jalan)"
        elif zona_name == "tikungan":
            prio, watt, alasan = "TINGGI", kelas["watt"], "tikungan tajam (jarak diperapat 50%)"
        elif dalam_perm:
            prio, watt, alasan = "TINGGI", kelas["watt"], "kawasan permukiman"
        else:
            best = float("inf")
            for poly, pbb in perm_layer.items:
                if pbb[0] - 0.002 <= plon <= pbb[2] + 0.002 and pbb[1] - 0.002 <= plat <= pbb[3] + 0.002:
                    d = jarak_titik_ke_garis((plon, plat), poly[0])
                    best = min(best, d)
            if best <= 100.0:
                prio, watt, alasan = "SEDANG", kelas["watt"], f"dekat permukiman ({int(best)} m)"
            else:
                prio, watt, alasan = "RENDAH", kelas["watt"], "di luar permukiman"
        if kelas["kode"] == "arteri" and prio != "TINGGI":
            prio, alasan = "TINGGI", alasan + " + arteri"
        nomor += 1
        lampu.append({
            "id": f"PJU-BDG-{nomor:04d}",
            "desa": nama_desa,
            "kelas": kelas["kode"],
            "nama_jalan": part["nama"],
            "ruas": part["ruas"] or part["nama"],
            "sumber": part["sumber"],
            "prioritas": prio,
            "watt": watt,
            "ampere": watt / FAKTOR_DAYA / TEGANGAN,
            "tinggi_tiang": kelas["tinggi"],
            "jarak": kelas["jarak"],
            "rantau_m": round(s_lokal),
            "zona": zona_name,
            "sisi": "kanan" if tanda_pakai > 0 else "kiri",
            "alasan": alasan,
            "part_i": idx_part,
            "chain_m": s_lokal,
            "rj": rj,
            "_c": c_global,
            "lat": round(plat, 6),
            "lon": round(plon, 6),
        })

    semua_posisi = []
    urutan_per_ri = {}
    total_rantai = {}
    for ri, r in enumerate(rantai_jalan):
        urutan, dasar = [], 0.0
        for idx_part, maju in r["urut"]:
            urutan.append({"part": idx_part, "dasar": dasar, "maju": maju})
            dasar += parts[idx_part]["total"]
        urutan_per_ri[ri] = urutan
        total_rantai[ri] = dasar
        # 1) grid rata: kursor berjalan ujung ke ujung jalan
        posisi = []
        dapat = Counter()
        s_kursor = 0.0
        for u in urutan:
            part = parts[u["part"]]
            while True:
                s_lokal = (s_kursor - u["dasar"]) if u["maju"] else (u["dasar"] + part["total"] - s_kursor)
                if s_lokal < -1e-9 or s_lokal > part["total"] + 1e-9:
                    break
                langkah, zona_name, _ = langkah_di(part, s_lokal)
                lon0, lat0, _, _ = titik_di(part, s_lokal)
                posisi.append({"part": u["part"], "s": s_lokal, "zona": zona_name, "lon": lon0, "lat": lat0,
                               "c": u["dasar"] + (s_lokal if u["maju"] else part["total"] - s_lokal),
                               "rj": ri})
                dapat[u["part"]] += 1
                s_kursor += langkah
        # 2) ruas pendek yang terlewati langkah tetap dapat satu lampu
        for u in urutan:
            if dapat[u["part"]]:
                continue
            part = parts[u["part"]]
            s_tengah = part["total"] / 2.0
            _, zona_name, _ = langkah_di(part, s_tengah)
            lon0, lat0, _, _ = titik_di(part, s_tengah)
            posisi.append({"part": u["part"], "s": s_tengah, "zona": zona_name, "lon": lon0, "lat": lat0,
                           "c": u["dasar"] + (s_tengah if u["maju"] else part["total"] - s_tengah),
                           "rj": ri})
        # 3) simpangan: pos lampu tambahan tepat di titik temu bila tak ada
        #    lampu dalam 0,375 x jarak kelas SEKALIGUS lebih dari 8 m jarak
        #    lurus — tiap simpang terang tanpa meruntuhkan irama sepanjang
        #    jalan dan tanpa pasangan rapat di tikungan tajam
        for u in urutan:
            part = parts[u["part"]]
            jarak_simpang = part["kelas"]["jarak"] * 0.375
            for z in zona.get(u["part"], []):
                c_z = u["dasar"] + (z if u["maju"] else part["total"] - z)
                if min(abs(c_z - p["c"]) for p in posisi) <= jarak_simpang:
                    continue
                s_lokal = (c_z - u["dasar"]) if u["maju"] else (u["dasar"] + part["total"] - c_z)
                lon0, lat0, _, _ = titik_di(part, s_lokal)
                if min(haversine((lon0, lat0), (p["lon"], p["lat"])) for p in posisi) > 8.0:
                    posisi.append({"part": u["part"], "s": s_lokal, "zona": "simpangan",
                                   "lon": lon0, "lat": lat0, "c": c_z, "rj": ri})
        semua_posisi.extend(posisi)

    # gabung posisi berdekatan (dua jalan di simpang yang sama, belokan tajam,
    # jalur paralel): perwakilan terbaik menang; pembuangan dibatalkan bila
    # menyisakan lubang > 1,3 x jarak kelas di sepanjang jalannya sendiri.
    rank = {"arteri": 0, "kolektor": 1, "lokal": 2, "lingkungan": 3}
    dipertahankan = []
    kandidat = set()
    for p in sorted(semua_posisi, key=lambda x: (rank[parts[x["part"]]["kelas"]["kode"]],
                                                 0 if x["zona"] == "simpangan" else 1)):
        if any(haversine((p["lon"], p["lat"]), (k["lon"], k["lat"])) < 10.0 for k in dipertahankan):
            kandidat.add(id(p))
        else:
            dipertahankan.append(p)
    per_rj = defaultdict(list)
    for p in semua_posisi:
        per_rj[p["rj"]].append(p)
    buang = set()
    for ri, anggota in per_rj.items():
        anggota.sort(key=lambda x: x["c"])
        total_r = total_rantai[ri]
        hidup = list(anggota)
        for p in [x for x in anggota if id(x) in kandidat]:
            i = hidup.index(p)
            jarak = parts[p["part"]]["kelas"]["jarak"]  # jarak kelas part sendiri
            if len(hidup) == 1:
                celah = total_r
            elif i == 0:
                celah = hidup[1]["c"]                    # dari ujung awal rantai
            elif i == len(hidup) - 1:
                celah = total_r - hidup[i - 1]["c"]      # sampai ujung akhir
            else:
                celah = hidup[i + 1]["c"] - hidup[i - 1]["c"]
            if celah > 1.3 * jarak:
                continue  # lubang terlalu lebar -> posisi ini tetap dipasang
            buang.add(id(p))
            hidup.pop(i)
    semua_posisi = [p for p in semua_posisi if id(p) not in buang]

    # 4) per jalan: urut sepanjang jalan, lalu zig-zag global — kiri-kanan
    #    bergantian, tak ada lampu berhadapan; jalan lokal satu sisi konsisten
    for ri, pos in per_rj.items():
        if ri not in urutan_per_ri:
            continue
        pos = [p for p in pos if id(p) not in buang]
        pos.sort(key=lambda p: (p["c"], p["part"]))
        for k, p in enumerate(pos):
            part = parts[p["part"]]
            u = next(x for x in urutan_per_ri[ri] if x["part"] == p["part"])
            zig = (k % 2 == 0) if part["kelas"]["sisi"] == "staggered" else True
            tanda = (1.0 if zig else -1.0) * (1.0 if u["maju"] else -1.0)
            tambah_lampu(part, p["part"], p["s"], tanda, p["zona"], ri, p["c"])

    # buang duplikat: lampu ujung dua rantai yang bertemu di simpul yang sama
    sebelum = len(lampu)
    unik = []
    for l in lampu:
        ganda = False
        for u in unik:
            if haversine((l["lon"], l["lat"]), (u["lon"], u["lat"])) < 4.5:
                ganda = True
                break
        if not ganda:
            unik.append(l)
    lampu = unik
    for i, l in enumerate(lampu):
        l["id"] = f"PJU-BDG-{i + 1:04d}"
    print(f"Titik lampu: {len(lampu)} (dedupe {sebelum - len(lampu)})")

    # --- panel PHB-PJU: klaster geografis seimbang + pohon kabel terpendek --
    # Panel tidak lagi mengikuti rantai jaringan (yang memutus di tiap simpang
    # sehingga muncul panel 1-2 lampu), melainkan klaster 8-11 lampu yang
    # dibentuk menyusur jalan; kabel dirutkan lewat pohon jalur terpendek.
    node_idx = {}
    nodes = []

    def nid(ll):
        k = kunci_node(ll)
        if k not in node_idx:
            node_idx[k] = len(nodes)
            nodes.append((ll[0], ll[1]))
        return node_idx[k]

    # 1) simpul graf: verteks polyline + titik temu zona (part dipecah di situ)
    #    + posisi tiap lampu (proyeksi di sumbu jalan) supaya lampu menempel
    #    ke simpulnya sendiri, bukan ke ujung ruas yang ratusan meter jauhnya
    lampu_s = defaultdict(list)
    for l in lampu:
        lampu_s[l["part_i"]].append(l["chain_m"])
    node_part = []
    for i, part in enumerate(parts):
        titik = [(part["cum"][j], (part["pts"][j][0], part["pts"][j][1]))
                 for j in range(len(part["pts"]))]
        for s in zona[i]:
            ll = titik_di(part, s)
            titik.append((s, (ll[0], ll[1])))
        for s in lampu_s.get(i, ()):
            ll = titik_di(part, s)
            titik.append((s, (ll[0], ll[1])))
        titik.sort(key=lambda t: t[0])
        urut = []
        for s, ll in titik:
            n = nid(ll)
            if not urut or urut[-1][1] != n:
                urut.append((s, n))
        node_part.append(urut)

    # 2) sisi graf antar simpul bertetangga
    tetangga = defaultdict(list)
    for daftar in node_part:
        for (_, n1), (_, n2) in zip(daftar, daftar[1:]):
            if n1 == n2:
                continue
            w = haversine(nodes[n1], nodes[n2])
            tetangga[n1].append((n2, w))
            tetangga[n2].append((n1, w))
    sisi_w = {}
    for n in list(tetangga):
        terbaik = {}
        for m, w in tetangga[n]:
            if m not in terbaik or w < terbaik[m]:
                terbaik[m] = w
        tetangga[n] = list(terbaik.items())
        for m, w in terbaik.items():
            sisi_w[(min(n, m), max(n, m))] = w

    def label_komponen():
        komp = {}
        for n0 in range(len(nodes)):
            if n0 in komp:
                continue
            antrean = [n0]
            komp[n0] = n0
            while antrean:
                n = antrean.pop()
                for m, _ in tetangga.get(n, ()):
                    if m not in komp:
                        komp[m] = n0
                        antrean.append(m)
        return komp

    komponen = label_komponen()

    # 2b) jembatan antar komponen yang ujungnya bertetangga (< 35 m):
    #     kabel menyambung antar blok lewat celah terdekat (satu pasang per
    #     pasang komponen) supaya ruas terputus tak wajib punya panel sendiri
    pasang = {}
    for n1 in range(len(nodes)):
        for n2 in range(n1 + 1, len(nodes)):
            if komponen[n1] == komponen[n2]:
                continue
            d = haversine(nodes[n1], nodes[n2])
            if d > 35.0:
                continue
            kunci = (min(komponen[n1], komponen[n2]), max(komponen[n1], komponen[n2]))
            if kunci not in pasang or d < pasang[kunci][0]:
                pasang[kunci] = (d, n1, n2)
    for (d, n1, n2) in pasang.values():
        tetangga[n1].append((n2, d))
        tetangga[n2].append((n1, d))
        sisi_w[(min(n1, n2), max(n1, n2))] = d
    if pasang:
        print(f"Jembatan antar blok jalan: {len(pasang)} (celah <= 35 m)")

    # 3) lampu menempel ke simpul jalan partnya sendiri
    for l in lampu:
        l["_node"] = min(node_part[l["part_i"]],
                         key=lambda t: abs(t[0] - l["chain_m"]))[1]
    node_lampu = defaultdict(list)
    for l in lampu:
        node_lampu[l["_node"]].append(l)

    komponen = label_komponen()

    # 2c) kantong terpisah yang isinya sangat sedikit (<=3 lampu) disambung
    #     ke komponen besar terdekat bila celahnya pendek (<= 130 m) supaya
    #     tidak muncul panel 1-2 lampu di ujung gang. Celah sepanjang itu
    #     umumnya lubang data jalan, bukan jurang sungai.
    def ukur_komp():
        isi = defaultdict(int)
        for l in lampu:
            isi[komponen[l["_node"]]] += 1
        return isi

    jemb2 = 0
    for _putaran in range(3):
        isi_komp = ukur_komp()
        kecil = sorted((k for k, v in isi_komp.items() if v <= 3),
                       key=lambda k: isi_komp[k])
        if not kecil:
            break
        node_komp = defaultdict(list)
        for n, k in komponen.items():
            node_komp[k].append(n)
        ditambah = False
        for k in kecil:
            if isi_komp.get(k, 0) == 0 or isi_komp.get(k, 0) > 3:
                continue
            pasang2 = None
            for a in node_komp[k]:
                for b, hk in komponen.items():
                    if hk == k or isi_komp.get(hk, 0) <= 3:
                        continue
                    d = haversine(nodes[a], nodes[b])
                    if d <= 130.0 and (pasang2 is None or d < pasang2[0]):
                        pasang2 = (d, a, b)
            if pasang2:
                d, a, b = pasang2
                tetangga[a].append((b, d))
                tetangga[b].append((a, d))
                sisi_w[(min(a, b), max(a, b))] = d
                jemb2 += 1
                ditambah = True
        if not ditambah:
            break
        komponen = label_komponen()
    if jemb2:
        print(f"Jembatan kantong mungil: {jemb2} (<=3 lampu, celah <= 130 m)")

    def dijkstra(sumber, blokir=None):
        jarak = {sumber: 0.0}
        asal = {sumber: None}
        antre = [(0.0, sumber)]
        selesai = set()
        while antre:
            d, n = heapq.heappop(antre)
            if n in selesai:
                continue
            selesai.add(n)
            if blokir and n != sumber and n in blokir:
                continue
            for m, w in tetangga.get(n, ()):
                nd = d + w
                if nd < jarak.get(m, float("inf")):
                    jarak[m] = nd
                    asal[m] = n
                    heapq.heappush(antre, (nd, m))
        return jarak, asal

    # 4) klaster tumbuh dari benih terjauh, menyusur jalan, kapasitas seimbang.
    #    Kuota dihitung per komponen terhubung supaya sisa lampu tak menumpuk
    #    di ekor iterasi (dulu muncul panel 14 lampu di komponen terakhir).
    #    Pertumbuhan dihentikan pada 650 m dari benih supaya kantong lampu
    #    yang jarang tidak dijambak dari tiga arah sekaligus.
    JARAK_KLASTER_M = 650.0
    terpakai = set()
    klaster = []

    per_komp = defaultdict(list)
    for l in lampu:
        per_komp[komponen[l["_node"]]].append(l)

    for k_komp in sorted(per_komp, key=lambda k: -len(per_komp[k])):
        sisa_k = list(per_komp[k_komp])
        n_k = len(sisa_k)
        k_c = max(1, round(n_k / 9.5), math.ceil(n_k / 11.0))
        klaster_k = []
        benih = []
        while sisa_k:
            if not benih:
                b = max(sisa_k, key=lambda l: (l["lat"], -l["lon"]))
            else:
                b = max(sisa_k, key=lambda l: min(
                    haversine((l["lon"], l["lat"]), (x["lon"], x["lat"]))
                    for x in benih))
            benih.append(b)
            # blokir simpul yg seluruh lampunya sudah terpakai klaster lain agar
            # pertumbuhan klaster tidak melompati wilayah panel lain
            blok_node = {
                n for n, ls in node_lampu.items()
                if ls and all(id(l) in terpakai for l in ls)
            }
            jarak, _ = dijkstra(b["_node"], blokir=blok_node)
            ambil = min(11, max(6, math.ceil(
                len(sisa_k) / max(1, k_c - len(klaster_k)))))
            anggota = []
            for n, jn in sorted(jarak.items(), key=lambda kv: kv[1]):
                if jn > JARAK_KLASTER_M:
                    break
                if len(anggota) >= ambil:
                    break
                for l in node_lampu.get(n, ()):
                    if id(l) in terpakai:
                        continue
                    anggota.append(l)
                    terpakai.add(id(l))
                    if len(anggota) >= ambil:
                        break
            if len(anggota) < 6 and len(sisa_k) > len(anggota):
                # hanya jika terkurung buntu, izinkan lewat simpul terpakai dalam radius ketat
                jarak2, _ = dijkstra(b["_node"])
                for n, jn in sorted(jarak2.items(), key=lambda kv: kv[1]):
                    if jn > 300.0 or len(anggota) >= ambil:
                        break
                    for l in node_lampu.get(n, ()):
                        if id(l) in terpakai:
                            continue
                        anggota.append(l)
                        terpakai.add(id(l))
                        if len(anggota) >= ambil:
                            break
            if not anggota:
                anggota = [b]
                terpakai.add(id(b))
            klaster.append(anggota)
            klaster_k.append(anggota)
            sisa_k = [l for l in sisa_k if id(l) not in terpakai]

    # 4b) kalau masih ada klaster kurang dari 6 lampu, pindahkan lampu yang
    #     paling dekat SECARA JARINGAN JALAN (bukan garis lurus) dari klaster
    #     tetangga yang masih gemuk (>7 lampu), tanpa melintasi wilayah klaster lain.
    def pusat(g):
        return (sum(l["lon"] for l in g) / len(g), sum(l["lat"] for l in g) / len(g))

    for g in sorted([g for g in klaster if len(g) < 6], key=len, reverse=True):
        while len(g) < 6:
            klaster_lain_nodes = {
                l["_node"] for h in klaster if h is not g for l in h
            }
            # jalankan dijkstra dari anggota g dengan memblokir simpul klaster lain,
            # tapi tetap mencatat simpul perbatasan klaster lain yang langsung tersentuh
            kandidat = None
            for lg in g:
                blok = klaster_lain_nodes - {lg["_node"]}
                jg, _ = dijkstra(lg["_node"], blokir=blok)
                for h in klaster:
                    if h is g or len(h) <= 7:
                        continue
                    for l in h:
                        d_jln = jg.get(l["_node"], 1e12)
                        if d_jln < 450.0 and (kandidat is None or d_jln < kandidat[0]):
                            kandidat = (d_jln, l, h)
            if kandidat is None:
                break
            _, l, h = kandidat
            h.remove(l)
            g.append(l)

    # 5) sisa klaster mungil yang tak bisa diisi ulang (tetangga juga kecil)
    #    digabung ke tetangga terdekat via jaringan jalan, maksimal 11 lampu
    for g in sorted([g for g in klaster if len(g) < 6], key=len):
        klaster_lain_nodes = {
            l["_node"] for h in klaster if h is not g for l in h
        }
        terbaik = None
        for lg in g:
            jg, _ = dijkstra(lg["_node"], blokir=klaster_lain_nodes - {lg["_node"]})
            for h in klaster:
                if h is g or len(h) + len(g) > 11:
                    continue
                for lh in h:
                    dj = jg.get(lh["_node"], 1e12)
                    if dj < 1e11 and (terbaik is None or dj < terbaik[0]):
                        terbaik = (dj, h)
        if terbaik is None:
            kom_g = {komponen[l["_node"]] for l in g}
            tujuan = min((h for h in klaster if h is not g and len(h) + len(g) <= 11
                          and {komponen[l["_node"]] for l in h} & kom_g),
                         key=lambda h: haversine(pusat(g), pusat(h)),
                         default=None)
        else:
            tujuan = terbaik[1]
        if tujuan is not None:
            tujuan.extend(g)
            klaster.remove(g)

    # 5b) Optimasi batas klaster (2-opt / swap): berantas klaster terbelah & tumpang tindih
    lamp_dist = {id(l): dijkstra(l["_node"])[0] for l in lampu}

    def mst_skor(g, blok_lain):
        if len(g) <= 1:
            return 0.0
        g_nodes = {l["_node"] for l in g}
        blok = blok_lain - g_nodes
        d_blok = {id(l): dijkstra(l["_node"], blokir=blok)[0] for l in g}
        sisa_m = list(g[1:])
        masuk = [g[0]]
        tot = 0.0
        while sisa_m:
            best_d, best_l = 1e12, None
            for lm in sisa_m:
                for li in masuk:
                    db = d_blok[id(li)].get(lm["_node"], 1e12)
                    if db < 1e11:
                        d = db
                    else:
                        d = 5000.0 + lamp_dist[id(li)].get(lm["_node"], 1e9)
                    if d < best_d:
                        best_d, best_l = d, lm
            tot += best_d
            masuk.append(best_l)
            sisa_m.remove(best_l)
        return tot

    for _iter in range(8):
        berubah = False
        all_nodes = {l["_node"] for g in klaster for l in g}
        for i in range(len(klaster)):
            gi = klaster[i]
            if len(gi) <= 6:
                continue
            gi_nodes = {l["_node"] for l in gi}
            si = mst_skor(gi, all_nodes - gi_nodes)
            for l in list(gi):
                if len(gi) <= 6:
                    break
                terbaik = None
                for j in range(len(klaster)):
                    if i == j or len(klaster[j]) >= 11:
                        continue
                    gj = klaster[j]
                    if min(lamp_dist[id(l)].get(lj["_node"], 1e12) for lj in gj) > 130.0:
                        continue
                    gj_nodes = {x["_node"] for x in gj}
                    sj = mst_skor(gj, all_nodes - gj_nodes)
                    gi2 = [x for x in gi if x is not l]
                    gj2 = gj + [l]
                    si2 = mst_skor(gi2, all_nodes - {x["_node"] for x in gi2})
                    sj2 = mst_skor(gj2, all_nodes - {x["_node"] for x in gj2})
                    delta = (si2 + sj2) - (si + sj)
                    if delta < -8.0 and (terbaik is None or delta < terbaik[0]):
                        terbaik = (delta, j, si2)
                if terbaik is not None:
                    _, j, si2 = terbaik
                    gi.remove(l)
                    klaster[j].append(l)
                    si = si2
                    berubah = True
        all_nodes = {l["_node"] for g in klaster for l in g}
        for i in range(len(klaster)):
            for j in range(i + 1, len(klaster)):
                gi, gj = klaster[i], klaster[j]
                if min(lamp_dist[id(a)].get(b["_node"], 1e12) for a in gi for b in gj) > 130.0:
                    continue
                si = mst_skor(gi, all_nodes - {x["_node"] for x in gi})
                sj = mst_skor(gj, all_nodes - {x["_node"] for x in gj})
                best_swap = None
                for a in gi:
                    for b in gj:
                        gi2 = [x for x in gi if x is not a] + [b]
                        gj2 = [x for x in gj if x is not b] + [a]
                        si2 = mst_skor(gi2, all_nodes - {x["_node"] for x in gi2})
                        sj2 = mst_skor(gj2, all_nodes - {x["_node"] for x in gj2})
                        delta = (si2 + sj2) - (si + sj)
                        if delta < -12.0 and (best_swap is None or delta < best_swap[0]):
                            best_swap = (delta, a, b)
                if best_swap is not None:
                    _, a, b = best_swap
                    gi.remove(a)
                    gj.remove(b)
                    gi.append(b)
                    gj.append(a)
                    berubah = True
        if not berubah:
            break

    # 6) tiang panel (titik awal), pohon kabel MST tiang-ke-tiang, susut tegangan
    panel_list = []
    kabel_polylines = []
    for nomor_panel, grup in enumerate(klaster, start=1):
        panel_id = f"PHB-BDG-{nomor_panel:03d}"
        for l in grup:
            l["panel_id"] = panel_id

        # bangun MST langsung antar-tiang lampu di grup
        grup_mst_edges = []
        masuk = [grup[0]]
        sisa_m = list(grup[1:])
        while sisa_m:
            best = None
            for lm in sisa_m:
                for li in masuk:
                    dr = lamp_dist[id(li)].get(lm["_node"], 1e12)
                    ds = haversine((li["lon"], li["lat"]), (lm["lon"], lm["lat"]))
                    skor_e = dr + 0.25 * ds
                    if best is None or skor_e < best[0]:
                        best = (skor_e, li, lm, max(dr, ds))
            _, li, lm, w_e = best
            grup_mst_edges.append((li, lm, w_e))
            masuk.append(lm)
            sisa_m.remove(lm)

        adj_l = defaultdict(list)
        for u, v, w_e in grup_mst_edges:
            adj_l[id(u)].append((v, w_e))
            adj_l[id(v)].append((u, w_e))

        def tree_bfs(root_l):
            jar = {id(root_l): 0.0}
            par = {id(root_l): None}
            q = [root_l]
            while q:
                u = q.pop(0)
                for v, w_e in adj_l[id(u)]:
                    if id(v) not in jar:
                        jar[id(v)] = jar[id(u)] + w_e
                        par[id(v)] = u
                        q.append(v)
            return jar, par

        pilih, skor_p = None, None
        for l in grup:
            jr, _ = tree_bfs(l)
            s_tot = sum(jr.values()) + (1e6 if l["zona"] == "simpangan" else 0.0)
            if skor_p is None or s_tot < skor_p:
                skor_p, pilih = s_tot, l

        jarak_l, asal_l = tree_bfs(pilih)
        anak_l = defaultdict(list)
        for l in grup:
            p_l = asal_l[id(l)]
            if p_l is not None:
                anak_l[id(p_l)].append(l)

        amps_l = {}

        def kumpul_l(l):
            tot = l["ampere"]
            for ch in anak_l[id(l)]:
                tot += kumpul_l(ch)
            amps_l[id(l)] = tot
            return tot

        kumpul_l(pilih)
        edge_w = {(min(id(u), id(v)), max(id(u), id(v))): w for u, v, w in grup_mst_edges}
        r_loop = R_LOOP_OHM_KM["2x10"]
        drop_maks = 0.0
        for l in grup:
            cur, v = l, 0.0
            while cur is not pilih:
                par = asal_l[id(cur)]
                w_e = edge_w[(min(id(cur), id(par)), max(id(cur), id(par)))]
                v += amps_l[id(cur)] * (r_loop / 1000.0) * w_e
                cur = par
            drop_maks = max(drop_maks, v)
        drop_pct = drop_maks / TEGANGAN * 100.0
        kabel = "TIC 2x10 mm2"
        if drop_pct > DROP_MAKS_PCT:
            kabel = "TIC 2x16 mm2"
            drop_pct *= R_LOOP_OHM_KM["2x16"] / R_LOOP_OHM_KM["2x10"]
        kabel_m = sum(w for _, _, w in grup_mst_edges)

        va = sum(l["watt"] / FAKTOR_DAYA for l in grup)
        rendah = sum(1 for l in grup if l["prioritas"] == "RENDAH") / len(grup)
        panel = {
            "id": panel_id,
            "desa": nama_desa,
            "ruas_utama": Counter(l["nama_jalan"] for l in grup).most_common(1)[0][0],
            "jumlah_lampu": len(grup),
            "daya_va": round(va),
            "daya_kw": round(va / 1000.0, 2),
            "arus_a": round(va / TEGANGAN, 1),
            "jaringan_m": round(kabel_m),
            "cakupan_m": round(max(jarak_l.values())),
            "drop_pct": round(drop_pct, 2),
            "kabel": kabel,
            "lat": pilih["lat"], "lon": pilih["lon"],
        }
        panel["skema"] = ("kandidat PJUTS (perlu survei JTR)" if rendah >= 0.6
                          else "meterisasi KWH meter P3")
        panel_list.append(panel)
        if not panel["skema"].startswith("meterisasi"):
            continue
        # rangkai kabel berawal dari panel PHB (pilih) dari tiang ke tiang mengikuti pohon MST
        jalan_asal_cache = {}

        def rute_tiang(l1, l2):
            dr = lamp_dist[id(l1)].get(l2["_node"], 1e12)
            ds = haversine((l1["lon"], l1["lat"]), (l2["lon"], l2["lat"]))
            if l1["_node"] == l2["_node"] or dr <= 1.35 * ds + 10.0 or ds <= 55.0:
                return [[l1["lon"], l1["lat"]], [l2["lon"], l2["lat"]]]
            if l1["_node"] not in jalan_asal_cache:
                jalan_asal_cache[l1["_node"]] = dijkstra(l1["_node"])[1]
            asl = jalan_asal_cache[l1["_node"]]
            path_n = []
            cur = l2["_node"]
            while cur is not None:
                path_n.append(cur)
                cur = asl.get(cur)
            path_n.reverse()
            if len(path_n) <= 2:
                return [[l1["lon"], l1["lat"]], [l2["lon"], l2["lat"]]]
            pts_r = [[l1["lon"], l1["lat"]]]
            for n_mid in path_n[1:-1]:
                if min(haversine(nodes[n_mid], (l1["lon"], l1["lat"])),
                       haversine(nodes[n_mid], (l2["lon"], l2["lat"]))) > 14.0:
                    pts_r.append([round(nodes[n_mid][0], 6), round(nodes[n_mid][1], 6)])
            pts_r.append([l2["lon"], l2["lat"]])
            return pts_r

        antre_k = [pilih]
        while antre_k:
            induk = antre_k.pop(0)
            for anak_i in anak_l[id(induk)]:
                kabel_polylines.append({
                    "panel": panel_id,
                    "koordinat": rute_tiang(induk, anak_i),
                })
                antre_k.append(anak_i)

    jml_pp = sorted(p["jumlah_lampu"] for p in panel_list)
    print(f"Panel PHB-PJU: {len(panel_list)} "
          f"(lampu/panel min {jml_pp[0]} · median {jml_pp[len(jml_pp) // 2]} "
          f"· maks {jml_pp[-1]} · cakupan maks "
          f"{max(p['cakupan_m'] for p in panel_list)} m)")

    # --- bersihkan field kerja & tulis output -------------------------------
    for l in lampu:
        l.pop("rj", None)
        l.pop("_c", None)
        l.pop("chain_m", None)
        l.pop("ampere", None)
        l.pop("_node", None)

    fc = {
        "type": "FeatureCollection",
        "name": "usulan_pju_bandingan",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [l["lon"], l["lat"]]},
                "properties": {k: v for k, v in l.items() if k not in ("lat", "lon")},
            }
            for l in lampu
        ],
    }
    with open(os.path.join(OUT, "pju_bandingan.geojson"), "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False)

    fc_panel = {
        "type": "FeatureCollection",
        "name": "panel_phb_pju_bandingan",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [p["lon"], p["lat"]]},
                "properties": {k: v for k, v in p.items() if k not in ("lat", "lon")},
            }
            for p in panel_list
        ],
    }
    with open(os.path.join(OUT, "panel_phb_pju.geojson"), "w", encoding="utf-8") as f:
        json.dump(fc_panel, f, ensure_ascii=False)

    fc_kabel = {
        "type": "FeatureCollection",
        "name": "jaringan_kabel_bandingan",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": k["koordinat"]},
                "properties": {"panel": k["panel"]},
            }
            for k in kabel_polylines
        ],
    }
    with open(os.path.join(OUT, "jaringan_kabel.geojson"), "w", encoding="utf-8") as f:
        json.dump(fc_kabel, f, ensure_ascii=False)

    with open(os.path.join(OUT, "ringkasan_titik.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "desa", "kelas_jalan", "nama_jalan", "prioritas", "watt",
                    "tinggi_tiang_m", "jarak_m", "rantau_m", "zona", "sisi", "panel_id",
                    "alasan", "lat", "lon"])
        for l in lampu:
            w.writerow([l["id"], l["desa"], l["kelas"], l["nama_jalan"], l["prioritas"],
                        l["watt"], l["tinggi_tiang"], l["jarak"], l["rantau_m"], l["zona"],
                        l["sisi"], l.get("panel_id", ""), l["alasan"], l["lat"], l["lon"]])

    # --- statistik ----------------------------------------------------------
    per_kelas = defaultdict(lambda: {"lampu": 0, "watt": 0, "km": 0.0})
    for l in lampu:
        per_kelas[l["kelas"]]["lampu"] += 1
        per_kelas[l["kelas"]]["watt"] += l["watt"]
    for part in parts:
        per_kelas[part["kelas"]["kode"]]["km"] += part["total"] / 1000.0

    per_jalan = defaultdict(lambda: {"kelas": "", "km": 0.0, "lampu": 0, "panel": 0})
    for part in parts:
        pj = per_jalan[part["nama"]]
        pj["kelas"] = part["kelas"]["kode"]
        pj["km"] += part["total"] / 1000.0
    for l in lampu:
        per_jalan[l["nama_jalan"]]["lampu"] += 1
    for p in panel_list:
        if p["ruas_utama"] in per_jalan:
            per_jalan[p["ruas_utama"]]["panel"] += 1

    kwh_total = sum(l["watt"] for l in lampu) / 1000.0 * JAM_NYALA * 365
    va_total = sum(l["watt"] / FAKTOR_DAYA for l in lampu)
    kabel_total_m = sum(p["jaringan_m"] for p in panel_list)
    investasi = (len(lampu) * BIAYA_TITIK + len(panel_list) * BIAYA_PANEL
                 + kabel_total_m * BIAYA_KABEL_PER_M)
    biaya_meterisasi = kwh_total * HARGA_KWH
    biaya_abonemen = va_total / 1000.0 * JAM_ABONEMEN_BULAN * 12 * HARGA_KWH

    statistik = {
        "desa": nama_desa,
        "kecamatan": "Bawang",
        "kabupaten": "Banjarnegara",
        "panjang_jalan_km": round(sum(p["total"] for p in parts) / 1000.0, 2),
        "jumlah_lampu": len(lampu),
        "jumlah_panel": len(panel_list),
        "per_kelas": {
            k: {"nama": NAMA_KELAS[k], "km": round(v["km"], 2), "lampu": v["lampu"],
                "watt": v["watt"]}
            for k, v in sorted(per_kelas.items())
        },
        "per_jalan": {nama: {**v, "km": round(v["km"], 2)} for nama, v in sorted(per_jalan.items())},
        "asumsi": {
            "landasan": "Permenhub PM 27/2018, SNI 7391:2008, PUIL 2011",
            "kelas": {v["kode"]: {"jarak_m": v["jarak"], "tinggi_m": v["tinggi"],
                                  "watt": v["watt"], "penempatan": v["sisi"]}
                      for v in list(KELAS_SIMTARU.values()) + list(KELAS_OSM.values())},
            "densifikasi_persen": 50,
            "radius_simpangan_m": ZONA_SIMPANG,
            "offset_tiang_m": OFFSET_TIANG,
            "maks_run_panel_m": MAKS_RUN_PANEL,
            "faktor_daya": FAKTOR_DAYA,
            "kabel_ohm_per_km": R_LOOP_OHM_KM,
            "drop_maks_pct": DROP_MAKS_PCT,
            "jam_nyala": JAM_NYALA,
            "jam_abonemen_bulan": JAM_ABONEMEN_BULAN,
            "tarif_kwh_rp": HARGA_KWH,
            "biaya_titik_rp": BIAYA_TITIK,
            "biaya_panel_rp": BIAYA_PANEL,
            "biaya_kabel_per_m_rp": BIAYA_KABEL_PER_M,
        },
        "topologi": {
            "panjang_jaringan_km": round(kabel_total_m / 1000.0, 2),
            "drop_maks_pct": round(max((p["drop_pct"] for p in panel_list), default=0.0), 2),
            "kabel_2x16": sum(1 for p in panel_list if p["kabel"].endswith("2x16 mm2")),
            "kandidat_pjuts": sum(1 for p in panel_list if p["skema"].startswith("kandidat")),
            "lampu_per_panel": {
                "min": jml_pp[0],
                "median": jml_pp[len(jml_pp) // 2],
                "maks": jml_pp[-1],
            },
        },
        "biaya": {
            "investasi_total_rp": round(investasi),
            "tiang_lampu_rp": round(len(lampu) * BIAYA_TITIK),
            "panel_phb_rp": round(len(panel_list) * BIAYA_PANEL),
            "kabel_rp": round(kabel_total_m * BIAYA_KABEL_PER_M),
            "listrik_meterisasi_tahunan_rp": round(biaya_meterisasi),
            "listrik_abonemen_tahunan_rp": round(biaya_abonemen),
            "kwh_per_tahun": round(kwh_total),
        },
        "total": {
            "daya_total_watt": sum(l["watt"] for l in lampu),
            "daya_total_va": round(va_total),
            "kwh_per_tahun": round(kwh_total),
            "biaya_investasi_rp": round(investasi),
        },
    }
    with open(os.path.join(OUT, "statistik.json"), "w", encoding="utf-8") as f:
        json.dump(statistik, f, ensure_ascii=False, indent=2)

    print(f"Daya: {statistik['total']['daya_total_watt'] / 1000:.1f} kW "
          f"({va_total / 1000:.1f} kVA) | Jaringan: {statistik['topologi']['panjang_jaringan_km']} km | "
          f"Drop maks: {statistik['topologi']['drop_maks_pct']}%")
    print(f"Investasi: Rp {investasi:,.0f}")
    print(f"Listrik/tahun — meterisasi Rp {biaya_meterisasi:,.0f} vs abonemen Rp {biaya_abonemen:,.0f}")

    # --- konteks peta -------------------------------------------------------
    sungai = muat("sungai.geojson")
    ctx = {
        "desa": nama_desa,
        "batas": bulatkan_geom(batas["features"][0]["geometry"]),
        "permukiman": [bulatkan_geom(ft["geometry"]) for ft in pola["features"]
                       if "Permukiman" in (ft["properties"].get("NAMOBJ") or "")],
        "sungai": [bulatkan_geom(ft["geometry"]) for ft in sungai["features"]],
        "ruas": [
            {
                "kelas": part["kelas"]["kode"], "nama": part["nama"], "ruas": part["ruas"],
                "sumber": part["sumber"], "panjang_m": round(part["total"]),
                "line": [(round(c[0], 6), round(c[1], 6)) for c in sederhanakan(part["pts"])],
            }
            for part in parts
        ],
    }
    with open(os.path.join(OUT, "konteks_peta.json"), "w", encoding="utf-8") as f:
        json.dump(ctx, f, ensure_ascii=False)

    print("Selesai -> output/*")


if __name__ == "__main__":
    sys.exit(main())
