/* Peta 3D PJU Desa Bandingan — Three.js (vendor dari repo exposedland).
   Satuan dunia = 1 meter. x = timur, z = selatan (utara = -z), y = elevasi. */

const WARNA = {
  langit_siang: 0x9db8cc, langit_malam: 0x0b1526,
  kabut_siang: 0xaec3d4, kabut_malam: 0x0d1a2b,
  jalan: { arteri: 0x454b57, kolektor: 0x50565f, lokal: 0x5a5f66, lingkungan: 0x646870 },
  lebar_jalan: { arteri: 8, kolektor: 6, lokal: 4.5, lingkungan: 3 },
  radius_cahaya: { arteri: 14, kolektor: 11, lokal: 9, lingkungan: 7.5 },
  prioritas: { TINGGI: 0xe8763a, SEDANG: 0xd9b430, RENDAH: 0x8fb573 },
  nama_prio: { TINGGI: 'Tinggi', SEDANG: 'Sedang', RENDAH: 'Rendah' },
  nama_kelas: { arteri: 'Arteri', kolektor: 'Kolektor', lokal: 'Lokal', lingkungan: 'Lingkungan' },
  panel: 0x0f766e, kabel: 0x1d8a9c, sungai: 0x4b8bb5, batas: 0xffe066, permukiman: 0xe0b84a,
};

let renderer, scene, camera, controls, dem, D;
let malam = false, relief = 1.5, faktorRadius = 1;
let datum = 0, rentangRelief = 1;   // datum = elevasi minimum desa (m)
const lapisanObj = {};      // nama -> Object3D utk toggle
const lampuInst = {};       // referensi instanced mesh utk raycast
const daftarLampu = [], daftarPanel = [];
let kameraAnim = null;      // penerbangan kamera, pola animateCameraTo di 3d.js repo
let waktuAnim = 0;          // akumulator denyut cahaya
let matTanah = null, teksturTanah = null, teksturTeknis = null, basemapTeknis = false;
let meshTerrain = null;   // mesh terrain untuk raycast zoom-ke-kursor
const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();

window.addEventListener('error', e => {
  const el = document.getElementById('muatTeks');
  if (el) {
    document.getElementById('muat').style.display = 'flex';
    el.textContent = 'Kesalahan: ' + e.message;
  }
});

// ---------------------------------------------------------------------------
init().catch(e => {
  document.getElementById('muatTeks').textContent = 'Gagal memuat: ' + e.message;
  console.error(e);
});

async function init() {
  const resp = await fetch('data/peta3d.json?v=1', { cache: 'no-cache' });
  if (!resp.ok) throw new Error('peta3d.json tidak bisa dibaca');
  D = await resp.json();
  dem = D.dem;
  // nolkan datum: terrain y = (elev - elevasi minimum) × relief
  datum = Math.min(...dem.elev);
  rentangRelief = Math.max(...dem.elev) - datum;

  const kanvas = document.getElementById('kanvas');
  renderer = new THREE.WebGLRenderer({
    canvas: kanvas,
    antialias: true,
    // preserveDrawingBuffer dihapus sengaja: fitur itu memaksa salin framebuffer
    // setiap frame dan jadi sumber utama patah-patah; tombol Foto memanggil
    // renderer.render() sendiri sebelum toDataURL jadi tetap aman.
    powerPreference: 'high-performance',
  });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.setSize(innerWidth, innerHeight);

  scene = new THREE.Scene();
  scene.background = new THREE.Color(WARNA.langit_siang);
  scene.fog = new THREE.Fog(WARNA.kabut_siang, 700, 4500);

  camera = new THREE.PerspectiveCamera(55, innerWidth / innerHeight, 0.5, 20000);
  aturKameraAwal();

  controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.zoomSpeed = 1.6;     // zoom terasa lebih responsif
  controls.rotateSpeed = 0.85;
  controls.maxPolarAngle = Math.PI * 0.495;
  controls.minDistance = 20;
  controls.maxDistance = 2400;
  controls.target.set(0, tinggiTengah(), 0);

  const hemi = new THREE.HemisphereLight(0xbdd3e8, 0x5d5a4c, 0.95);
  scene.add(hemi);
  const matahari = new THREE.DirectionalLight(0xfff1d6, 0.95);
  matahari.position.set(-400, 700, 300);
  scene.add(matahari);
  lapisanObj.__cahaya = { hemi, matahari };

  buatTerrain();
  buatJalan();
  buatSungai();
  buatBatas();
  buatBangunan();
  buatPohon();
  buatLampu();
  buatPanel();
  buatKabel();

  siapkanUI();
  terapkanWaktu(true);

  // intro: kamera terbang masuk dari jauh ke pusat sebaran lampu (pola repo)
  const { pos, tgt } = posisiKameraAwal();
  camera.position.set(pos[0] - 450, pos[1] * 2.0 + 320, pos[2] + 660);
  controls.target.set(tgt[0], tgt[1], tgt[2]);
  animasiKameraKe(pos[0], pos[1], pos[2], tgt[0], tgt[1], tgt[2], 150);

  document.getElementById('muat').style.display = 'none';
  animate();
}

// ---------------------------------------------------------------------------
function elevDi(x, z) {
  const { nx, nz, dx, dz, x0, z0, elev } = dem;
  const fx = Math.max(0, Math.min(nx - 1.001, (x - x0) / dx));
  const fz = Math.max(0, Math.min(nz - 1.001, (z - z0) / dz));
  const ix = Math.floor(fx), iz = Math.floor(fz);
  const tx = fx - ix, tz = fz - iz;
  const a = elev[iz * nx + ix], b = elev[iz * nx + ix + 1];
  const c = elev[(iz + 1) * nx + ix], d = elev[(iz + 1) * nx + ix + 1];
  // interpolasi segitiga persis seperti index terrain (a,c,b / b,c,d, diagonal b-c);
  // permukaan bilinear tidak sama dengan permukaan segitiga yang dirender, bedanya
  // membuat lapisan pipih (jalan, sungai, batas, kabel) terkubur di dalam terrain
  let h;
  if (tx + tz <= 1) h = a + (b - a) * tx + (c - a) * tz;
  else h = d + (c - d) * (1 - tx) + (b - d) * (1 - tz);
  return (h - datum) * relief;
}

