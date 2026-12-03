"""
Builder data peta 3D — Desa Bandingan.

Menghasilkan web3d/data/peta3d.json + web3d/data/tanah.jpg utk scene Three.js:
  - DEM grid ±40 m dari Open-Meteo Elevation (Copernicus DEM 90 m), cache lokal.
  - Tekstur satelit ESRI World Imagery (export bbox desa + 250 m).
  - Layer eksperimen (jalan, lampu, panel PHB, kabel) + batas, permukiman,
    sungai (SIMTARU/OSM) + pohon dari dataset 3D repo exposedland.
Semua koordinat dikonversi ke meter lokal: x = timur, z = selatan (utara = -z).

Jalankan: python scripts/buat_peta3d.py
"""

import io
import json
import math
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "output")
DATA = os.path.join(ROOT, "data_input")
WEB3D = os.path.join(ROOT, "web3d")
REPO_WEB = r"I:\pjuplan\_exposedland_tmp\web"

PAD_M = 250.0
SPACING_M = 40.0
KX_DEG = 111_320.0
KY_DEG = 110_574.0


def konteks_ssl():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def muat(nama, folder=None):
    with open(os.path.join(folder or OUT, nama), encoding="utf-8") as f:
        return json.load(f)


def bbox_geojson(fc):
    xs, ys = [], []

    def telusur(geom):
        t = geom["type"]
        if t == "Polygon":
            for ring in geom["coordinates"]:
                for c in ring:
                    xs.append(c[0]); ys.append(c[1])
        elif t == "MultiPolygon":
            for poly in geom["coordinates"]:
                for ring in poly:
                    for c in ring:
                        xs.append(c[0]); ys.append(c[1])
        elif t == "LineString":
            for c in geom["coordinates"]:
                xs.append(c[0]); ys.append(c[1])
        elif t == "MultiLineString":
            for line in geom["coordinates"]:
                for c in line:
                    xs.append(c[0]); ys.append(c[1])
    for ft in fc["features"]:
        telusur(ft["geometry"])
    return min(xs), min(ys), max(xs), max(ys)


