"""
Generator peta interaktif PJU Desa Bandingan.

Membaca output/konteks_peta.json, pju_bandingan.geojson, panel_phb_pju.geojson,
jaringan_kabel.geojson, statistik.json -> web/index.html (data tertanam,
Leaflet dari web/vendor/).

Jalankan: python scripts/buat_peta.py   lalu buka web/index.html
"""

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "output")
WEB = os.path.join(ROOT, "web")


def muat(nama):
    with open(os.path.join(OUT, nama), encoding="utf-8") as f:
        return json.load(f)


def aman_html(objek):
    return json.dumps(objek, ensure_ascii=False).replace("</", "<\\/")


def fmt_id(n, desimal=0):
    s = f"{n:,.{desimal}f}"
    return s.replace(",", "@").replace(".", ",").replace("@", ".")


def main():
    konteks = muat("konteks_peta.json")
    pju = muat("pju_bandingan.geojson")
    panel_fc = muat("panel_phb_pju.geojson")
    kabel_fc = muat("jaringan_kabel.geojson")
    statistik = muat("statistik.json")

    lampu = [ft["properties"] | {"lat": ft["geometry"]["coordinates"][1],
                                 "lon": ft["geometry"]["coordinates"][0]}
             for ft in pju["features"]]
    panel = [ft["properties"] | {"lat": ft["geometry"]["coordinates"][1],
                                 "lon": ft["geometry"]["coordinates"][0]}
             for ft in panel_fc["features"]]
    kabel = [ft["geometry"]["coordinates"] for ft in kabel_fc["features"]]

    per_jalan = [
        {"nama": nama, "kelas": v["kelas"], "km": v["km"], "lampu": v["lampu"],
         "panel": v["panel"]}
        for nama, v in statistik["per_jalan"].items()
    ]
    per_jalan.sort(key=lambda x: -x["lampu"])

    total = statistik["total"]
    html = TEMPLET
    html = html.replace("__KONTEKS__", aman_html(konteks))
    html = html.replace("__LAMPU__", aman_html(lampu))
    html = html.replace("__PANEL__", aman_html(panel))
    html = html.replace("__KABEL__", aman_html(kabel))
    html = html.replace("__STATISTIK__", aman_html(statistik))
    html = html.replace("__PER_JALAN__", aman_html(per_jalan))
    html = html.replace("__JUMLAH_LAMPU__", fmt_id(statistik["jumlah_lampu"]))
    html = html.replace("__PANJANG_JALAN__", fmt_id(statistik["panjang_jalan_km"], 2))
    html = html.replace("__JUMLAH_PANEL__", fmt_id(statistik["jumlah_panel"]))
    html = html.replace("__DAYA_TOTAL__", fmt_id(total["daya_total_watt"] / 1000.0, 1))
    html = html.replace("__DROP_MAKS__", fmt_id(statistik["topologi"]["drop_maks_pct"], 2))
    html = html.replace("__TOTAL_INVESTASI__", fmt_id(total["biaya_investasi_rp"] / 1e9, 2))
    html = html.replace("__LISTRIK_METER__", fmt_id(statistik["biaya"]["listrik_meterisasi_tahunan_rp"] / 1e6, 1))
    html = html.replace("__LISTRIK_ABONEMEN__", fmt_id(statistik["biaya"]["listrik_abonemen_tahunan_rp"] / 1e6, 1))

    tujuan = os.path.join(WEB, "index.html")
    with open(tujuan, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Peta ditulis: {tujuan} ({os.path.getsize(tujuan) // 1024} KB)")


TEMPLET = r"""<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PJU Desa Bandingan — Eksperimen Topologi</title>
<link rel="stylesheet" href="vendor/leaflet.css">
<style>
  :root {
    --vibe-background: #0b0f14;
    --vibe-surface: rgba(18, 22, 28, .88);
    --vibe-surface-elevated: rgba(255, 255, 255, .05);
    --vibe-border: rgba(255, 255, 255, .12);
    --vibe-text-main: #e8e4da;
    --vibe-text-sub: #9aa3ad;
    --vibe-accent-1: #2dd4bf;
    --vibe-accent-2: #e0b84a;
    --radius-md: 12px;
    --vibe-transition: 180ms cubic-bezier(.2, .8, .2, 1);
    --tinggi: #ea580c; --sedang: #eab308; --rendah: #65a30d;
    --panel-warna: #2dd4bf; --kabel-warna: #38bdf8;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; height: 100%; overflow: hidden; font-family: "Segoe UI", system-ui, sans-serif;
    color: var(--vibe-text-main); background: var(--vibe-background); }
  #peta { position: absolute; inset: 0; }

  .panel {
    position: absolute; z-index: 1000; left: 14px; top: 14px; bottom: 14px;
    width: 340px; max-width: calc(100% - 28px);
    background: var(--vibe-surface); border: 1px solid var(--vibe-border); border-radius: var(--radius-md);
    backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
    box-shadow: 0 10px 30px rgba(0,0,0,.45);
    display: flex; flex-direction: column; overflow: hidden;
  }
  body.panel-sembunyi .panel { display: none; }

  .kepala { padding: 15px 16px 11px; border-bottom: 1px solid var(--vibe-border); position: relative; }
  .kepala h1 { margin: 0 28px 0 0; font-size: 15.5px; font-weight: 650; letter-spacing: -.01em; color: var(--vibe-text-main); }
  .kepala .sub { margin-top: 2px; font-size: 11.5px; color: var(--vibe-text-sub); }
  .cips { display: flex; gap: 5px; flex-wrap: wrap; margin-top: 10px; }
  .cip { background: var(--vibe-surface-elevated); border: 1px solid var(--vibe-border); border-radius: 7px;
         padding: 4px 8px; font-size: 11px; line-height: 1.25; color: var(--vibe-text-sub); }
  .cip b { display: block; font-size: 13px; color: var(--vibe-text-main); font-weight: 600; }

  .isi { flex: 1; overflow-y: auto; padding: 12px 16px; }
  .isi::-webkit-scrollbar { width: 7px; }
  .isi::-webkit-scrollbar-thumb { background: rgba(255,255,255,.14); border-radius: 4px; }

  .bagian { margin-bottom: 15px; }
  .bagian h2 { font-size: 10.5px; text-transform: uppercase; letter-spacing: .09em;
               color: var(--vibe-text-sub); margin: 0 0 7px; }

  .saring { display: flex; flex-wrap: wrap; gap: 6px; }
  .tombol-saring { cursor: pointer; user-select: none; font-size: 12px; padding: 5px 10px;
    border: 1px solid var(--vibe-border); border-radius: 999px; background: var(--vibe-surface-elevated);
    color: var(--vibe-text-main); display: inline-flex; align-items: center; gap: 6px;
    transition: background var(--vibe-transition), opacity var(--vibe-transition); }
  .tombol-saring:hover { background: rgba(255,255,255,.10); }
  .tombol-saring .bulat { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
  .tombol-saring.mati { opacity: .35; }

  table.desa { width: 100%; border-collapse: collapse; font-size: 12px; }
  table.desa th { text-align: left; font-weight: 600; color: var(--vibe-text-sub); font-size: 11px;
    padding: 4px 6px; border-bottom: 1px solid var(--vibe-border); cursor: pointer; white-space: nowrap; }
  table.desa td { padding: 5px 6px; border-bottom: 1px solid rgba(255,255,255,.06); color: var(--vibe-text-main); }
  table.desa tr.baris-desa { cursor: pointer; transition: background var(--vibe-transition); }
  table.desa tr.baris-desa:hover { background: rgba(255,255,255,.06); }
  table.desa td.ka, table.desa th.ka { text-align: right; font-variant-numeric: tabular-nums; }

  .legenda { font-size: 12px; display: grid; gap: 5px; color: var(--vibe-text-sub); }
  .legenda .item { display: flex; align-items: center; gap: 8px; }
  .legenda .swatch { width: 14px; height: 14px; border-radius: 3px; flex: none; }
  .legenda .garis { width: 20px; height: 3px; border-radius: 2px; flex: none; }
  .legenda .diamon { width: 10px; height: 10px; background: var(--panel-warna);
    border: 2px solid #0b0f14; outline: 1px solid #2dd4bf; transform: rotate(45deg); flex: none; }

  .catatan { font-size: 11px; color: var(--vibe-text-sub); line-height: 1.5; }
  .catatan b { color: var(--vibe-text-main); }

  .tombol-panel { position: absolute; z-index: 1000; left: 14px; top: 14px;
    background: var(--vibe-surface); border: 1px solid var(--vibe-border); border-radius: 10px;
    padding: 9px 13px; font-size: 13px; color: var(--vibe-text-main); cursor: pointer;
    backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
    box-shadow: 0 10px 24px rgba(0,0,0,.4); display: none; }
  body.panel-sembunyi .tombol-panel { display: inline-flex; align-items: center; gap: 6px; }
  .tombol-3d { position: absolute; z-index: 1000; right: 14px; top: 14px;
    background: var(--vibe-accent-1); color: #062a26; border: 0; border-radius: 10px;
    padding: 9px 14px; font-size: 13px; font-weight: 650; cursor: pointer;
    display: inline-flex; align-items: center; gap: 7px;
    box-shadow: 0 8px 22px rgba(45,212,191,.28); transition: filter var(--vibe-transition); }
  .tombol-3d:hover { filter: brightness(1.08); }
  .tutup-panel { position: absolute; right: 10px; top: 10px; border: 0; background: none;
    font-size: 18px; color: var(--vibe-text-sub); cursor: pointer; line-height: 1; padding: 4px 6px; }
  .tutup-panel:hover { color: var(--vibe-text-main); }

  .leaflet-popup-content-wrapper, .leaflet-popup-tip {
    background: rgba(18, 22, 28, .94) !important; color: var(--vibe-text-main) !important;
    border: 1px solid var(--vibe-border); box-shadow: 0 10px 28px rgba(0,0,0,.55) !important;
  }
  .leaflet-popup-content-wrapper { border-radius: 10px !important; }
  .leaflet-container a.leaflet-popup-close-button { color: var(--vibe-text-sub) !important; }
  .popup-id { font-weight: 650; font-size: 13px; margin-bottom: 4px; color: var(--vibe-text-main); }
  .popup-tabel { font-size: 12px; border-collapse: collapse; }
  .popup-tabel td { padding: 1.5px 8px 1.5px 0; }
  .popup-tabel td:first-child { color: var(--vibe-text-sub); }
  .tag-prio { display: inline-block; padding: 1px 7px; border-radius: 999px; color: #fff;
    font-size: 11px; font-weight: 600; }

  .ikon-phb { background: none; border: none; }
  .ikon-phb .bentuk { width: 14px; height: 14px; background: var(--panel-warna);
    border: 2px solid #0b0f14; outline: 1px solid #2dd4bf; transform: rotate(45deg); }

  /* kompas utara — kanan-atas, di bawah tombol Peta 3D */
  #kompas { position: fixed; right: 14px; top: 60px; width: 56px; height: 56px; z-index: 900;
    border-radius: 50%; background: rgba(11,18,32,.65); border: 1px solid rgba(255,255,255,.18);
    box-shadow: 0 8px 22px rgba(2,6,23,.45); backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px); padding: 5px; }
  #kompas svg { width: 100%; height: 100%; display: block; }

  /* kontrol leaflet gaya kaca, seragam dengan tema, tepat di bawah kompas */
  .leaflet-top.leaflet-right { top: 124px; right: 4px; z-index: 900; }
  .leaflet-bottom.leaflet-right { z-index: 500; }
  .leaflet-bar, .leaflet-control-layers { border: 1px solid rgba(255,255,255,.18) !important;
    border-radius: 10px !important; box-shadow: 0 8px 22px rgba(2,6,23,.45) !important; }
  .leaflet-bar a { background: rgba(18,22,28,.88) !important; color: #e8e4da !important;
    border-bottom: 1px solid rgba(255,255,255,.12) !important; }
  .leaflet-bar a:last-child { border-bottom: 0 !important; }
  .leaflet-bar a:hover { background: rgba(30,41,59,.96) !important; }
  .leaflet-control-layers { background: rgba(18,22,28,.88) !important; color: #e8e4da;
    backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px); }
  .leaflet-control-layers-toggle { width: 32px !important; height: 32px !important;
    background-size: 18px 18px !important; filter: none !important;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23e8e4da' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolygon points='12 2 2 7 12 12 22 7 12 2'/%3E%3Cpolyline points='2 17 12 22 22 17'/%3E%3Cpolyline points='2 12 12 17 22 12'/%3E%3C/svg%3E") !important; }
  .leaflet-control-layers-expanded { padding: 10px 12px; font-size: 12px; min-width: 170px; }
  .leaflet-control-layers-expanded label { margin: 3px 0; }
  .leaflet-control-layers-separator { border-top: 1px solid rgba(255,255,255,.14) !important; }

  @media (max-width: 640px) {
    .panel { left: 10px; right: 10px; width: auto; max-width: none; top: auto; bottom: 10px;
      height: 42dvh; border-radius: 14px; }
    .tombol-panel { left: 10px; top: 10px; padding: 8px 12px; }
    .tombol-3d { right: 10px; top: 10px; padding: 8px 12px; font-size: 12.5px; }
    #kompas { right: 10px; top: 54px; width: 48px; height: 48px; }
    .leaflet-top.leaflet-right { top: 108px; right: 0; }
  }
</style>
</head>
<body>
<div id="peta"></div>

<button class="tombol-panel" id="tombolPanel">&#9776;&nbsp; Panel</button>
<button class="tombol-3d" id="tombol3d" title="Buka peta 3D (three.js)">
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>
  <span>Peta 3D</span>
</button>
<div id="kompas" title="Utara — peta menghadap utara">
  <svg viewBox="0 0 100 100" aria-hidden="true">
    <circle cx="50" cy="50" r="44" fill="none" stroke="rgba(255,255,255,.30)" stroke-width="1.5"/>
    <circle cx="50" cy="50" r="33" fill="none" stroke="rgba(255,255,255,.10)" stroke-width="1"/>
    <g stroke="rgba(255,255,255,.38)" stroke-width="1.2">
      <line x1="69.5" y1="16.2" x2="72"   y2="11.9"/>
      <line x1="83.8" y1="30.5" x2="88.1" y2="28"/>
      <line x1="83.8" y1="69.5" x2="88.1" y2="72"/>
      <line x1="69.5" y1="83.8" x2="72"   y2="88.1"/>
      <line x1="30.5" y1="83.8" x2="28"   y2="88.1"/>
      <line x1="16.2" y1="69.5" x2="11.9" y2="72"/>
      <line x1="16.2" y1="30.5" x2="11.9" y2="28"/>
      <line x1="30.5" y1="16.2" x2="28"   y2="11.9"/>
    </g>
    <g stroke="rgba(255,255,255,.65)" stroke-width="1.8">
      <line x1="50" y1="14" x2="50" y2="6"/>
      <line x1="86" y1="50" x2="94" y2="50"/>
      <line x1="50" y1="86" x2="50" y2="94"/>
      <line x1="14" y1="50" x2="6"  y2="50"/>
    </g>
    <g font-size="9" font-weight="700" text-anchor="middle"
       font-family="system-ui, 'Segoe UI', Arial, sans-serif" fill="rgba(255,255,255,.88)">
      <text x="50" y="24" fill="#ff9a8a">U</text>
      <text x="79" y="53">T</text>
      <text x="50" y="82">S</text>
      <text x="21" y="53">B</text>
    </g>
    <polygon points="50,27 54.5,52.5 50,47.5 45.5,52.5" fill="#ff5b45"/>
    <polygon points="50,73 54.5,47.5 50,52.5 45.5,47.5" fill="#d7dee8"/>
    <circle cx="50" cy="50" r="3.2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.2"/>
  </svg>
</div>

<aside class="panel" id="panel">
  <div class="kepala">
    <button class="tutup-panel" id="tutupPanel" title="Sembunyikan panel">&times;</button>
    <h1>Usulan PJU — Desa Bandingan</h1>
    <div class="sub">Kec. Bawang, Banjarnegara &middot; topologi PHB-PJU & titik lampu</div>
    <div class="cips">
      <div class="cip"><b>__JUMLAH_LAMPU__</b> titik lampu</div>
      <div class="cip"><b>__PANJANG_JALAN__</b> km jalan</div>
      <div class="cip"><b>__JUMLAH_PANEL__</b> panel PHB</div>
      <div class="cip"><b>__DAYA_TOTAL__</b> kW</div>
      <div class="cip"><b>__DROP_MAKS__%</b> drop maks</div>
      <div class="cip"><b>Rp __TOTAL_INVESTASI__ M</b> investasi</div>
    </div>
  </div>

  <div class="isi">
    <div class="bagian">
      <h2>Saring titik</h2>
      <div class="saring" id="saringPrio"></div>
      <div class="saring" id="saringKelas" style="margin-top:6px"></div>
    </div>

    <div class="bagian">
      <h2>Rekap per jalan</h2>
      <table class="desa" id="tabelDesa">
        <thead><tr>
          <th data-k="nama">Jalan</th><th class="ka" data-k="km">km</th>
          <th class="ka" data-k="lampu">Titik</th><th class="ka" data-k="panel">Panel</th>
        </tr></thead>
        <tbody></tbody>
      </table>
    </div>

    <div class="bagian">
      <h2>Legenda</h2>
      <div class="legenda" id="legenda"></div>
    </div>

    <div class="bagian catatan" id="catatanAsumsi"></div>
  </div>
</aside>

<script src="vendor/leaflet.js"></script>
<script>
const KONTEKS = __KONTEKS__;
const LAMPU = __LAMPU__;
const PANEL = __PANEL__;
const KABEL = __KABEL__;
const STATISTIK = __STATISTIK__;
const PER_JALAN = __PER_JALAN__;

const WARNA_PRIO = { TINGGI: '#c2410c', SEDANG: '#b98a0c', RENDAH: '#5f7f61' };
const WARNA_JALAN = { arteri: '#a63a26', kolektor: '#8a6a1f', lokal: '#3d6b9e', lingkungan: '#7f97a8' };
const LEBAR_JALAN = { arteri: 5, kolektor: 4, lokal: 3, lingkungan: 2.2 };
const NAMA_KELAS = { arteri: 'Arteri', kolektor: 'Kolektor', lokal: 'Lokal', lingkungan: 'Lingkungan/desa' };

const fmt = n => n.toLocaleString('id-ID');
const fmt1 = n => n.toLocaleString('id-ID', { maximumFractionDigits: 2 });

const peta = L.map('peta', { zoomControl: false, preferCanvas: true, minZoom: 13, maxZoom: 18 });
L.control.zoom({ position: 'topright' }).addTo(peta);

function opsiPadPeta() {
  const terbuka = !document.body.classList.contains('panel-sembunyi');
  if (window.innerWidth > 640) {
    return { paddingTopLeft: [terbuka ? 364 : 16, 16], paddingBottomRight: [16, 16], maxZoom: 17 };
  }
  return { paddingTopLeft: [16, 16], paddingBottomRight: [16, terbuka ? Math.round(window.innerHeight * 0.44) : 16], maxZoom: 17 };
}

const basemaps = {
  'Peta dasar': L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxNativeZoom: 18, maxZoom: 18, attribution: '&copy; OpenStreetMap contributors'
  }),
  'Citra satelit': L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
    maxNativeZoom: 17, maxZoom: 18, attribution: 'Esri, Maxar, Earthstar Geographics'
  }),
  'Terang': L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png', {
    maxNativeZoom: 18, maxZoom: 18, attribution: '&copy; OpenStreetMap, &copy; CARTO'
  })
};
basemaps['Citra satelit'].addTo(peta);

// batas desa
const layerBatas = L.geoJSON(KONTEKS.batas, {
  style: { color: '#4b5563', weight: 2, fillColor: '#9aa5b1', fillOpacity: 0.05 }
}).addTo(peta);
peta.fitBounds(layerBatas.getBounds().pad(0.04), opsiPadPeta());

// permukiman
const layerPerm = L.featureGroup();
KONTEKS.permukiman.forEach(g => {
  layerPerm.addLayer(L.geoJSON(g, {
    style: { color: '#d9a441', weight: 0.6, fillColor: '#d9a441', fillOpacity: 0.14 }
  }));
});
layerPerm.addTo(peta);

// sungai
const layerSungai = L.featureGroup();
KONTEKS.sungai.forEach(g => {
  layerSungai.addLayer(L.geoJSON(g, {
    style: { color: '#4b8bb5', weight: 2, opacity: 0.7 }
  }));
});
layerSungai.addTo(peta);

// jalan
const layerRuas = {};
Object.keys(WARNA_JALAN).forEach(k => { layerRuas[k] = L.featureGroup(); });
KONTEKS.ruas.forEach(r => {
  const garis = L.polyline(r.line.map(c => [c[1], c[0]]), {
    color: WARNA_JALAN[r.kelas], weight: LEBAR_JALAN[r.kelas], opacity: 0.85
  });
  garis.bindPopup(`<div class="popup-id">${r.nama}</div>
    <table class="popup-tabel">
      <tr><td>Kelas</td><td>${NAMA_KELAS[r.kelas]}</td></tr>
      <tr><td>Sumber data</td><td>${r.sumber}</td></tr>
      <tr><td>Panjang</td><td>${fmt1(r.panjang_m / 1000)} km</td></tr>
    </table>`);
  layerRuas[r.kelas].addLayer(garis);
});
Object.values(layerRuas).forEach(g => g.addTo(peta));

// jaringan kabel (tidak aktif bawaan)
const layerKabel = L.featureGroup();
KABEL.forEach(k => {
  layerKabel.addLayer(L.polyline(k.map(c => [c[1], c[0]]), {
    color: '#155e75', weight: 1.6, opacity: 0.55, dashArray: '5 4'
  }));
});

// panel PHB-PJU
const layerPanel = L.featureGroup();
PANEL.forEach(p => {
  const ikon = L.divIcon({ className: 'ikon-phb', iconSize: [16, 16], iconAnchor: [8, 8],
    html: '<div class="bentuk"></div>' });
  const m = L.marker([p.lat, p.lon], { icon: ikon });
  m.bindPopup(`<div class="popup-id">${p.id} — PHB-PJU</div>
    <table class="popup-tabel">
      <tr><td>Skema</td><td>${p.skema}</td></tr>
      <tr><td>Lampu dilayani</td><td>${p.jumlah_lampu} titik</td></tr>
      <tr><td>Daya</td><td>${fmt1(p.daya_kw)} kW (${p.daya_va} VA, ${p.arus_a} A)</td></tr>
      <tr><td>Jaringan</td><td>${fmt1(p.jaringan_m / 1000)} km, kabel ${p.kabel}</td></tr>
      <tr><td>Jatuh tegangan</td><td>${fmt1(p.drop_pct)}% (maks 5%)</td></tr>
      <tr><td>Ruas utama</td><td>${p.ruas_utama}</td></tr>
    </table>
    <div style="font-size:11px;color:#6b7280;margin-top:4px">
      Isi panel: KWH meter P3, MCB/MCCB, kontaktor, timer astronomi/photocell, SPD.<br>
      Pembumian &le; 5 &Omega; (PUIL). Lokasi final menunggu survei trafo/JTR PLN terdekat.</div>`);
  m.bindTooltip(`${p.id} · ${p.jumlah_lampu} titik`, { direction: 'top' });
  layerPanel.addLayer(m);
});
layerPanel.addTo(peta);

// titik lampu
const lampuAktif = L.featureGroup().addTo(peta);

function gambarLampu() {
  lampuAktif.clearLayers();
  const tampil = LAMPU.filter(l =>
    saring.prio.has(l.prioritas) && saring.kelas.has(l.kelas));
  tampil.forEach(l => {
    const m = L.circleMarker([l.lat, l.lon], {
      radius: l.prioritas === 'TINGGI' ? 5.5 : 4,
      color: '#ffffff', weight: 1.2, fillColor: WARNA_PRIO[l.prioritas], fillOpacity: 0.92
    });
    m.bindPopup(popupLampu(l));
    m.bindTooltip(`${l.id} · ${l.nama_jalan}`, { direction: 'top' });
    lampuAktif.addLayer(m);
  });
  document.getElementById('hitungTampil').textContent = fmt(tampil.length);
}

function popupLampu(l) {
  return `<div class="popup-id">${l.id}</div>
    <table class="popup-tabel">
      <tr><td>Jalan</td><td>${l.nama_jalan}</td></tr>
      <tr><td>Kelas</td><td>${NAMA_KELAS[l.kelas]} (${l.sumber})</td></tr>
      <tr><td>Prioritas</td><td><span class="tag-prio" style="background:${WARNA_PRIO[l.prioritas]}">${l.prioritas}</span></td></tr>
      <tr><td>Lampu</td><td>${l.watt} W LED &middot; tiang ${fmt1(l.tinggi_tiang)} m</td></tr>
      <tr><td>Penempatan</td><td>sisi ${l.sisi}, jarak ${l.jarak} m</td></tr>
      <tr><td>Zona</td><td>${l.zona}</td></tr>
      <tr><td>Panel</td><td>${l.panel_id || '—'}</td></tr>
      <tr><td>Alasan</td><td>${l.alasan}</td></tr>
    </table>`;
}

const saring = { prio: new Set(['TINGGI', 'SEDANG', 'RENDAH']), kelas: new Set(Object.keys(WARNA_JALAN)) };

function buatSaringan(idWadah, kunci, daftar) {
  const wadah = document.getElementById(idWadah);
  daftar.forEach(item => {
    const b = document.createElement('button');
    b.className = 'tombol-saring';
    b.innerHTML = (item.warna ? `<span class="bulat" style="background:${item.warna}"></span>` : '') + item.label;
    b.onclick = () => {
      if (saring[kunci].has(item.nilai)) { saring[kunci].delete(item.nilai); b.classList.add('mati'); }
      else { saring[kunci].add(item.nilai); b.classList.remove('mati'); }
      gambarLampu();
    };
    wadah.appendChild(b);
  });
}
buatSaringan('saringPrio', 'prio', [
  { nilai: 'TINGGI', label: 'Prioritas tinggi', warna: WARNA_PRIO.TINGGI },
  { nilai: 'SEDANG', label: 'Sedang', warna: WARNA_PRIO.SEDANG },
  { nilai: 'RENDAH', label: 'Rendah', warna: WARNA_PRIO.RENDAH },
]);
buatSaringan('saringKelas', 'kelas', Object.keys(WARNA_JALAN).map(k => ({
  nilai: k, label: NAMA_KELAS[k], warna: WARNA_JALAN[k]
})));

// tabel per jalan
let urut = { k: 'lampu', naik: false };
function renderTabel() {
  const tbody = document.querySelector('#tabelDesa tbody');
  tbody.innerHTML = '';
  const baris = [...PER_JALAN].sort((a, b) => {
    const cmp = a[urut.k] < b[urut.k] ? -1 : (a[urut.k] > b[urut.k] ? 1 : 0);
    return urut.naik ? cmp : -cmp;
  });
  baris.forEach(d => {
    const tr = document.createElement('tr');
    tr.className = 'baris-desa';
    tr.innerHTML = `<td>${d.nama} <span style="color:${WARNA_JALAN[d.kelas]};font-size:10px">&#9632;</span></td>
      <td class="ka">${fmt1(d.km)}</td><td class="ka">${fmt(d.lampu)}</td><td class="ka">${d.panel}</td>`;
    tr.onclick = () => fokusJalan(d.nama);
    tbody.appendChild(tr);
  });
}
document.querySelectorAll('#tabelDesa th').forEach(th => {
  th.onclick = () => {
    const k = th.dataset.k;
    urut = { k, naik: urut.k === k ? !urut.naik : false };
    renderTabel();
  };
});

function fokusJalan(nama) {
  const ruas = KONTEKS.ruas.filter(r => r.nama === nama);
  if (!ruas.length) return;
  const b = L.latLngBounds(ruas.flatMap(r => r.line.map(c => [c[1], c[0]])));
  peta.fitBounds(b.pad(0.15), opsiPadPeta());
}

// legenda
document.getElementById('legenda').innerHTML = `
  <div class="item"><span class="diamon"></span>Panel PHB-PJU (KWH meter P3)</div>
  <div class="item"><span class="garis" style="background:#155e75;opacity:.6"></span>Jaringan kabel TIC</div>
  <div class="item"><span class="garis" style="background:${WARNA_JALAN.arteri}"></span>Jalan arteri (berhadapan, 40 m)</div>
  <div class="item"><span class="garis" style="background:${WARNA_JALAN.kolektor}"></span>Jalan kolektor (selang-seling, 32 m)</div>
  <div class="item"><span class="garis" style="background:${WARNA_JALAN.lokal}"></span>Jalan lokal (satu sisi, 28 m)</div>
  <div class="item"><span class="garis" style="background:${WARNA_JALAN.lingkungan}"></span>Jalan lingkungan (satu sisi, 26 m)</div>
  <div class="item"><span class="swatch" style="background:rgba(217,164,65,.4)"></span>Kawasan permukiman (pola ruang)</div>
  <div class="item"><span class="garis" style="background:#4b8bb5;height:2px"></span>Sungai</div>`;

// catatan
const a = STATISTIK.asumsi;
const t = STATISTIK.topologi;
const bi = STATISTIK.biaya;
document.getElementById('catatanAsumsi').innerHTML =
  `<b>Landasan.</b> Permenhub PM 27/2018 & SNI 7391:2008 — jarak antar tiang
   3&ndash;4 &times; tinggi tiang: lokal/lingkungan H ${a.kelas.lokal.tinggi_m}&ndash;${a.kelas.lingkungan.tinggi_m} m
   (jarak ${a.kelas.lingkungan.jarak_m}&ndash;${a.kelas.lokal.jarak_m} m, satu sisi),
   kolektor H ${a.kelas.kolektor.tinggi_m} m (32 m, selang-seling),
   arteri H ${a.kelas.arteri.tinggi_m} m (40 m, berhadapan).
   Jarak diperapat ${a.densifikasi_persen}% di simpangan (radius ${a.radius_simpangan_m} m)
   dan tikungan tajam (&ge;25&deg;).<br><br>
   <b>Topologi.</b> Panel PHB-PJU maks. ${a.maks_run_panel_m} m jaringan per arah, 1 KWH meter P3 per panel.
   Kabel TIC 2&times;10 mm&sup2; (naik 2&times;16 bila perlu) &mdash; ${t.kabel_2x16} panel perlu 2&times;16.
   Drop maks jaringan ${fmt1(t.drop_maks_pct)}% (batas 5%). Panjang kabel ${fmt1(t.panjang_jaringan_km)} km.
   ${t.kandidat_pjuts} panel berstatus kandidat PJUTS (jauh dari permukiman, perlu survei JTR).<br><br>
   <b>Biaya & energi (indikatif).</b> Investasi Rp ${fmt(bi.investasi_total_rp)}
   (tiang ${fmt(bi.tiang_lampu_rp)}, panel ${fmt(bi.panel_phb_rp)}, kabel ${fmt(bi.kabel_rp)}).
   Listrik meterisasi Rp ${fmt(bi.listrik_meterisasi_tahunan_rp)}/th (${fmt(bi.kwh_per_tahun)} kWh,
   ${a.jam_nyala} jam/malam) vs abonemen Rp ${fmt(bi.listrik_abonemen_tahunan_rp)}/th
   (${a.jam_abonemen_bulan} jam/bln flat).<br><br>
   <b>Data.</b> SIMTARU Kab. Banjarnegara via github.com/Noisesless/exposedland +
   jalan OpenStreetMap (potongan di dalam batas desa). Usulan otomatis utk eksperimen —
   bukan DED final; lokasi panel menunggu survei trafo/JTR PLN, pembumian &le;5 &Omega;, dan
   verifikasi lapangan (pohon, tikungan, jembatan).`;

L.control.layers(basemaps, {
  'Batas desa': layerBatas,
  'Kawasan permukiman': layerPerm,
  'Sungai': layerSungai,
  'Panel PHB-PJU': layerPanel,
  'Jaringan kabel': layerKabel,
  'Titik lampu': lampuAktif
}, { position: 'topright', collapsed: true }).addTo(peta);

document.getElementById('tutupPanel').onclick = () => document.body.classList.add('panel-sembunyi');
document.getElementById('tombolPanel').onclick = () => document.body.classList.remove('panel-sembunyi');
document.getElementById('tombol3d').onclick = () => { window.location.href = 'http://127.0.0.1:8767/'; };

const span = document.createElement('div');
span.className = 'sub';
span.style.marginTop = '8px';
span.innerHTML = 'Titik tampil: <b id="hitungTampil">…</b> dari ' + fmt(LAMPU.length) +
  ' &middot; <span style="color:' + WARNA_PRIO.TINGGI + '">tinggi</span> ' +
  fmt(LAMPU.filter(l => l.prioritas === 'TINGGI').length) +
  ' &middot; <span style="color:' + WARNA_PRIO.SEDANG + '">sedang</span> ' +
  fmt(LAMPU.filter(l => l.prioritas === 'SEDANG').length) +
  ' &middot; <span style="color:' + WARNA_PRIO.RENDAH + '">rendah</span> ' +
  fmt(LAMPU.filter(l => l.prioritas === 'RENDAH').length);
document.querySelector('.kepala').appendChild(span);

gambarLampu();
renderTabel();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