function tinggiTengah() {
  return (rentangRelief * relief) * 0.45;
}

// titik pusat sebaran lampu — kamera default mengarah ke sini, bukan ke
// tengah bbox DEM yang bisa jadi area tanpa lampu
function pusatLampu() {
  let x = 0, z = 0;
  for (const l of D.lampu) { x += l.x; z += l.z; }
  const n = D.lampu.length || 1;
  return [x / n, z / n];
}

function posisiKameraAwal() {
  const puncak = rentangRelief * relief;
  const [cx, cz] = pusatLampu();
  return {
    pos: [cx - 170, puncak * 0.95 + 130, cz + 460],
    tgt: [cx, tinggiTengah(), cz],
  };
}

function aturKameraAwal() {
  const { pos } = posisiKameraAwal();
  camera.position.set(pos[0], pos[1], pos[2]);
}

// Pola repo (animateCameraTo): posisi kamera di-lerp dengan easing quad in-out,
// OrbitControls dimatikan selama penerbangan lalu dinyalakan lagi.
function animasiKameraKe(x, y, z, tx, ty, tz, durasi = 100) {
  kameraAnim = {
    posAwal: camera.position.clone(), posAkhir: new THREE.Vector3(x, y, z),
    tgtAwal: controls.target.clone(), tgtAkhir: new THREE.Vector3(tx, ty, tz),
    n: 0, durasi,
  };
  controls.enabled = false;
}