def ambil_dem(batas, cache=os.path.join(OUT, "dem.json")):
    """Grid elevasi (m) dari tile terrarium AWS (SRTM), z15, cache lokal.

    elev = R*256 + G + B/256 - 32768. Mosaik tile -> sampel bilinear.
    """
    lon0, lat0, lon1, lat1 = batas
    cy = (lat0 + lat1) / 2
    kx = KX_DEG * math.cos(math.radians(cy))
    w = (lon1 - lon0) * kx
    h = (lat1 - lat0) * KY_DEG
    nx = max(8, int(math.ceil(w / SPACING_M)) + 1)
    nz = max(8, int(math.ceil(h / SPACING_M)) + 1)
    if os.path.exists(cache):
        dem = json.load(open(cache, encoding="utf-8"))
        if dem.get("nx") == nx and dem.get("nz") == nz and abs(dem["bbox"][0] - lon0) < 1e-9:
            print(f"DEM dari cache ({nx}x{nz})")
            return dem

    Z = 15
    n = 2 ** Z

    def latlon_ke_tile(lat, lon):
        xt = (lon + 180.0) / 360.0 * n
        yt = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
        return xt, yt

    xt0, yt0 = latlon_ke_tile(lat1, lon0)   # pojok barat-laut
    xt1, yt1 = latlon_ke_tile(lat0, lon1)   # pojok timur-selatan
    tx0, ty0 = int(math.floor(xt0)), int(math.floor(yt0))
    tx1, ty1 = int(math.floor(xt1)), int(math.floor(yt1))
    # mosaik
    W = (tx1 - tx0 + 1) * 256
    H = (ty1 - ty0 + 1) * 256
    mos = [0.0] * (W * H)
    ctx = konteks_ssl()
    folder_tile = os.path.join(OUT, "dem_tiles")
    os.makedirs(folder_tile, exist_ok=True)
    n_tile = 0
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            nama = f"{Z}_{tx}_{ty}.png"
            path = os.path.join(folder_tile, nama)
            if not os.path.exists(path):
                url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{tx}/{ty}.png"
                req = urllib.request.Request(url, headers={"User-Agent": "pju-bandingan/1.0"})
                for coba in range(3):
                    try:
                        with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
                            open(path, "wb").write(r.read())
                        break
                    except Exception as e:  # noqa: BLE001
                        if coba == 2:
                            raise SystemExit(f"Tile {nama} gagal: {e}")
                        time.sleep(2.0)
            from PIL import Image
            img = Image.open(path).convert("RGB")
            pik = img.tobytes()
            ox = (tx - tx0) * 256
            oy = (ty - ty0) * 256
            for row in range(256):
                dasar = (oy + row) * W + ox
                src = row * 256 * 3
                for kol in range(256):
                    i3 = src + kol * 3
                    r_, g_, b_ = pik[i3], pik[i3 + 1], pik[i3 + 2]
                    mos[dasar + kol] = r_ * 256.0 + g_ + b_ / 256.0 - 32768.0
            n_tile += 1
            print(f"Tile {nama} ok ({n_tile})", end="\r")

    def elev_di(lon, lat):
        xt, yt = latlon_ke_tile(lat, lon)
        fx = (xt - tx0) * 256.0
        fy = (yt - ty0) * 256.0
        ix = max(0, min(W - 2, int(fx)))
        iy = max(0, min(H - 2, int(fy)))
        txx = max(0.0, min(1.0, fx - ix))
        tyy = max(0.0, min(1.0, fy - iy))
        a = mos[iy * W + ix]
        b = mos[iy * W + ix + 1]
        c = mos[(iy + 1) * W + ix]
        d = mos[(iy + 1) * W + ix + 1]
        return a * (1 - txx) * (1 - tyy) + b * txx * (1 - tyy) + c * (1 - txx) * tyy + d * txx * tyy

    elev = []
    for iz in range(nz):          # iz=0 -> utara (lat maks)
        lat = lat1 - iz * (h / (nz - 1)) / KY_DEG
        for ix in range(nx):
            lon = lon0 + ix * (w / (nx - 1)) / kx
            elev.append(round(elev_di(lon, lat), 1))
    print(f"\nDEM: {nx}x{nz} titik dari {n_tile} tile, rentang {min(elev):.0f}-{max(elev):.0f} m")
    dem = {"bbox": [lon0, lat0, lon1, lat1], "nx": nx, "nz": nz, "spacing_m": SPACING_M,
           "elev": elev}
    json.dump(dem, open(cache, "w", encoding="utf-8"))
    return dem


def unduh_tekstur(batas, tujuan):
    if os.path.exists(tujuan):
        print("Tekstur tanah sudah ada")
        return
    lon0, lat0, lon1, lat1 = batas
    cy = (lat0 + lat1) / 2
    kx = KX_DEG * math.cos(math.radians(cy))
    w = (lon1 - lon0) * kx
    h = (lat1 - lat0) * KY_DEG
    lebar = 2048
    tinggi = max(64, min(2048, int(round(lebar * h / w))))
    url = ("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/export"
           f"?bbox={lon0:.6f},{lat0:.6f},{lon1:.6f},{lat1:.6f}&bboxSR=4326&imageSR=4326"
           f"&size={lebar},{tinggi}&format=jpg&f=image")
    ctx = konteks_ssl()
    req = urllib.request.Request(url, headers={"User-Agent": "pju-bandingan/1.0"})
    with urllib.request.urlopen(req, timeout=90, context=ctx) as r:
        data = r.read()
    if data[:3] != b"\xff\xd8\xff":
        raise SystemExit("Tekstur bukan JPEG valid")
    open(tujuan, "wb").write(data)
    print(f"Tekstur tanah: {tujuan} ({len(data)//1024} KB, {lebar}x{tinggi})")


