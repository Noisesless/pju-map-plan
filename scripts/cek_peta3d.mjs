import { readFileSync } from 'fs';
const html = readFileSync('I:/pjuplan/pju-bandingan/web3d/index.html', 'utf8');
const js = readFileSync('I:/pjuplan/pju-bandingan/web3d/app3d.js', 'utf8');
const data = JSON.parse(readFileSync('I:/pjuplan/pju-bandingan/web3d/data/peta3d.json', 'utf8'));
try { new Function(js); console.log('APP3D SINTAKS OK,', js.length, 'char'); }
catch (e) { console.log('SINTAKS ERROR:', e.message); process.exit(1); }
console.log('data:', Object.keys(data).join(','));
console.log('lampu:', data.lampu.length, '| panel:', data.panel.length,
  '| kabel:', data.kabel.length, '| ruas:', data.ruas.length,
  '| pohon:', data.pohon.length, '| dem:', data.dem.nx + 'x' + data.dem.nz);
const f = data.lampu[0];
console.log('sampel lampu:', JSON.stringify(f));
console.log('rentang elev:', Math.min(...data.dem.elev), '-', Math.max(...data.dem.elev), 'm');