function buatTerrain() {
  const { nx, nz, dx, dz, x0, z0 } = dem;
  const pos = [], uv = [], idx = [];
  for (let iz = 0; iz < nz; iz++) {
    for (let ix = 0; ix < nx; ix++) {
      const x = x0 + ix * dx, z = z0 + iz * dz;
      pos.push(x, (dem.elev[iz * nx + ix] - datum) * relief, z);
      uv.push(ix / (nx - 1), 1 - iz / (nz - 1));
    }
  }
  for (let iz = 0; iz < nz - 1; iz++) {
    for (let ix = 0; ix < nx - 1; ix++) {
      const a = iz * nx + ix, b = a + 1, c = a + nx, d = c + 1;
      idx.push(a, c, b, b, c, d);
    }
  }
  // skirt: dinding di tepi supaya tidak mengambang
  const tepi = [];
  for (let ix = 0; ix < nx; ix++) tepi.push([ix, 0]);
  for (let iz = 1; iz < nz; iz++) tepi.push([nx - 1, iz]);
  for (let ix = nx - 2; ix >= 0; ix--) tepi.push([ix, nz - 1]);
  for (let iz = nz - 2; iz > 0; iz--) tepi.push([0, iz]);
  const dasar = pos.length / 3;
  for (const [ix, iz] of tepi) {
    const x = x0 + ix * dx, z = z0 + iz * dz;
    const y = (dem.elev[iz * nx + ix] - datum) * relief;
    pos.push(x, y, z, x, y - 26, z);
    uv.push(0, 0, 0, 0);
  }
  for (let i = 0; i < tepi.length; i++) {
    const j = (i + 1) % tepi.length;
    const a = dasar + i * 2, b = dasar + j * 2;
    idx.push(a, a + 1, b, b, a + 1, b + 1);
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  geo.setIndex(idx);
  geo.computeVertexNormals();

  matTanah = new THREE.MeshLambertMaterial({ color: 0x6b7a55 });  // fallback hijau tanah
  const pasangTekstur = tex => {
    tex.encoding = THREE.sRGBEncoding;
    matTanah.map = tex;
    matTanah.color.set(0xffffff);
    matTanah.needsUpdate = true;
  };
  new THREE.TextureLoader().load(D.tanah, tex => {
    teksturTanah = tex;
    if (!basemapTeknis) pasangTekstur(tex);
  }, undefined, () => {});
  if (D.basemap) {
    new THREE.TextureLoader().load(D.basemap, tex => {
      teksturTeknis = tex;
      if (basemapTeknis) pasangTekstur(tex);
    }, undefined, () => {});
  }
  const mesh = new THREE.Mesh(geo, matTanah);
  meshTerrain = mesh;
  scene.add(mesh);
  lapisanObj['Relief + citra'] = mesh;
}

function pita(garis, lebar, warna, angkat) {
  // resample segmen > 12 m agar kontur jalan mengikuti segitiga DEM dengan mulus
  const pts = [garis[0]];
  for (let i = 1; i < garis.length; i++) {
    const [ax, az] = garis[i - 1], [bx, bz] = garis[i];
    const seg = Math.hypot(bx - ax, bz - az);
    const n = Math.max(1, Math.ceil(seg / 12));
    for (let k = 1; k <= n; k++) {
      const f = k / n;
      pts.push([ax + (bx - ax) * f, az + (bz - az) * f]);
    }
  }
  const pos = [], idx = [];
  for (let i = 0; i < pts.length; i++) {
    const [x, z] = pts[i];
    const prev = pts[Math.max(0, i - 1)], next = pts[Math.min(pts.length - 1, i + 1)];
    let dx = next[0] - prev[0], dz = next[1] - prev[1];
    const L = Math.hypot(dx, dz) || 1;
    const nx = dz / L, nz = -dx / L;
    const y = elevDi(x, z) + angkat;
    pos.push(x + nx * lebar / 2, y, z + nz * lebar / 2);
    pos.push(x - nx * lebar / 2, y, z - nz * lebar / 2);
    if (i < pts.length - 1) {
      const a = i * 2, b = a + 1, c = a + 2, d = a + 3;
      idx.push(a, b, c, b, d, c);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setIndex(idx);
  geo.computeVertexNormals();
  return new THREE.Mesh(geo, new THREE.MeshLambertMaterial({
    color: warna, side: THREE.DoubleSide,  // jaga-jaga agar tak pernah ter-cull
  }));
}

function buatJalan() {
  const grup = new THREE.Group();
  D.ruas.forEach(r => {
    if (!r.line || r.line.length < 2) return;
    grup.add(pita(r.line, WARNA.lebar_jalan[r.kelas] || 4, WARNA.jalan[r.kelas] || 0x5a5f66, 0.35));
  });
  scene.add(grup);
  lapisanObj['Jalan'] = grup;
}

function buatSungai() {
  const grup = new THREE.Group();
  D.sungai.forEach(g => grup.add(pita(g, 7, WARNA.sungai, 0.15)));
  scene.add(grup);
  lapisanObj['Sungai'] = grup;
}

function buatBatas() {
  const mesh = pita(D.batas, 2.4, WARNA.batas, 1.1);
  mesh.material.transparent = true;
  mesh.material.opacity = 0.85;
  scene.add(mesh);
  lapisanObj['Batas desa'] = mesh;
}

// gabung banyak geometri jadi satu (pengganti BufferGeometryUtils)
function gabungGeometri(daftar) {
  const nonIdx = daftar.map(g => (g.index ? g.toNonIndexed() : g));
  let n = 0;
  nonIdx.forEach(g => { n += g.attributes.position.count; });
  const pos = new Float32Array(n * 3), nor = new Float32Array(n * 3);
  let o = 0;
  nonIdx.forEach(g => {
    pos.set(g.attributes.position.array, o);
    nor.set(g.attributes.normal.array, o);
    o += g.attributes.position.array.length;
  });
  const out = new THREE.BufferGeometry();
  out.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  out.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
  return out;
}

// bangunan 3D: ekstrusi jejak poligon OSM setinggi data/tebakan
function buatGeometriBangunan() {
  const geoms = [];
  if (!D.bangunan) return new THREE.BufferGeometry();
  for (const b of D.bangunan) {
    if (!b.pts || b.pts.length < 3) continue;
    const bentuk = new THREE.Shape();
    b.pts.forEach((p, i) => {
      if (i === 0) bentuk.moveTo(p[0], -p[1]);
      else bentuk.lineTo(p[0], -p[1]);
    });
    const g = new THREE.ExtrudeGeometry(bentuk, { depth: b.h, bevelEnabled: false });
    // shape (x, y=-z) diekstrusi sepanjang +z, lalu dirotasi 90°:
    // (x,y,z) -> (x,z,-y) sehingga ekstrusi menjadi tinggi +y dan z kembali benar
    g.rotateX(-Math.PI / 2);
    const cx = b.pts.reduce((a, p) => a + p[0], 0) / b.pts.length;
    const cz = b.pts.reduce((a, p) => a + p[1], 0) / b.pts.length;
    g.translate(0, elevDi(cx, cz) + 0.15, 0);
    geoms.push(g);
  }
  return gabungGeometri(geoms);
}

function buatBangunan() {
  if (!D.bangunan || !D.bangunan.length) return;
  const mesh = new THREE.Mesh(buatGeometriBangunan(),
    new THREE.MeshLambertMaterial({ color: 0xd9d2c6 }));
  scene.add(mesh);
  lapisanObj['Bangunan desa'] = mesh;
}

function buatPohon() {
  if (!D.pohon.length) return;

  // gabung beberapa geometri jadi satu (tanpa BufferGeometryUtils)
  function gabung(daftar) {
    const nonIdx = daftar.map(g => g.toNonIndexed());
    let n = 0;
    nonIdx.forEach(g => { n += g.attributes.position.count; });
    const pos = new Float32Array(n * 3), nor = new Float32Array(n * 3);
    let o = 0;
    nonIdx.forEach(g => {
      pos.set(g.attributes.position.array, o);
      nor.set(g.attributes.normal.array, o);
      o += g.attributes.position.array.length;
    });
    const out = new THREE.BufferGeometry();
    out.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    out.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
    return out;
  }

  // tajuk rimbun: bola utama + 3 bola kecil menggantung di pinggir
  const bola = (r, x, y, z, sy) => {
    const g = new THREE.SphereGeometry(r, 8, 6);
    g.scale(1, sy, 1);
    g.translate(x, y, z);
    return g;
  };
  const tajuk = gabung([
    bola(1.00, 0.00, 0.55, 0.00, 0.78),
    bola(0.62, 0.55, 0.30, 0.18, 0.85),
    bola(0.58, -0.50, 0.32, -0.22, 0.85),
    bola(0.52, 0.05, 0.22, -0.50, 0.85),
    bola(0.46, -0.15, 0.28, 0.48, 0.85),
  ]);
  // normalkan tinggi tajuk ke rentang [0,1] supaya mudah diskalakan
  {
    const arr = tajuk.attributes.position.array;
    let ymin = Infinity, ymax = -Infinity;
    for (let i = 1; i < arr.length; i += 3) {
      if (arr[i] < ymin) ymin = arr[i];
      if (arr[i] > ymax) ymax = arr[i];
    }
    for (let i = 1; i < arr.length; i += 3) arr[i] = (arr[i] - ymin) / (ymax - ymin);
    tajuk.attributes.position.needsUpdate = true;
    tajuk.computeVertexNormals();
  }
  // batang: silinder dengan alas di y = 0
  const batangGeo = new THREE.CylinderGeometry(0.09, 0.16, 1, 7);
  batangGeo.translate(0, 0.5, 0);

  const n = D.pohon.length;
  const daun = new THREE.InstancedMesh(tajuk,
    new THREE.MeshLambertMaterial({ color: 0xffffff }), n);
  const batang = new THREE.InstancedMesh(batangGeo,
    new THREE.MeshLambertMaterial({ color: 0x6b4a2f }), n);

  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler();
  const s = new THREE.Vector3(), p = new THREE.Vector3(), warna = new THREE.Color();
  D.pohon.forEach((t, i) => {
    const [x, z, tinggiData] = t;
    const y = elevDi(x, z);
    // tinggi pohon dibatasi 1-2 kali tinggi tiang PJU (tiang 6,5-10 m -> 7-16 m)
    const H = Math.min(16, Math.max(7, tinggiData || 10));
    const tinggiBatang = H * 0.42;
    const rTajuk = H * 0.30;
    e.set(0, (i * 2.39996) % (Math.PI * 2), 0);  // rotasi acak-tetap agar bervariasi
    q.setFromEuler(e);
    // tajuk: alas template di y=0, tinggi template 1
    m.compose(p.set(x, y + tinggiBatang, z), q, s.set(rTajuk, H - tinggiBatang, rTajuk));
    daun.setMatrixAt(i, m);
    daun.setColorAt(i, warna.setHSL(
      0.27 + ((i * 0.37) % 1) * 0.06,   // hijau dengan sedikit variasi rona
      0.45,
      0.28 + ((i * 0.61) % 1) * 0.10));
    m.compose(p.set(x, y, z), q, s.set(1, tinggiBatang, 1));
    batang.setMatrixAt(i, m);
  });
  daun.instanceMatrix.needsUpdate = true;
  batang.instanceMatrix.needsUpdate = true;

  const grup = new THREE.Group();
  grup.add(daun, batang);
  scene.add(grup);
  lapisanObj['Pohon (data repo)'] = grup;
}

// ---------------------------------------------------------------------------
function buatLampu() {
  const n = D.lampu.length;
  daftarLampu.length = 0;
  D.lampu.forEach((l, i) => { l._i = i; daftarLampu.push(l); });

  const tiang = new THREE.InstancedMesh(
    new THREE.CylinderGeometry(0.09, 0.14, 1, 8),
    new THREE.MeshLambertMaterial({ color: 0x9aa2ab }), n);
  const kepala = new THREE.InstancedMesh(
    new THREE.SphereGeometry(0.32, 12, 10),
    new THREE.MeshLambertMaterial({ emissive: 0xffd98a, emissiveIntensity: 1.1 }), n);
  const kerucut = new THREE.InstancedMesh(
    new THREE.ConeGeometry(1, 1, 20, 1, true),
    new THREE.MeshBasicMaterial({
      color: 0xffd98a, transparent: true, opacity: 0.16,
      blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide,
    }), n);

  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), p = new THREE.Vector3();
  D.lampu.forEach((l, i) => {
    const y = elevDi(l.x, l.z);
    // tiang
    m.compose(p.set(l.x, y + l.h / 2, l.z), q, s.set(1, l.h, 1));
    tiang.setMatrixAt(i, m);
    // kepala lampu
    m.compose(p.set(l.x, y + l.h - 0.3, l.z), q, s.set(1, 1, 1));
    kepala.setMatrixAt(i, m);
    kepala.setColorAt(i, new THREE.Color(WARNA.prioritas[l.prio]));
    // kerucut cahaya
    const r = (WARNA.radius_cahaya[l.kelas] || 9) * faktorRadius;
    m.compose(p.set(l.x, y + l.h / 2, l.z), q, s.set(r, l.h, r));
    kerucut.setMatrixAt(i, m);
    kerucut.setColorAt(i, new THREE.Color(WARNA.prioritas[l.prio]));
  });

  scene.add(tiang, kepala, kerucut);
  lampuInst.tiang = tiang;
  lampuInst.kepala = kepala;
  lapisanObj['Tiang & lampu'] = new THREE.Group().add(tiang, kepala);
  scene.add(lapisanObj['Tiang & lampu']);
  lapisanObj['Kerucut cahaya'] = kerucut;
  scene.add(kerucut);
}

// sprite label teks — identitas panel PHB yang selalu menghadap kamera
function teksSprite(teks) {
  const cv = document.createElement('canvas');
  cv.width = 384; cv.height = 96;
  const g = cv.getContext('2d');
  g.fillStyle = 'rgba(7,26,28,0.88)';
  g.fillRect(6, 6, 372, 84);
  g.strokeStyle = '#3fd0c0';
  g.lineWidth = 6;
  g.strokeRect(6, 6, 372, 84);
  g.fillStyle = '#eafffb';
  g.font = 'bold 42px Consolas, monospace';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(teks, 192, 50);
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({
    map: new THREE.CanvasTexture(cv),
    transparent: true,
    depthTest: false,   // tetap terlihat meski tertutup bukit
  }));
  return sp;
}

function buatPanel() {
  const n = D.panel.length;
  daftarPanel.length = 0;
  D.panel.forEach((p, i) => { p._i = i; daftarPanel.push(p); });

  // kabinet PHB dibuat menonjol: pedestal 1,2 m + kabinet teal 1,5 m + atap putih
  const kotak = new THREE.InstancedMesh(
    new THREE.BoxGeometry(0.95, 1.5, 0.5),
    new THREE.MeshLambertMaterial({
      color: WARNA.panel, emissive: 0x0d3f3a, emissiveIntensity: 0.55,
    }), n);
  const atap = new THREE.InstancedMesh(
    new THREE.BoxGeometry(1.08, 0.1, 0.62),
    new THREE.MeshLambertMaterial({
      color: 0xf1f5f9, emissive: 0x4a463a, emissiveIntensity: 0.4,
    }), n);
  const tiangPanel = new THREE.InstancedMesh(
    new THREE.BoxGeometry(0.42, 1.2, 0.34),
    new THREE.MeshLambertMaterial({ color: 0x8a939c }), n);
  // cincin kuning di tanah — penanda lokasi yang terbaca dari ketinggian apa pun
  const cincinGeo = new THREE.TorusGeometry(2.4, 0.18, 8, 40);
  cincinGeo.rotateX(-Math.PI / 2);
  const cincin = new THREE.InstancedMesh(cincinGeo,
    new THREE.MeshBasicMaterial({
      color: 0xffd43b, transparent: true, opacity: 0.9, depthWrite: false,
    }), n);
  const suar = new THREE.InstancedMesh(
    new THREE.CylinderGeometry(0.05, 0.05, 1, 6),
    new THREE.MeshBasicMaterial({
      color: 0x2dd4bf, transparent: true, opacity: 0.35,
      blending: THREE.AdditiveBlending, depthWrite: false,
    }), n);

  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), p = new THREE.Vector3();
  D.panel.forEach((b, i) => {
    const px = b.x + 0.58, pz = b.z;
    const y = Math.max(elevDi(b.x, b.z), elevDi(px, pz));
    m.compose(p.set(px, y + 2.25, pz), q, s.set(1, 1, 1));   // kabinet
    kotak.setMatrixAt(i, m);
    m.compose(p.set(px, y + 3.05, pz), q, s.set(1, 1, 1));   // atap
    atap.setMatrixAt(i, m);
    m.compose(p.set(px, y + 0.95, pz), q, s.set(1, 1, 1));   // pedestal
    tiangPanel.setMatrixAt(i, m);
    m.compose(p.set(b.x, y + 0.55, b.z), q, s.set(1, 1, 1));   // cincin tanah
    cincin.setMatrixAt(i, m);
    m.compose(p.set(px, y + 8.35, pz), q, s.set(1, 16, 1));    // suar menjulang
    suar.setMatrixAt(i, m);
  });

  // label "PHB-xx" melayang di atas kabinet (lapisan sendiri, bisa dimatikan)
  const labelGrup = new THREE.Group();
  D.panel.forEach((b, i) => {
    const px = b.x + 0.58;
    const y = Math.max(elevDi(b.x, b.z), elevDi(px, b.z));
    const sp = teksSprite(b.id || ('PHB-' + String(i + 1).padStart(2, '0')));
    sp.position.set(px, y + 5.0, b.z);
    sp.scale.set(9.0, 2.25, 1);
    sp.renderOrder = 999;
    labelGrup.add(sp);
  });

  const grup = new THREE.Group();
  grup.add(kotak, atap, tiangPanel, cincin, suar);
  scene.add(grup);
  scene.add(labelGrup);
  lapisanObj['Panel PHB-PJU'] = grup;
  lapisanObj['Label panel'] = labelGrup;
  lampuInst.panelKotak = kotak;
  lampuInst.panelAtap = atap;
  lampuInst.panelTiang = tiangPanel;
  lampuInst.panelCincin = cincin;
  lampuInst.suar = suar;
}

