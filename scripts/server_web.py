# -*- coding: utf-8 -*-
"""Server web statis satu port untuk peta PJU.

Pemakaian:
    python scripts/server_web.py                          # sajikan paket_produksi, port 8080
    python scripts/server_web.py --port 80 --host 0.0.0.0 # produksi
    python server_web.py --port 8080                      # dari dalam paket_produksi
"""
import argparse
import functools
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


def utama():
    sini = os.path.dirname(os.path.abspath(__file__))
    # dipanggil dari repo -> paket_produksi/; dipanggil dari dalam paket -> foldernya sendiri
    if os.path.isfile(os.path.join(sini, "index.html")):
        root_bawaan = sini
    else:
        root_bawaan = os.path.join(os.path.dirname(sini), "paket_produksi")

    ap = argparse.ArgumentParser(description="Server statis satu port untuk peta PJU")
    ap.add_argument("--root", default=root_bawaan, help="folder situs (berisi index.html)")
    ap.add_argument("--host", default="", help="kosong = semua antarmuka (0.0.0.0)")
    ap.add_argument("--port", type=int, default=8080)
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    if not os.path.isfile(os.path.join(root, "index.html")):
        sys.exit("Folder %s tidak berisi index.html - jalankan scripts/buat_paket.py dulu." % root)

    handler = functools.partial(SimpleHTTPRequestHandler, directory=root)
    ThreadingHTTPServer.allow_reuse_address = True
    httpd = ThreadingHTTPServer((a.host, a.port), handler)
    httpd.daemon_threads = True
    alamat = a.host if a.host else "0.0.0.0"
    print("Menyajikan %s" % root)
    print("   http://%s:%d/      (peta 2D)" % (alamat if alamat != "0.0.0.0" else "127.0.0.1", a.port))
    print("   http://%s:%d/3d/   (peta 3D)" % (alamat if alamat != "0.0.0.0" else "127.0.0.1", a.port))
    print("Ctrl+C untuk berhenti.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    utama()