def dalam_poligon(x, z, ring):
    """Uji titik-dalam-poligon (ray casting), ring meter lokal."""
    dalam = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, zi = ring[i][0], ring[i][1]
        xj, zj = ring[j][0], ring[j][1]
        if (zi > z) != (zj > z):
            t = (z - zi) / (zj - zi) if zj != zi else 0.0
            if x < xi + t * (xj - xi):
                dalam = not dalam
        j = i
    return dalam


def unduh_topo(batas, tujuan, Z=16):
    """Basemap teknis: ESRI World Topo Map, mosaik tile Web Mercator.

    Skema teknis (jalan, kontur, nama tempat, naungan relief) tegas di atas
    medan 3D, sebagai lawan citra satelit. Dipotong tepat ke bbox lalu
    di-resize 2048 px agar pas dengan pemetaan uv terrain.
    """
    if os.path.exists(tujuan):
        print("Basemap teknis sudah ada")
        return
    lon0, lat0, lon1, lat1 = batas
    n = 2 ** Z

    def latlon_ke_tile(lat, lon):
        xt = (lon + 180.0) / 360.0 * n
        yt = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
        return xt, yt

    xt0, yt0 = latlon_ke_tile(lat1, lon0)   # barat-laut
    xt1, yt1 = latlon_ke_tile(lat0, lon1)   # timur-selatan
    tx0, ty0 = int(math.floor(xt0)), int(math.floor(yt0))
    tx1, ty1 = int(math.floor(xt1)), int(math.floor(yt1))
    from PIL import Image
    mos = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
    ctx = konteks_ssl()
    jml = 0
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            url = (f"https://services.arcgisonline.com/ArcGIS/rest/services/"
                   f"World_Topo_Map/MapServer/tile/{Z}/{ty}/{tx}")
            req = urllib.request.Request(url, headers={"User-Agent": "pju-bandingan/1.0"})
            data = None
            for coba in range(3):
                try:
                    with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
                        data = r.read()
                    break
                except Exception:  # noqa: BLE001
                    if coba == 2:
                        raise SystemExit(f"Tile topo {Z}/{tx}/{ty} gagal")
                    time.sleep(2.0)
            mos.paste(Image.open(io.BytesIO(data)).convert("RGB"),
                      ((tx - tx0) * 256, (ty - ty0) * 256))
            jml += 1
            print(f"Tile topo {jml} ok", end="\r")
    # potong ke bbox persis (koordinat fraksional tile -> piksel)
    px0 = int(round((xt0 - tx0) * 256))
    py0 = int(round((yt0 - ty0) * 256))
    px1 = int(round((xt1 - tx0) * 256))
    py1 = int(round((yt1 - ty0) * 256))
    potong = mos.crop((px0, py0, px1, py1))
    lebar = 2048
    tinggi = max(64, int(round(lebar * potong.height / potong.width)))
    potong = potong.resize((lebar, tinggi), Image.LANCZOS)
    potong.save(tujuan, quality=88)
    print(f"\nBasemap teknis: {tujuan} ({lebar}x{tinggi})")


def ambil_pohon_dari_repo(batas):
    """Pohon dataset 3D repo (web units) -> lon/lat -> meter lokal.

    Proyeksi repo diuji dua interpretasi sumbu-y; yang jatuh di bbox dipakai.
    """
    t = json.load(open(os.path.join(REPO_WEB, "data", "banjarnegara_terrain.json"), encoding="utf-8"))
    md = t["metadata"]
    lon0r, lat0r, lon1r, lat1r = md["bounds"]
    ws = md["web_scale"]
    tr = json.load(open(os.path.join(REPO_WEB, "data", "banjarnegara_trees.json"), encoding="utf-8"))
    lon0, lat0, lon1, lat1 = batas
    hasil = []
    for px, pz, _z, skala, _st in tr:
        lon = lon0r + px / (KX_DEG * 0.983 * ws)
        # interpretasi A: y dari lat1 (utara) ke selatan
        latA = lat1r + (pz / ws) / KY_DEG
        # interpretasi B: y dari lat0 (selatan) ke utara
        latB = lat0r - (pz / ws) / KY_DEG
        for lat in (latA, latB):
            if lon0 <= lon <= lon1 and lat0 <= lat <= lat1:
                hasil.append((lon, lat, max(0.8, skala * 12.0)))
                break
    print(f"Pohon dari repo dalam area: {len(hasil)}")
    return hasil