function buatKabel() {
  const pos = [];
  const SUB = 6;
  const lampuDi = (x, z) => {
    for (let j = 0; j < D.lampu.length; j++) {
      const l = D.lampu[j];
      const dx = l.x - x, dz = l.z - z;
      if (dx * dx + dz * dz < 1.0) return l;
    }
    return null;
  };
  D.kabel.forEach(k => {
    const m = k.pts.length;
    const hAwal = (lampuDi(k.pts[0][0], k.pts[0][1])?.h ?? k.h1) - 0.3;
    const hAkhir = (lampuDi(k.pts[m - 1][0], k.pts[m - 1][1])?.h ?? k.h2) - 0.3;
    const tinggiSimpul = k.pts.map((pt, idx) => {
      const l = lampuDi(pt[0], pt[1]);
      if (l) return l.h - 0.3;
      const frac = m > 1 ? idx / (m - 1) : 0;
      return hAwal + (hAkhir - hAwal) * frac;
    });
    for (let i = 0; i < m - 1; i++) {
      const a = k.pts[i], b = k.pts[i + 1];
      const ha = tinggiSimpul[i], hb = tinggiSimpul[i + 1];
      let prev = null;
      for (let t = 0; t <= SUB; t++) {
        const f = t / SUB;
        const x = a[0] + (b[0] - a[0]) * f;
        const z = a[1] + (b[1] - a[1]) * f;
        const y = elevDi(x, z) + (ha + (hb - ha) * f) - Math.sin(Math.PI * f) * 0.55;
        if (prev) pos.push(prev[0], prev[1], prev[2], x, y, z);
        prev = [x, y, z];
      }
    }
  });
  // sambungan naik dari puncak kabinet PHB-PJU ke kepala tiang induknya
  D.panel.forEach(b => {
    const l = lampuDi(b.x, b.z);
    if (!l) return;
    const px = b.x + 0.58;
    const yPanel = Math.max(elevDi(b.x, b.z), elevDi(px, b.z)) + 3.05;
    const yTiang = elevDi(b.x, b.z) + l.h - 0.3;
    pos.push(px, yPanel, b.z, b.x, yTiang, b.z);
  });
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  const garis = new THREE.LineSegments(geo, new THREE.LineBasicMaterial({
    color: WARNA.kabel, transparent: true, opacity: 0.75 }));
  scene.add(garis);
  lapisanObj['Jaringan kabel'] = garis;
}

