import { readFileSync } from 'fs';
const html = readFileSync('I:/pjuplan/pju-bandingan/web/index.html', 'utf8');
const blok = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
const kode = blok[blok.length - 1][1].replace(/<\\\//g, '</');
try { new Function(kode); console.log('SINTAKS OK,', kode.length, 'char'); }
catch (e) { console.log('SINTAKS ERROR:', e.message); process.exit(1); }

function ambil(nama) {
  const re = new RegExp('const ' + nama + ' = ([\\s\\S]*?);\\r?\\nconst ');
  const m = kode.match(re);
  return JSON.parse(m[1]);
}
const K = ambil('KONTEKS'), L = ambil('LAMPU'), P = ambil('PANEL'), KB = ambil('KABEL');
console.log('ruas:', K.ruas.length, '| permukiman:', K.permukiman.length,
  '| sungai:', K.sungai.length, '| lampu:', L.length, '| panel:', P.length,
  '| poliline kabel:', KB.length);
console.log('lampu dgn panel_id:', L.filter(l => l.panel_id).length);
const saldo = ['TINGGI', 'SEDANG', 'RENDAH'].map(p => L.filter(l => l.prioritas === p).length);
console.log('prioritas T/S/R:', saldo.join('/'));
console.log('sampel panel:', JSON.stringify(P[0]));