def utama():
    os.makedirs(os.path.join(WEB3D, "data"), exist_ok=True)

    # batas: utamakan hasil ekstraksi data mentah asli (seleksi nama+kecamatan
    # oleh ambil_batas_asli.py — ada 3 "Desa Bandingan" di Banjarnegara:
    # Kec.Bawang, Kec.Rakit, Kec.Sigaluh), fallback ke potongan SIMTARU lama.
    p_asli = os.path.join(DATA, "batas_desa_asli.geojson")
    if os.path.exists(p_asli):
        batas_desa = muat(p_asli, None)
    else:
        batas_desa = muat("batas_desa.geojson", DATA)
    lon0d, lat0d, lon1d, lat1d = bbox_geojson(batas_desa)
    cy0 = (lat0d + lat1d) / 2
    kx0 = KX_DEG * math.cos(math.radians(cy0))
    dx = PAD_M / kx0
    dy = PAD_M / KY_DEG
    batas = (lon0d - dx, lat0d - dy, lon1d + dx, lat1d + dy)
    print(f"BBox desa (+{PAD_M:.0f} m): {batas}")

    dem = ambil_dem(batas)
    unduh_tekstur(batas, os.path.join(WEB3D, "data", "tanah.jpg"))
    unduh_topo(batas, os.path.join(WEB3D, "data", "basemap_teknis.jpg"))

    # --- proyektor lokal -----------------------------------------------------
    cx = (batas[0] + batas[2]) / 2
    cy = (batas[1] + batas[3]) / 2
    kx = KX_DEG * math.cos(math.radians(cy))

    def ke_lokal(lon, lat):
        return (lon - cx) * kx, -(lat - cy) * KY_DEG

    # sampel elevasi bilinear (ruang meter lokal)
    nx, nz = dem["nx"], dem["nz"]
    ex = (batas[2] - batas[0]) * kx / (nx - 1)
    ez = (batas[3] - batas[1]) * KY_DEG / (nz - 1)
    elev = dem["elev"]

    def dem_di(x, z):
        fx = (x + (batas[2] - batas[0]) * kx / 2) / ex
        fz = (z + (batas[3] - batas[1]) * KY_DEG / 2) / ez
        ix = max(0, min(nx - 2, int(fx)))
        iz = max(0, min(nz - 2, int(fz)))
        tx = max(0.0, min(1.0, fx - ix))
        tz = max(0.0, min(1.0, fz - iz))
        a = elev[iz * nx + ix]
        b = elev[iz * nx + ix + 1]
        c = elev[(iz + 1) * nx + ix]
        d = elev[(iz + 1) * nx + ix + 1]
        return a * (1 - tx) * (1 - tz) + b * tx * (1 - tz) + c * (1 - tx) * tz + d * tx * tz

    # --- layer ----------------------------------------------------------------
    batas_pts = []
    geom_b = batas_desa["features"][0]["geometry"]
    ring = (geom_b["coordinates"][0] if geom_b["type"] == "Polygon"
            else geom_b["coordinates"][0][0])
    ring = [p[:2] for p in ring]  # buang komponen Z bila koordinat 3D (data asli)
    for lon, lat in ring:
        batas_pts.append([round(v, 2) for v in ke_lokal(lon, lat)])

    pola = muat("pola_ruang.geojson", DATA)
    permukiman = []
    for ft in pola["features"]:
        if "Permukiman" not in (ft["properties"].get("NAMOBJ") or ""):
            continue
        geoms = (ft["geometry"]["coordinates"] if ft["geometry"]["type"] == "Polygon"
                 else [p[0] for p in ft["geometry"]["coordinates"]])
        for ring in geoms:
            if len(ring) < 4:
                continue
            permukiman.append([[round(v, 2) for v in ke_lokal(c[0], c[1])] for c in ring])

    sungai_fc = muat("sungai.geojson", DATA)
    sungai = []
    for ft in sungai_fc["features"]:
        g = ft["geometry"]
        garis = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
        for line in garis:
            if len(line) >= 2:
                sungai.append([[round(v, 2) for v in ke_lokal(c[0], c[1])] for c in line])

    konteks = muat("konteks_peta.json")
    ruas = []
    for r in konteks["ruas"]:
        ruas.append({
            "kelas": r["kelas"], "nama": r["nama"], "sumber": r["sumber"],
            "line": [[round(v, 2) for v in ke_lokal(c[0], c[1])] for c in r["line"]],
        })

    pju = muat("pju_bandingan.geojson")
    lampu = []
    for ft in pju["features"]:
        p = ft["properties"]
        x, z = ke_lokal(ft["geometry"]["coordinates"][0], ft["geometry"]["coordinates"][1])
        lampu.append({
            "id": p["id"], "x": round(x, 2), "z": round(z, 2),
            "h": p["tinggi_tiang"], "kelas": p["kelas"], "prio": p["prioritas"],
            "watt": p["watt"], "panel": p.get("panel_id", ""),
            "jalan": p.get("nama_jalan", ""), "zona": p.get("zona", ""),
            "sisi": p.get("sisi", ""), "jarak": p.get("jarak", ""),
            "alasan": p.get("alasan", ""),
        })

    panel_fc = muat("panel_phb_pju.geojson")
    panel = []
    for ft in panel_fc["features"]:
        p = ft["properties"]
        x, z = ke_lokal(ft["geometry"]["coordinates"][0], ft["geometry"]["coordinates"][1])
        panel.append({
            "id": p["id"], "x": round(x, 2), "z": round(z, 2),
            "skema": p["skema"], "lampu": p["jumlah_lampu"], "kw": p["daya_kw"],
            "va": p["daya_va"], "arus": p["arus_a"], "kabel": p["kabel"],
            "jaringan_m": p["jaringan_m"], "drop": p["drop_pct"], "ruas": p["ruas_utama"],
        })

    kabel_fc = muat("jaringan_kabel.geojson")
    indeks_lampu = {(l["x"], l["z"]): l for l in lampu}
    kabel = []
    for ft in kabel_fc["features"]:
        pts = ft["geometry"]["coordinates"]
        if len(pts) < 2:
            continue

        def H_di(c):
            # geojson kabel masih lon/lat; ubah ke meter lokal dulu
            x, z = ke_lokal(c[0], c[1])
            l = indeks_lampu.get((round(x, 2), round(z, 2)))
            return l["h"] if l else 8.0

        h1, h2 = H_di(pts[0]), H_di(pts[-1])
        lokal = []
        for c in pts:
            x, z = ke_lokal(c[0], c[1])
            p = [round(x, 2), round(z, 2)]
            if not lokal or lokal[-1] != p:  # buang titik kembar berurutan
                lokal.append(p)
        if len(lokal) < 2:
            continue
        kabel.append({
            "panel": ft["properties"].get("panel", ""),
            "pts": lokal,
            "h1": h1, "h2": h2,
        })

    pohon = []
    if os.path.isdir(REPO_WEB):
        for lon, lat, skala in ambil_pohon_dari_repo(batas):
            x, z = ke_lokal(lon, lat)
            pohon.append([round(x, 1), round(z, 1), round(skala, 2)])
    else:
        peta3d_lama = os.path.join(WEB3D, "data", "peta3d.json")
        if os.path.isfile(peta3d_lama):
            pohon = json.load(open(peta3d_lama, encoding="utf-8")).get("pohon", [])
            print(f"REPO_WEB tidak ada — pakai {len(pohon)} pohon dari peta3d.json lama")

    # --- bangunan 3D: jejak OSM di dalam bbox peta ----------------------------
    # tinggi: tag height / building:levels bila ada; kalau tidak, tebakan dari
    # luas jejak (rumah kecil ~3,2 m, sedang ~4,2 m, besar ~5,5 m)
    bangunan = []
    p_bangunan = os.path.join(DATA, "bangunan_osm.geojson")
    if os.path.exists(p_bangunan):
        fc_b = muat(p_bangunan, None)
        for ft in fc_b["features"]:
            g = ft["geometry"]
            ring = g["coordinates"][0] if g["type"] == "Polygon" else g["coordinates"][0][0]
            prop = ft.get("properties", {})
            tinggi = None
            if prop.get("tinggi_m"):
                try:
                    tinggi = float(str(prop["tinggi_m"]).replace(",", "."))
                except (ValueError, TypeError):
                    tinggi = None
            if not tinggi and prop.get("lantai"):
                try:
                    tinggi = min(float(prop["lantai"]) * 3.2 + 0.7, 4.5)
                except (ValueError, TypeError):
                    tinggi = None
            bersih = []
            for p in ring:
                x, z = ke_lokal(p[0], p[1])
                if not bersih or abs(x - bersih[-1][0]) > 0.05 or abs(z - bersih[-1][1]) > 0.05:
                    bersih.append((x, z))
            if len(bersih) > 1 and bersih[0] == bersih[-1]:
                bersih = bersih[:-1]
            if len(bersih) < 3:
                continue
            # buang bangunan di luar batas wilayah desa: uji centroid dalam
            # meter lokal terhadap batas_pts. JANGAN pakai nama cx/cz — itu
            # variabel pusat bbox yang dipakai ke_lokal (pernah bikin koordinat
            # meledak ke Infinity karena tertimpa).
            bx = sum(p[0] for p in bersih) / len(bersih)
            bz = sum(p[1] for p in bersih) / len(bersih)
            if not dalam_poligon(bx, bz, batas_pts):
                continue
            if not tinggi:
                s = 0.0
                for i in range(len(bersih) - 1):
                    x0, z0 = bersih[i]
                    x1, z1 = bersih[i + 1]
                    s += x0 * z1 - x1 * z0
                luas = abs(s) / 2
                # rata-rata bangunan desa 3-4 m (permintaan eksplisit);
                # variasi 3,2-4,0 m dari luas agar atap tak seragam kaku
                tinggi = 3.0 if luas < 80 else 3.2 + (int(luas) % 5) * 0.2
            bangunan.append({
                "pts": [[round(x, 1), round(z, 1)] for x, z in bersih],
                "h": round(min(tinggi, 4.5), 1),
            })

    statistik = muat("statistik.json")
    keluar = {
        "pusat": {"lon": cx, "lat": cy},
        "batas_bbox": batas,
        "tanah": "data/tanah.jpg",
        "basemap": "data/basemap_teknis.jpg",
        "bangunan": bangunan,
        "dem": {"nx": nx, "nz": nz, "dx": round(ex, 3), "dz": round(ez, 3),
                "x0": round(-(batas[2] - batas[0]) * kx / 2, 2),
                "z0": round(-(batas[3] - batas[1]) * KY_DEG / 2, 2),
                "elev": elev},
        "batas": batas_pts,
        "permukiman": permukiman,
        "sungai": sungai,
        "ruas": ruas,
        "lampu": lampu,
        "panel": panel,
        "kabel": kabel,
        "pohon": pohon,
        "ringkas": {
            "desa": statistik["desa"], "kecamatan": statistik["kecamatan"],
            "lampu": statistik["jumlah_lampu"], "panel": statistik["jumlah_panel"],
            "km_jalan": statistik["panjang_jalan_km"],
            "kw": round(statistik["total"]["daya_total_watt"] / 1000.0, 1),
            "drop_maks": statistik["topologi"]["drop_maks_pct"],
            "investasi": statistik["biaya"]["investasi_total_rp"],
        },
    }
    tujuan = os.path.join(WEB3D, "data", "peta3d.json")
    with open(tujuan, "w", encoding="utf-8") as f:
        json.dump(keluar, f, ensure_ascii=False)
    print(f"Peta 3D: {tujuan} ({os.path.getsize(tujuan)//1024} KB)")


if __name__ == "__main__":
    sys.exit(utama())
