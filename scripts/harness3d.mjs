// Harness: jalankan app3d.js di Node dengan stub DOM/WebGL utk mendeteksi error runtime.
import { readFileSync } from 'fs';
import vm from 'vm';

const W3D = 'I:/pjuplan/pju-bandingan/web3d';
const three = readFileSync(`${W3D}/vendor/three.min.js`, 'utf8');
const oc = readFileSync(`${W3D}/vendor/OrbitControls.js`, 'utf8');
const app = readFileSync(`${W3D}/app3d.js`, 'utf8');
const data = readFileSync(`${W3D}/data/peta3d.json`, 'utf8');

function elemenStub() {
  const el = {
    style: {}, dataset: {}, children: [],
    classList: { add() {}, remove() {}, toggle() {} },
    innerHTML: '', textContent: '',
    appendChild(c) { this.children.push(c); return c; },
    querySelector: () => elemenStub(),
    querySelectorAll: () => [],
    addEventListener() {}, removeEventListener() {},
    // kanvas palsu: konteks 2d no-op agar teksSprite (label panel) jalan di harness
    getContext: kind => (kind === '2d' ? new Proxy({}, {
      get: () => () => {},
      set: () => true,
    }) : null),
    toDataURL: () => 'data:,',
    click() {},
    set onclick(v) { this._onclick = v; }, get onclick() { return this._onclick; },
  };
  return el;
}

const rafQueue = [];
const sandbox = {
  console, Math, JSON, performance: { now: () => Date.now() },
  setTimeout, clearTimeout,
  innerWidth: 1280, innerHeight: 800, devicePixelRatio: 1,
  requestAnimationFrame: cb => { rafQueue.push(cb); return rafQueue.length; },
  fetch: async () => ({ ok: true, json: async () => JSON.parse(data) }),
  document: {
    _elemen: {},
    getElementById(id) { return this._elemen[id] ||= elemenStub(); },
    createElement: () => elemenStub(),
    querySelectorAll: () => [],
    querySelector: () => elemenStub(),
    addEventListener() {},
    body: { classList: { add() {}, remove() {} }, appendChild() {} },
  },
  window: { addEventListener() {}, removeEventListener() {} },
  addEventListener() {},
  removeEventListener() {},
  navigator: { userAgent: 'node' },
  URL: { createObjectURL: () => '' },
};
sandbox.window = new Proxy(sandbox, { get: (t, k) => t[k] ?? undefined, set: (t, k, v) => (t[k] = v, true) });
sandbox.self = sandbox.window;
sandbox.globalThis = sandbox;
vm.createContext(sandbox);

try {
  vm.runInContext(three, sandbox, { filename: 'three.min.js' });
  console.log('three.min.js dimuat, REVISION =', sandbox.THREE.REVISION);
  vm.runInContext(oc, sandbox, { filename: 'OrbitControls.js' });
  console.log('OrbitControls:', typeof sandbox.THREE.OrbitControls);
  // stub renderer & texture sebelum app
  vm.runInContext(`
    THREE.WebGLRenderer = function (opts) {
      this.domElement = document.createElement('canvas');
      this.domElement.style = {};
      this.setPixelRatio = () => {};
      this.setSize = () => {};
      this.render = () => {};
      this.toDataURL = () => 'data:,';
      this.shadowMap = {};
    };
    THREE.TextureLoader = function () {
      this.load = (url, onLoad) => { setTimeout(() => onLoad({ needsUpdate: false }), 0); };
    };
  `, sandbox);
  vm.runInContext(app, sandbox, { filename: 'app3d.js' });
  // tunggu init (async) selesai + beberapa frame
  await new Promise(r => setTimeout(r, 300));
  const jalankanFrame = n => { for (let k = 0; k < n && rafQueue.length; k++) rafQueue.shift()(); };
  jalankanFrame(5);
  console.log('INIT & ANIMATE: TANPA ERROR');
  // uji interaksi: slider relief + malam/siang + reset + slider radius
  vm.runInContext(`
    document.getElementById('slRelief').oninput();
    document.getElementById('btnMalam').onclick();
    document.getElementById('btnReset').onclick();
    document.getElementById('slRadius').oninput();
  `, sandbox);
  jalankanFrame(5);
  console.log('INTERAKSI UI: TANPA ERROR');
} catch (e) {
  console.log('ERROR:', e.constructor.name, '-', e.message);
  console.log(e.stack.split('\n').slice(0, 6).join('\n'));
  process.exit(1);
}