// ---------------------------------------------------------------------------
function siapkanUI() {
  const kanvas = renderer.domElement;
  const r = D.ringkas;
  const rp = n => n.toLocaleString('id-ID');
  document.getElementById('cips').innerHTML = `
    <div class="cip"><b>${rp(r.lampu)}</b> titik lampu</div>
    <div class="cip"><b>${rp(r.panel)}</b> panel PHB</div>
    <div class="cip"><b>${r.km_jalan.toLocaleString('id-ID')}</b> km jalan</div>
    <div class="cip"><b>${r.kw.toLocaleString('id-ID')}</b> kW terpasang</div>
    <div class="cip"><b>${String(r.drop_maks).replace('.', ',')}%</b> drop maks</div>`;

  // toggle lapisan
  const wadah = document.getElementById('lapisan');
  const urut = ['Relief + citra', 'Jalan', 'Tiang & lampu', 'Kerucut cahaya',
    'Jaringan kabel', 'Panel PHB-PJU', 'Sungai', 'Batas desa', 'Bangunan desa',
    'Pohon (data repo)', 'Label panel'];
  const terlihat = { 'Relief + citra': 1, 'Jalan': 1, 'Tiang & lampu': 1, 'Kerucut cahaya': 1,
    'Jaringan kabel': 1, 'Panel PHB-PJU': 1, 'Sungai': 1,
    'Batas desa': 1, 'Bangunan desa': 1, 'Pohon (data repo)': 1, 'Label panel': 1 };
  urut.forEach(nama => {
    const obj = lapisanObj[nama];
    if (!obj) return;
    obj.visible = !!terlihat[nama];
    const label = document.createElement('label');
    label.innerHTML = `<input type="checkbox" ${obj.visible ? 'checked' : ''}> ${nama}`;
    label.querySelector('input').onchange = e => { obj.visible = e.target.checked; };
    wadah.appendChild(label);
  });

  document.getElementById('legenda').innerHTML = `
    <div class="item"><span class="swatch-kelas" style="background:#e8763a"></span>Prioritas tinggi</div>
    <div class="item"><span class="swatch-kelas" style="background:#d9b430"></span>Prioritas sedang</div>
    <div class="item"><span class="swatch-kelas" style="background:#8fb573"></span>Prioritas rendah</div>
    <div class="item"><span class="swatch-kelas" style="background:#0f766e;height:8px"></span>Panel PHB-PJU + suar</div>
    <div class="item"><span class="swatch-kelas" style="background:#1d8a9c"></span>Kabel TIC (menggantung)</div>
    <div class="item"><span class="swatch-kelas" style="background:#ffe066"></span>Batas desa</div>
    <div class="item" style="color:#8b93a0">Tinggi tiang 6,5–10 m &middot; kerucut = jejak cahaya</div>`;

  // slider
  const slR = document.getElementById('slRelief'), vR = document.getElementById('vRelief');
  slR.oninput = () => {
    relief = +slR.value;
    vR.textContent = relief.toFixed(1);
    bangunUlangRelief();
    controls.target.set(0, tinggiTengah(), 0);
    const batasAtas = rentangRelief * relief * 0.6 + 40;
    if (camera.position.y < batasAtas) camera.position.y = batasAtas;
  };
  const slRad = document.getElementById('slRadius'), vRad = document.getElementById('vRadius');
  slRad.oninput = () => {
    faktorRadius = +slRad.value;
    vRad.textContent = faktorRadius.toFixed(1);
    skalaKerucutUlang();
  };

  // tombol
  document.getElementById('btnMalam').onclick = () => { malam = !malam; terapkanWaktu(); };
  document.getElementById('btnPutar').onclick = e => {
    controls.autoRotate = !controls.autoRotate;
    controls.autoRotateSpeed = 0.7;
    e.target.classList.toggle('aktif', controls.autoRotate);
  };
  document.getElementById('btnReset').onclick = () => {
    const { pos, tgt } = posisiKameraAwal();
    animasiKameraKe(pos[0], pos[1], pos[2], tgt[0], tgt[1], tgt[2]);
  };

  // basemap: citra satelit <-> peta teknis (ESRI World Topo Map)
  const btnBasemap = document.getElementById('btnBasemap');
  btnBasemap.onclick = () => {
    basemapTeknis = !basemapTeknis;
    btnBasemap.textContent = basemapTeknis
      ? 'Basemap: Teknis'
      : 'Basemap: Satelit';
    if (!matTanah) return;
    const pasang = tex => {
      matTanah.map = tex;
      matTanah.color.set(0xffffff);
      matTanah.needsUpdate = true;
    };
    if (basemapTeknis) {
      if (teksturTeknis) pasang(teksturTeknis);
      else if (D.basemap) {
        new THREE.TextureLoader().load(D.basemap, tex => {
          tex.encoding = THREE.sRGBEncoding;
          teksturTeknis = tex;
          if (basemapTeknis) pasang(tex);
        }, undefined, () => {});
      }
    } else if (teksturTanah) pasang(teksturTanah);
  };

  // tombol Peta 2D: kembali ke peta Leaflet dalam tab yang sama
  document.getElementById('btnPeta2d').onclick = () => {
    window.location.href = 'http://127.0.0.1:8766/';
  };
  document.getElementById('btnFoto').onclick = () => {
    renderer.render(scene, camera);
    const a = document.createElement('a');
    a.download = 'pju-bandingan-3d.png';
    a.href = renderer.domElement.toDataURL('image/png');
    a.click();
  };
  document.getElementById('tutupKontrol').onclick = () => document.body.classList.add('panel-sembunyi');
  document.getElementById('bukaKontrol').onclick = () => document.body.classList.remove('panel-sembunyi');
  document.getElementById('tutupInfo').onclick = () => document.getElementById('info').classList.remove('tampil');

  renderer.domElement.addEventListener('pointerdown', ev => {
    // input pengguna membatalkan penerbangan kamera — zoom/putar tak pernah "mati"
    if (kameraAnim) { kameraAnim = null; controls.enabled = true; }
    pointer.x = (ev.clientX / innerWidth) * 2 - 1;
    pointer.y = -(ev.clientY / innerHeight) * 2 + 1;
    kanvas.dataset.klik = '1';
    kanvas.dataset.x = ev.clientX;
    kanvas.dataset.y = ev.clientY;
  });
  renderer.domElement.addEventListener('wheel', ev => {
    // input pengguna membatalkan penerbangan kamera — zoom/putar tak pernah "mati"
    if (kameraAnim) { kameraAnim = null; controls.enabled = true; }
    if (!meshTerrain) return;
    // normalisasi delta: mouse notch ~100, trackpad piksel kecil, mode garis ~3
    let dy = ev.deltaY;
    if (ev.deltaMode === 1) dy *= 33;
    else if (ev.deltaMode === 2) dy *= 100;
    const rect = renderer.domElement.getBoundingClientRect();
    pointer.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
    pointer.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
    raycaster.setFromCamera(pointer, camera);
    const kena = raycaster.intersectObject(meshTerrain, false);
    // zoom-ke-kursor HANYA saat gulir maju (mendekat); gulir mundur murni menjauh
    // tanpa tarikan agar arah zoom selalu mengikuti arah gulir. Tarikan disematkan
    // serempak per event (tanpa glide antar frame) supaya terkontrol.
    if (dy < 0 && kena.length) {
      const kuat = Math.min(1, -dy / 100) * 0.25;  // proporsional besarannya
      const geser = new THREE.Vector3().subVectors(kena[0].point, controls.target)
        .multiplyScalar(kuat);
      controls.target.add(geser);
      camera.position.add(geser);
    }
  }, { passive: true });
  renderer.domElement.addEventListener('pointerup', ev => {
    const geser = Math.hypot(ev.clientX - (+kanvas.dataset.x || 0), ev.clientY - (+kanvas.dataset.y || 0));
    if (kanvas.dataset.klik === '1' && ev.button === 0 && geser < 5) klik();
    kanvas.dataset.klik = '0';
  });
  window.addEventListener('resize', () => {
    camera.aspect = innerWidth / innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight);
  });
}

