// สแกนทุกตัวในลิสต์ด้วยกฎค่ามาตรฐานใน index.html แล้วเก็บผลใน out/scan-*.json
const fs = require('fs');
const html = fs.readFileSync('index.html', 'utf8');
const a = html.indexOf('<script id="core">') + 18;
const C = new Function(html.slice(a, html.indexOf('</script>', a)) + ';return {DEF,indicators,signals,warmup,backtest,longterm,tick}')();
const cron = process.env.CRON || '';
const todo = cron.startsWith('17 11') ? ['th'] : cron.startsWith('37 22') ? ['us'] : cron.startsWith('23 0') ? ['c'] : ['th', 'us', 'c'];
const FEE = { c: 0.1, th: 0.17, us: 0.1 }, HOST = process.env.BINANCE || 'https://data-api.binance.vision';
const sig = v => +v.toPrecision(7), wait = ms => new Promise(r => setTimeout(r, ms));

function analyse(m, s, b) {
  const S = { ...C.DEF, fee: FEE[m], short: false, lot: 0 }, n = b.length - 1;
  if (n < 1) return null;
  const r = { s, p: b[n].c, ch: +(b[n].c / b[n - 1].c - 1).toFixed(4), d: new Date(b[n].t).toISOString().slice(0, 10) };
  r.lt = C.longterm(b, Date.now(), 2 * (S.fee + S.slip) / 100);
  if (b.length <= C.warmup(S)) return r;
  const x = C.indicators(b, S), z = C.signals(b, x, S)[n][1];
  if (x.atr[n] / b[n].c < 0.003) return m === 'c' ? null : r; // เหรียญที่ตรึงราคา
  const t = C.backtest(b, S);
  if (t.n) r.bt = [t.n, +t.win.toFixed(3), +t.avgR.toFixed(2)];
  if (z.ok) {
    const e = b[z.at].c, d = x.atr[z.at] * S.slX, sl = C.tick(m, e - d), tp = C.tick(m, e + d * S.rr);
    if (!b.slice(z.at + 1).some(q => q.l <= sl || q.h >= tp)) r.sig = [n - z.at, sig(e), sig(sl), sig(tp)];
  }
  return r;
}
async function get(path) {
  for (let i = 0; ; i++) {
    try {
      const r = await fetch(HOST + path, { signal: AbortSignal.timeout(30000) });
      if (!r.ok) throw new Error('รหัส ' + r.status);
      return await r.json();
    } catch (e) { if (i === 3) throw e; await wait(5000 * (i + 1)); }
  }
}
async function crypto() {
  const now = Date.now(), list = (await get('/api/v3/ticker/24hr?type=MINI')).filter(x => x.symbol.endsWith('USDT') && x.count > 0 && now - x.closeTime < 864e5).map(x => x.symbol);
  const rows = [], q = [...list]; let ok = 0;
  await Promise.all([...Array(6)].map(async () => {
    while (q.length) {
      const s = q.shift();
      try {
        let all = [], end = '';
        for (let p = 0; p < 3; p++) { const k = await get(`/api/v3/klines?symbol=${encodeURIComponent(s)}&interval=1d&limit=1000${end}`); all = k.concat(all); if (k.length < 1000) break; end = '&endTime=' + (k[0][0] - 1); }
        const r = analyse('c', s, all.filter(k => k[6] < now).map(k => ({ t: k[0], o: +k[1], h: +k[2], l: +k[3], c: +k[4] })));
        ok++; if (r) rows.push(r);
      } catch (e) { console.log('::warning::ข้าม', s, e.message); }
    }
  }));
  if (ok < list.length / 2) throw new Error('ได้ข้อมูลไม่ถึงครึ่ง');
  return rows;
}
function stocks(m) {
  const meta = JSON.parse(fs.readFileSync('out/meta.json', 'utf8'));
  return meta.list.filter(x => x.m === m && x.has).map(x => analyse(m, x.s, JSON.parse(fs.readFileSync(`out/${m}/${x.s}.json`, 'utf8')).map(r => ({ t: Date.parse(r[0] + 'T12:00:00Z'), o: r[1], h: r[2], l: r[3], c: r[4] })))).filter(Boolean);
}
(async () => {
  for (const m of todo) {
    try {
      const rows = m === 'c' ? await crypto() : stocks(m);
      const last = rows.map(r => r.d).sort().at(-1);
      for (const r of rows) if (Date.parse(last) - Date.parse(r.d) > 5 * 864e5) delete r.sig; // หยุดซื้อขาย
      fs.writeFileSync(`out/scan-${m}.json`, JSON.stringify({ at: Date.now(), last, rows }));
      console.log(m, rows.length, 'ตัว เข้าเงื่อนไขซื้อ', rows.filter(r => r.sig).length);
    } catch (e) { console.log('::warning::สแกนไม่สำเร็จ', m, e.message); }
  }
})();
