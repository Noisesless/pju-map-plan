"""Ambil jaringan jalan desa dari OpenStreetMap (Overpass API) untuk bbox desa.

Hasil: data_input/jalan_osm.geojson — belum diklip batas desa (diklip generator).
Jalankan sekali: python scripts/ambil_osm.py
"""

import json
import math
import os
import ssl
import sys
import urllib.error
import urllib.request
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data_input")

MIRROR = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

# kelas jalan bermotor yang relevan utk PJU desa
HIGHWAY = "primary|secondary|tertiary|unclassified|residential|living_street|service|track"


def bbox_dari_batas(buffer_m=150.0):
    with open(os.path.join(DATA, "batas_desa.geojson"), encoding="utf-8") as f:
        fc = json.load(f)
    xs, ys = [], []
    for ft in fc["features"]:
        for poly in (ft["geometry"]["coordinates"] if ft["geometry"]["type"] == "MultiPolygon"
                     else [ft["geometry"]["coordinates"]]):
            for ring in poly:
                for c in ring:
                    xs.append(c[0])
                    ys.append(c[1])
    lat0 = (min(ys) + max(ys)) / 2
    kx = 111_320.0 * math.cos(math.radians(lat0))
    return (min(ys) - buffer_m / 110_574.0, min(xs) - buffer_m / kx,
            max(ys) + buffer_m / 110_574.0, max(xs) + buffer_m / kx)


def query(bboxes):
    q = (
        f'[out:json][timeout:90];'
        f'way["highway"~"^({HIGHWAY})$"]({bboxes[0]:.6f},{bboxes[1]:.6f},{bboxes[2]:.6f},{bboxes[3]:.6f});'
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
            req = urllib.request.Request(url, data=data, headers={"User-Agent": "pju-bandingan-experimen/1.0"})
            with urllib.request.urlopen(req, timeout=120, context=konteks) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001 — coba mirror berikutnya
            terakhir = e
            print("  gagal:", e)
            if isinstance(e, urllib.error.URLError) and "CERTIFICATE" in str(e):
                konteks = ssl._create_unverified_context()  # cadangan terakhir
    raise SystemExit(f"Semua mirror Overpass gagal: {terakhir}")


def utama():
    bb = bbox_dari_batas()
    print(f"BBox desa (+150 m): {bb}")
    hasil = query(bb)
    elemen = [e for e in hasil.get("elements", []) if e.get("type") == "way" and "geometry" in e]
    print(f"Jalan OSM diterima: {len(elemen)}")
    fitur = []
    for e in elemen:
        tag = e.get("tags", {})
        koord = [[n["lon"], n["lat"]] for n in e["geometry"]]
        fitur.append({
            "type": "Feature",
            "properties": {
                "osm_id": e["id"],
                "highway": tag.get("highway", ""),
                "nama": tag.get("name", ""),
                "permukaan": tag.get("surface", ""),
            },
            "geometry": {"type": "LineString", "coordinates": koord},
        })
    fc = {"type": "FeatureCollection", "name": "jalan_osm_bandingan", "features": fitur}
    tujuan = os.path.join(DATA, "jalan_osm.geojson")
    with open(tujuan, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False)
    print(f"Disimpan: {tujuan} ({len(fitur)} fitur)")


if __name__ == "__main__":
    sys.exit(utama())