function bangunUlangRelief() {
  // bangun ulang geometri terrain + reposisi objek tinggi
  const lama = lapisanObj['Relief + citra'];
  scene.remove(lama);
  lama.geometry.dispose();
  delete lapisanObj['Relief + citra'];
  buatTerrain();
  lapisanObj['Relief + citra'].visible = ceklis('Relief + citra');
  // bangunan: geometri diganti di mesh yang sama agar toggle lapisan tetap sah
  const bLama = lapisanObj['Bangunan desa'];
  if (bLama) {
    bLama.geometry.dispose();
    bLama.geometry = buatGeometriBangunan();
  }
  reposisiObjek();
}

function ceklis(nama) {
  const lab = [...document.querySelectorAll('#lapisan label')]
    .find(l => l.textContent.trim() === nama);
  return lab ? lab.querySelector('input').checked : true;
}

function reposisiObjek() {
  // jalan/sungai/batas/permukiman/kabel perlu ikut relief — buat ulang cepat
  ['Jalan', 'Sungai', 'Batas desa', 'Jaringan kabel', 'Pohon (data repo)'].forEach(n => {
    const lama = lapisanObj[n];
    if (lama) { scene.remove(lama); delete lapisanObj[n]; }
  });
  buatJalan(); buatSungai(); buatBatas(); buatPohon(); buatKabel();
  ['Jalan', 'Sungai', 'Batas desa', 'Pohon (data repo)', 'Bangunan desa'].forEach(n => {
    if (lapisanObj[n]) lapisanObj[n].visible = ceklis(n);
  });
  const tampilKabel = ceklis('Jaringan kabel');
  if (lapisanObj['Jaringan kabel']) lapisanObj['Jaringan kabel'].visible = tampilKabel;

  D.lampu.forEach((l, i) => {
    const y = elevDi(l.x, l.z);
    const m = new THREE.Matrix4();
    m.makeScale(1, l.h, 1); m.setPosition(l.x, y + l.h / 2, l.z);
    lampuInst.tiang.setMatrixAt(i, m);
    m.identity(); m.setPosition(l.x, y + l.h - 0.3, l.z);
    lampuInst.kepala.setMatrixAt(i, m);
  });
  lampuInst.tiang.instanceMatrix.needsUpdate = true;
  lampuInst.kepala.instanceMatrix.needsUpdate = true;
  skalaKerucutUlang();
  const grupLabel = lapisanObj['Label panel'];
  D.panel.forEach((b, i) => {
    const y = elevDi(b.x, b.z);
    const m = new THREE.Matrix4();
    m.identity(); m.setPosition(b.x, y + 1.9, b.z);
    lampuInst.panelKotak.setMatrixAt(i, m);
    m.identity(); m.setPosition(b.x, y + 2.7, b.z);
    lampuInst.panelAtap.setMatrixAt(i, m);
    m.identity(); m.setPosition(b.x, y + 0.6, b.z);
    lampuInst.panelTiang.setMatrixAt(i, m);
    m.identity(); m.setPosition(b.x, y + 0.4, b.z);
    lampuInst.panelCincin.setMatrixAt(i, m);
    m.identity(); m.setPosition(b.x, y + 8, b.z);
    lampuInst.suar.setMatrixAt(i, m);
    if (grupLabel && grupLabel.children[i]) {
      grupLabel.children[i].position.set(b.x, y + 4.6, b.z);
    }
  });
  lampuInst.panelKotak.instanceMatrix.needsUpdate = true;
  lampuInst.panelAtap.instanceMatrix.needsUpdate = true;
  lampuInst.panelTiang.instanceMatrix.needsUpdate = true;
  lampuInst.panelCincin.instanceMatrix.needsUpdate = true;
  lampuInst.suar.instanceMatrix.needsUpdate = true;
}

