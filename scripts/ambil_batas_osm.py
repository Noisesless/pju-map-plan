"""Ambil batas administratif Desa Bandingan dari OpenStreetMap (Overpass API).

Batas SIMTARU hanya 104 titik sehingga potongan garisnya melenceng dari batas
sebenarnya; batas OSM (admin_level=10, boundary=administrative) digitasi jauh
lebih halus. Ring terluar relation disusun dari way-nya, lalu disimpan sebagai
GeoJSON Polygon: data_input/batas_osm.geojson.
Jalankan sekali: python scripts/ambil_batas_osm.py
"""

import json
import math
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data_input")

MIRROR = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

NAMA_DESA = "Bandingan"
PUSAT_DESA = (-7.3909355, 109.621195)  # (lat, lon) pusat desa


def query():
    lat, lon = PUSAT_DESA
    q = (
        f'[out:json][timeout:90];'
        f'('
        f'relation["boundary"="administrative"]["admin_level"~"^(8|9|10)$"]'
        f'["name"~"{NAMA_DESA}",i](around:15000,{lat:.6f},{lon:.6f});'
        f'way["boundary"="administrative"]["admin_level"~"^(8|9|10)$"]'
        f'["name"~"{NAMA_DESA}",i](around:15000,{lat:.6f},{lon:.6f});'
        f');'
        f'out geom;'
    )
    data = urllib.parse.urlencode({"data": q}).encode()
    terakhir = None
    try:
        import certifi
        konteks = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        konteks = ssl.create_default_context()
    for url in MIRROR:
        try:
            print("Mencoba:", url)
            req = urllib.request.Request(url, data=data,
                                         headers={"User-Agent": "pju-bandingan-experimen/1.0"})
            with urllib.request.urlopen(req, timeout=120, context=konteks) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001 — coba mirror berikutnya
            terakhir = e
            print("  gagal:", e)
            if isinstance(e, urllib.error.URLError) and "CERTIFICATE" in str(e):
                konteks = ssl._create_unverified_context()
    raise SystemExit(f"Semua mirror Overpass gagal: {terakhir}")


def _kunci(p):
    return (round(p[0], 7), round(p[1], 7))


def susun_rings(ways):
    """Rangkai potongan way jadi ring tertutup. ways: list[list[(lon,lat)]]."""
    mulai = {}
    for w in ways:
        mulai.setdefault(_kunci(w[0]), []).append(w)
    rings = []
    sisa = list(ways)
    while sisa:
        ring = list(sisa.pop(0))
        while _kunci(ring[-1]) != _kunci(ring[0]):
            kandidat = mulai.get(_kunci(ring[-1]), [])
            lanjut = False
            for w in kandidat:
                if w not in sisa:
                    continue
                sisa.remove(w)
                if _kunci(w[-1]) == _kunci(ring[-1]):
                    ring.extend(w[-2::-1])   # diputar balik agar menyambung
                else:
                    ring.extend(w[1:])
                lanjut = True
                break
            if not lanjut:
                break
        if _kunci(ring[-1]) == _kunci(ring[0]) and len(ring) >= 4:
            rings.append(ring)
    return rings


def luas_ring(ring):
    """Luas kasar (shoelace, derajat) untuk memilih ring terluar."""
    s = 0.0
    for i in range(len(ring) - 1):
        x0, y0 = ring[i]
        x1, y1 = ring[i + 1]
        s += x0 * y1 - x1 * y0
    return abs(s) / 2


def utama():
    hasil = query()
    relasi = [e for e in hasil.get("elements", []) if e.get("type") == "relation"]
    way_tunggal = [e for e in hasil.get("elements", [])
                   if e.get("type") == "way" and "geometry" in e
                   and len(e["geometry"]) >= 4]
    if not relasi and not way_tunggal:
        raise SystemExit("Batas desa tidak ditemukan di OSM")
    print(f"Relation: {len(relasi)} | way tertutup: {len(way_tunggal)}")

    semua_ring = []
    for rel in relasi:
        ways_luar = []
        for m in rel.get("members", []):
            if m.get("role") != "outer" or "geometry" not in m:
                continue
            ways_luar.append([(p["lon"], p["lat"]) for p in m["geometry"]])
        rings = susun_rings(ways_luar)
        print(f"  {rel.get('tags', {}).get('name', '?')}: {len(ways_luar)} way outer -> "
              f"{len(rings)} ring")
        for r in rings:
            semua_ring.append((luas_ring(r), rel.get("tags", {}).get("name", ""), r))
    # way tunggal tertutup (batas tersimpan sebagai satu way)
    for w in way_tunggal:
        ring = [(p["lon"], p["lat"]) for p in w["geometry"]]
        if _kunci(ring[0]) == _kunci(ring[-1]):
            semua_ring.append((luas_ring(ring), w.get("tags", {}).get("name", ""), ring))
    if not semua_ring:
        raise SystemExit("Ring batas tidak berhasil disusun")

    semua_ring.sort(key=lambda t: t[0], reverse=True)
    luas, nama, ring = semua_ring[0]
    print(f"Dipakai: '{nama}' ring terluar, {len(ring)} titik")

    fc = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {
                "sumber": "OpenStreetMap admin_level=10",
                "nama": nama or NAMA_DESA,
                "jumlah_titik": len(ring),
            },
            "geometry": {"type": "Polygon", "coordinates": [ring]},
        }],
    }
    tujuan = os.path.join(DATA, "batas_osm.geojson")
    with open(tujuan, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False)
    print(f"Disimpan: {tujuan}")


if __name__ == "__main__":
    utama()
