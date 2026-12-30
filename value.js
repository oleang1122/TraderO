// เตรียมตัวเลขสำหรับหน้า VI: กำไรต่อหุ้นปรับเฉลี่ย, P/E ของตัวเองในอดีต, P/E กลางของธุรกิจเดียวกัน -> out/value.json
const fs = require('fs'), rd = f => JSON.parse(fs.readFileSync('out/' + f, 'utf8'));
const N = Object.fromEntries(rd('meta.json').list.map(x => [x.m + ':' + x.s, x.n])), F = rd('fund.json'), med = a => { a = [...a].sort((x, y) => x - y); const n = a.length; return n ? (a[(n - 1) >> 1] + a[n >> 1]) / 2 : null; }, r4 = v => v === null ? null : +v.toPrecision(5);
const px = {}, last = k => { const [m, s] = k.split(':'); return px[k] ??= rd(`${m}/${s}.json`); };
const out = {}, pes = {};
for (const k in F) {
  const f = F[k];
  if (f.q !== 'EQUITY' || !fs.existsSync(`out/${k.replace(':', '/')}.json`)) continue;
  const b = last(k), p = b.at(-1)[4], ni = f.ni || [], m = k.split(':')[0];
  if (f.eps > 0) { const pe = p / f.eps; if (pe < 100) (pes[m + f.sec] ??= []).push(pe), (pes[m] ??= []).push(pe); }
  if (f.v !== 2) { out[k] = { x: 'รอข้อมูลชุดใหม่' }; continue; }
  if (ni.length < 3) { out[k] = { x: 'งบย้อนหลังไม่ถึง 3 ปี' }; continue; }
  if (!(f.eps > 0) || ni.some(x => x[1] <= 0)) { out[k] = { x: 'เคยขาดทุนหรือไม่มีกำไรล่าสุด' }; continue; }
  if (/^ทรัสต์/.test(N[k] || '')) { out[k] = { x: 'กองอสังหาฯ หรือโครงสร้างพื้นฐาน ใช้วิธีคิดจากกำไรไม่ได้' }; continue; }
  if (m === 'us' && f.sec === 'Real Estate') { out[k] = { x: 'กองอสังหาฯ (REIT) ใช้วิธีคิดจากกำไรไม่ได้' }; continue; }
  const L = ni.at(-1)[1], e = ni.map(x => f.sh ? x[1] / f.sh : f.eps * x[1] / L), av = e.slice(-3).reduce((a, v) => a + v, 0) / 3;
  // ใช้ค่าที่ระวังกว่า: ถ้ากำไรล่าสุดต่ำกว่าค่าเฉลี่ย ใช้กำไรล่าสุด
  const E = Math.min(f.eps, (f.eps + av) / 2);
  // P/E ในอดีต: ราคาราว 3 เดือนหลังปิดงบ หารกำไรปีนั้น
  const h = ni.map((x, i) => { let [y, mo] = x[0].split('-').map(Number); mo += 3; if (mo > 12) { mo -= 12; y++; } const d = `${y}-${String(mo).padStart(2, '0')}-28`, q = b.filter(z => z[0] <= d).at(-1); return q && d <= b.at(-1)[0] && b[0][0] < d ? q[4] / e[i] : null; }).filter(v => v > 0);
  const yrs = ni.length - 1, g = (L / ni[0][1]) ** (1 / yrs) - 1;
  out[k] = { E: r4(E), eps: r4(f.eps), own: h.length >= 3 ? r4(Math.min(med(h), 40)) : null, g: +g.toFixed(3), roe: f.roe, bv: f.bv, dr: f.dr, dn: L < ni.at(-2)[1] * 0.9 ? 1 : 0, sp: Math.max(...e, f.eps) / Math.min(...e, f.eps) > 3 ? 1 : 0 };
}
for (const k in out) if (out[k].E) { const m = k.split(':')[0], a = pes[m + F[k].sec] || [], u = a.length >= 5 ? a : pes[m]; out[k].peer = r4(Math.min(med(u), 40)); out[k].pn = u.length; out[k].all = a.length >= 5 ? 0 : 1; }
fs.writeFileSync('out/value.json', JSON.stringify({ at: Date.now(), rows: out }));
console.log('ประเมินมูลค่าได้', Object.values(out).filter(x => x.E).length, 'จาก', Object.keys(out).length);