function skalaKerucutUlang() {
  const kerucut = lapisanObj['Kerucut cahaya'];
  if (!kerucut) return;
  const m = new THREE.Matrix4();
  D.lampu.forEach((l, i) => {
    const y = elevDi(l.x, l.z);
    const r = (WARNA.radius_cahaya[l.kelas] || 9) * faktorRadius;
    m.makeScale(r, l.h, r); m.setPosition(l.x, y + l.h / 2, l.z);
    kerucut.setMatrixAt(i, m);
  });
  kerucut.instanceMatrix.needsUpdate = true;
}

// ---------------------------------------------------------------------------
function terapkanWaktu(langsung) {
  const durasi = langsung ? 0 : 600;
  const mulai = performance.now();
  const dari = {
    langit: scene.background.clone(), kabut: scene.fog.color.clone(),
    hemi: lapisanObj.__cahaya.hemi.intensity, sun: lapisanObj.__cahaya.matahari.intensity,
  };
  const ke = malam
    ? { langit: new THREE.Color(WARNA.langit_malam), kabut: new THREE.Color(WARNA.kabut_malam), hemi: 0.48, sun: 0.22 }
    : { langit: new THREE.Color(WARNA.langit_siang), kabut: new THREE.Color(WARNA.kabut_siang), hemi: 0.95, sun: 0.95 };
  function animasi() {
    const f = durasi ? Math.min(1, (performance.now() - mulai) / durasi) : 1;
    scene.background.lerpColors(dari.langit, ke.langit, f);
    scene.fog.color.lerpColors(dari.kabut, ke.kabut, f);
    lapisanObj.__cahaya.hemi.intensity = dari.hemi + (ke.hemi - dari.hemi) * f;
    lapisanObj.__cahaya.matahari.intensity = dari.sun + (ke.sun - dari.sun) * f;
    if (f < 1) requestAnimationFrame(animasi);
  }
  animasi();
  const kerucut = lapisanObj['Kerucut cahaya'];
  if (kerucut) kerucut.material.opacity = malam ? 0.16 : 0.0;
  const suar = lampuInst.suar;
  if (suar) suar.material.opacity = malam ? 0.35 : 0.0;
  const kepala = lampuInst.kepala;
  if (kepala) kepala.material.emissiveIntensity = malam ? 1.15 : 0.06;
  const btn = document.getElementById('btnMalam');
  btn.textContent = malam ? 'Malam' : 'Siang';
  btn.classList.toggle('aktif', malam);
}

