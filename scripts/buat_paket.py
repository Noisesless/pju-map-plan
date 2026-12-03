# -*- coding: utf-8 -*-
"""Rakit paket produksi: peta 2D + peta 3D dalam SATU folder statis (satu port).

Struktur hasil:
    paket_produksi/
      index.html            peta 2D (data titik tertanam di dalamnya)
      vendor/               Leaflet dll.
      3d/index.html         peta 3D
      3d/app3d.js
      3d/vendor/            three.js r128 + OrbitControls
      3d/data/              peta3d.json, tanah.jpg, basemap_teknis.jpg
      server_web.py         server statis bawaan (folder jadi mandiri)
      nginx-pju.conf        contoh konfigurasi nginx untuk VPS

Link silang antar peta diubah otomatis menjadi relatif:
    peta 2D -> "3d/"   dan   peta 3D -> "../"
"""
import hashlib
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TUJU = os.path.join(ROOT, "paket_produksi")

URL_3D_DEV = "http://127.0.0.1:8767/"
URL_2D_DEV = "http://127.0.0.1:8766/"


def salin_folder(src, dst):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


def salin_file(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)


def ganti(path, lama, baru):
    with open(path, "r", encoding="utf-8") as f:
        s = f.read()
    if lama not in s:
        sys.exit("GAGAL: penanda %r tidak ditemukan di %s - jalankan ulang "
                 "buat_peta.py/cek versi dulu." % (lama, path))
    with open(path, "w", encoding="utf-8") as f:
        f.write(s.replace(lama, baru))


def ukuran_folder(path):
    total = 0
    for r, _, fs in os.walk(path):
        for f in fs:
            total += os.path.getsize(os.path.join(r, f))
    return total


def utama():
    web = os.path.join(ROOT, "web")
    web3d = os.path.join(ROOT, "web3d")
    for w in (web, web3d):
        if not os.path.isdir(w):
            sys.exit("GAGAL: %s tidak ada - jalankan buat_peta.py dan buat_peta3d.py dulu." % w)

    if os.path.isdir(TUJU):
        shutil.rmtree(TUJU)
    salin_folder(web, TUJU)                     # peta 2D di akar
    salin_folder(web3d, os.path.join(TUJU, "3d"))  # peta 3D di /3d/

    # sambungkan link silang menjadi relatif (produksi satu origin)
    ganti(os.path.join(TUJU, "index.html"), URL_3D_DEV, "3d/")
    ganti(os.path.join(TUJU, "3d", "app3d.js"), URL_2D_DEV, "..")

    # cache-busting otomatis (mengatasi header expires max CloudPanel nginx pada .js)
    h_json = hashlib.md5(open(os.path.join(TUJU, "3d", "data", "peta3d.json"), "rb").read()).hexdigest()[:8]
    ganti(os.path.join(TUJU, "3d", "app3d.js"), "data/peta3d.json?v=1", f"data/peta3d.json?v={h_json}")
    h_js = hashlib.md5(open(os.path.join(TUJU, "3d", "app3d.js"), "rb").read()).hexdigest()[:8]
    ganti(os.path.join(TUJU, "3d", "index.html"), "app3d.js?v=1", f"app3d.js?v={h_js}")

    # bawa server statis agar folder mandiri
    salin_file(os.path.join(ROOT, "scripts", "server_web.py"),
               os.path.join(TUJU, "server_web.py"))
    # dan contoh konfigurasi nginx (opsi deploy B)
    salin_file(os.path.join(ROOT, "deploy", "nginx-pju.conf"),
               os.path.join(TUJU, "nginx-pju.conf"))

    print("Paket produksi siap: %s (%.1f MB)" % (TUJU, ukuran_folder(TUJU) / 1e6))
    print("  /       -> peta 2D")
    print("  /3d/    -> peta 3D")
    print("Jalankan:  python %s --port 80 --host 0.0.0.0" %
          os.path.join(TUJU, "server_web.py"))


if __name__ == "__main__":
    utama()
