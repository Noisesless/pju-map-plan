"""Ambil jejak bangunan (building footprint) Desa Bandingan dari OpenStreetMap.

Query: semua way["building"] dalam bbox peta 3D (desa + padding 250 m),
keluaran geometry langsung (out geom), disimpan sebagai GeoJSON:
data_input/bangunan_osm.geojson.
Jalankan: python scripts/ambil_bangunan_osm.py
"""

import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data_input")
TUJUAN = os.path.join(DATA, "bangunan_osm.geojson")

# bbox identik dengan peta 3D: desa + 250 m (selatan, barat, utara, timur)
BBOX = (-7.4018, 109.6044, -7.3800, 109.6380)

MIRROR = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]


def konteks():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def ambil():
    lat0, lon0, lat1, lon1 = BBOX
    q = (
        f"[out:json][timeout:120];"
        f'way["building"]({lat0},{lon0},{lat1},{lon1});'
        f"out geom;"
    )
    data = urllib.parse.urlencode({"data": q}).encode()
    ctx = konteks()
    terakhir = None
    for url in MIRROR:
        for coba in range(2):
            try:
                print("Mencoba:", url)
                req = urllib.request.Request(
                    url, data=data,
                    headers={"User-Agent": "pju-bandingan-experimen/1.0"})
                with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
                    return json.load(r)
            except Exception as e:  # noqa: BLE001
                terakhir = e
                print(f"  gagal ({coba + 1}/2):", e)
                if isinstance(e, urllib.error.URLError) and "CERTIFICATE" in str(e):
                    ctx = ssl._create_unverified_context()
                time.sleep(3.0)
    raise SystemExit(f"Semua mirror Overpass gagal: {terakhir}")


def utama():
    hasil = ambil()
    ways = [e for e in hasil.get("elements", [])
            if e.get("type") == "way" and "geometry" in e
            and len(e["geometry"]) >= 4]
    print(f"Bangunan ditemukan: {len(ways)}")

    fitur = []
    for w in ways:
        pts = [[p["lon"], p["lat"]] for p in w["geometry"]]
        if pts[0] != pts[-1]:
            pts.append(pts[0])          # tutup ring
        tag = w.get("tags", {})
        fitur.append({
            "type": "Feature",
            "properties": {
                "id": w.get("id"),
                "jenis": tag.get("building", "yes"),
                "lantai": tag.get("building:levels"),
                "tinggi_m": tag.get("height"),
            },
            "geometry": {"type": "Polygon", "coordinates": [pts]},
        })

    fc = {
        "type": "FeatureCollection",
        "features": fitur,
        "sumber": "OpenStreetMap way[building]",
    }
    os.makedirs(DATA, exist_ok=True)
    with open(TUJUAN, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False)
    print(f"Disimpan: {TUJUAN} ({len(fitur)} poligon)")


if __name__ == "__main__":
    utama()