// ---------------------------------------------------------------------------
function klik() {
  raycaster.setFromCamera(pointer, camera);
  const kena = raycaster.intersectObjects(
    [lampuInst.kepala, lampuInst.tiang, lampuInst.panelKotak], false);
  if (!kena.length) { document.getElementById('info').classList.remove('tampil'); return; }
  const hit = kena[0];
  // terbang mendekat ke objek yang diklik (pola repo: fokus landmark via animateCameraTo)
  const tp = hit.point;
  animasiKameraKe(tp.x - 45, tp.y + 34, tp.z + 75, tp.x, tp.y, tp.z, 60);
  const info = document.getElementById('info');
  const tabel = document.getElementById('infoTabel');
  const fmt = n => n.toLocaleString('id-ID');
  const fmt1 = n => n.toLocaleString('id-ID', { maximumFractionDigits: 2 });
  if (hit.object === lampuInst.panelKotak) {
    const p = daftarPanel[hit.instanceId];
    document.getElementById('infoJudul').textContent = `${p.id} — Panel PHB-PJU`;
    tabel.innerHTML = `
      <tr><td>Skema</td><td>${p.skema}</td></tr>
      <tr><td>Lampu dilayani</td><td>${p.lampu} titik</td></tr>
      <tr><td>Daya</td><td>${fmt1(p.kw)} kW (${fmt(p.va)} VA, ${p.arus} A)</td></tr>
      <tr><td>Jaringan</td><td>${fmt1(p.jaringan_m)} m &middot; ${p.kabel}</td></tr>
      <tr><td>Jatuh tegangan</td><td>${String(p.drop).replace('.', ',')}%</td></tr>
      <tr><td>Ruas utama</td><td>${p.ruas}</td></tr>
      <tr><td colspan="2" style="color:#8b93a0;font-size:11px;padding-top:4px">
        Isi: KWH meter P3, MCB, kontaktor, timer astronomi, SPD. Pembumian &le;5 &Omega;.</td></tr>`;
  } else {
    const l = daftarLampu[hit.instanceId];
    document.getElementById('infoJudul').textContent = `${l.id} — Tiang PJU`;
    const warna = '#' + WARNA.prioritas[l.prio].toString(16).padStart(6, '0');
    tabel.innerHTML = `
      <tr><td>Jalan</td><td>${l.jalan}</td></tr>
      <tr><td>Kelas</td><td>${WARNA.nama_kelas[l.kelas]}</td></tr>
      <tr><td>Prioritas</td><td><span class="tag" style="background:${warna}">${WARNA.nama_prio[l.prio]}</span></td></tr>
      <tr><td>Lampu</td><td>${l.watt} W LED &middot; tiang ${fmt1(l.h)} m</td></tr>
      <tr><td>Penempatan</td><td>sisi ${l.sisi}, jarak ${l.jarak ? l.jarak + ' m' : '—'}</td></tr>
      <tr><td>Zona</td><td>${l.zona}</td></tr>
      <tr><td>Panel</td><td>${l.panel || '—'}</td></tr>
      <tr><td>Alasan</td><td>${l.alasan}</td></tr>`;
  }
  info.classList.add('tampil');
}

// ---------------------------------------------------------------------------
function animate() {
  requestAnimationFrame(animate);

  // penerbangan kamera: easing quad in-out persis pola repo (t<0.5 ? 2t^2 : -1+(4-2t)t)
  if (kameraAnim) {
    kameraAnim.n++;
    const t = kameraAnim.n / kameraAnim.durasi;
    const ease = t < 0.5 ? 2 * t * t : -1 + (4 - 2 * t) * t;
    camera.position.lerpVectors(kameraAnim.posAwal, kameraAnim.posAkhir, ease);
    controls.target.lerpVectors(kameraAnim.tgtAwal, kameraAnim.tgtAkhir, ease);
    camera.lookAt(controls.target);
    if (kameraAnim.n >= kameraAnim.durasi) {
      camera.position.copy(kameraAnim.posAkhir);
      controls.target.copy(kameraAnim.tgtAkhir);
      controls.enabled = true;
      controls.update();
      kameraAnim = null;
    }
  } else {
    controls.update();
  }

  // denyut cahaya: suar panel selalu; kepala lampu + kerucut hanya saat malam
  waktuAnim += 0.016;
  if (lampuInst.suar && lampuInst.suar.material.opacity > 0) {
    lampuInst.suar.material.opacity = 0.22 + 0.2 * (0.5 + 0.5 * Math.sin(waktuAnim * 2.4));
  }
  if (malam) {
    if (lampuInst.kepala) {
      lampuInst.kepala.material.emissiveIntensity = 1.05 + 0.3 * (0.5 + 0.5 * Math.sin(waktuAnim * 2.4 + 1.2));
    }
    const kerucut = lapisanObj['Kerucut cahaya'];
    if (kerucut && kerucut.visible) {
      kerucut.material.opacity = 0.13 + 0.05 * (0.5 + 0.5 * Math.sin(waktuAnim * 1.6));
    }
  }

  renderer.render(scene, camera);
  // kompas: arah utara relatif kamera
  const arah = new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion);
  const sudut = Math.atan2(arah.x, -arah.z) * 180 / Math.PI;
  document.getElementById('jarumKompas').style.transform = `rotate(${-sudut}deg)`;
}
