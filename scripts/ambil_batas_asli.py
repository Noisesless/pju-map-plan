"""Ekstrak batas Desa Bandingan Kecamatan Bawang dari data asli SIMTARU.

File asli kabupaten (I:\\tataruang2\\data_mentah\\batas_desa_asli.geojson,
278 desa) memuat TIGA desa bernama "Bandingan" — di Kec.Bawang, Kec.Rakit,
dan Kec.Sigaluh. Pemilihan harus berdasarkan nama + kecamatan, bukan urutan
fitur, agar batas yang dipakai benar-benar milik Kecamatan Bawang.

Keluaran: data_input/batas_desa_asli.geojson (fitur tunggal Bandingan/Bawang).
Jalankan: python scripts/ambil_batas_asli.py
"""

import json
import os

SUMBER = r"I:\tataruang2\data_mentah\batas_desa_asli.geojson"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data_input")
TUJUAN = os.path.join(DATA, "batas_desa_asli.geojson")

NAMA = "desa bandingan"
KECAMATAN = "bawang"


def nilai_teks(prop):
    for v in prop.values():
        if isinstance(v, str):
            yield v


def utama():
    d = json.load(open(SUMBER, encoding="utf-8"))
    cocok = []
    for i, f in enumerate(d["features"]):
        prop = f.get("properties", {})
        teks = [t.lower() for t in nilai_teks(prop)]
        if any(NAMA in t for t in teks) and any(KECAMATAN in t for t in teks):
            cocok.append((i, prop))
    print(f"Kandidat '{NAMA}' + '{KECAMATAN}': {len(cocok)}")
    for i, p in cocok:
        print(f"  fitur {i} -> {p}")
    if not cocok:
        raise SystemExit("Tidak ada fitur yang cocok")
    if len(cocok) > 1:
        raise SystemExit("Lebih dari satu fitur cocok — seleksi perlu diperketat")

    i, prop = cocok[0]
    fc = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {
                "sumber": "SIMTARU batas_administrasi (data mentah asli)",
                "objectid": prop.get("OBJECTID"),
                "nama_desa": prop.get("Nama_Desa_"),
                "kecamatan": prop.get("Kecamatan"),
                "kabupaten": prop.get("Kabupaten"),
            },
            "geometry": d["features"][i]["geometry"],
        }],
    }
    os.makedirs(DATA, exist_ok=True)
    with open(TUJUAN, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False)
    g = fc["features"][0]["geometry"]
    ring = g["coordinates"][0] if g["type"] == "Polygon" else g["coordinates"][0][0]
    print(f"Disimpan: {TUJUAN} ({len(ring)} titik ring luar)")


if __name__ == "__main__":
    utama()
