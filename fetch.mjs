// BIST gunluk ham veri indirici. Yalnizca halka acik fiyat/hacim verisi yazar.
// Kisisel liste, pozisyon veya not ICERMEZ.
import { mkdirSync, writeFileSync, readFileSync, existsSync } from 'node:fs';
import { symbols, screenStocks, stockIndices, Tickers } from 'borsajs';

const OUT = 'data';
mkdirSync(OUT, { recursive: true });
const PERIOD = process.env.PERIOD || '3mo'; // ilk calistirmada PERIOD=2y verin

// 1) Evren: borsajs listesi + endeks bilesenleri + (varsa) tickers.txt
const universe = new Set(symbols());
try {
  const names = await stockIndices();
  const wanted = names.filter((n) => /BIST (100|50|30|Katılım|Tüm|Yıldız|Ana)/i.test(String(n.name ?? n)));
  for (const n of wanted) {
    try {
      const rows = await screenStocks({ index: String(n.name ?? n) });
      rows.forEach((r) => r.symbol && universe.add(String(r.symbol).toUpperCase()));
    } catch (e) { console.log('endeks atlandi', n, String(e).slice(0, 80)); }
  }
} catch (e) { console.log('endeks listesi alinamadi:', String(e).slice(0, 120)); }
if (existsSync('tickers.txt')) {
  readFileSync('tickers.txt', 'utf8').split(/\s+/).filter(Boolean).forEach((s) => universe.add(s.toUpperCase()));
}
const list = [...universe].sort();
console.log('evren:', list.length, 'hisse');

// 2) Gecmis veri indir (yavas ve kibar: 10'luk gruplar)
const rows = new Map(); // sembol -> OHLCV[]
const failed = [];
for (let i = 0; i < list.length; i += 10) {
  const chunk = list.slice(i, i + 10);
  try {
    const data = await new Tickers(chunk).getHistory({ period: PERIOD, interval: '1d' });
    for (const s of chunk) { const bars = data[s]; if (bars?.length) rows.set(s, bars); else failed.push(s); }
  } catch (e) { failed.push(...chunk); console.log('grup hatasi', chunk[0], String(e).slice(0, 80)); }
  await new Promise((r) => setTimeout(r, 800));
}

// 3) Her hisse icin CSV: mevcut dosya ile birlestir (tarihe gore tekille)
const iso = (d) => new Date(d).toISOString().slice(0, 10);
for (const [s, bars] of rows) {
  const file = `${OUT}/${s}.csv`;
  const map = new Map();
  if (existsSync(file)) {
    readFileSync(file, 'utf8').split('\n').slice(1).filter(Boolean).forEach((l) => { const c = l.split(','); map.set(c[0], l); });
  }
  for (const b of bars) {
    if (![b.open, b.high, b.low, b.close].every(Number.isFinite) || b.close <= 0) continue;
    map.set(iso(b.date), [iso(b.date), b.open, b.high, b.low, b.close, b.volume].join(','));
  }
  const body = [...map.keys()].sort().map((k) => map.get(k)).join('\n');
  writeFileSync(file, 'date,open,high,low,close,volume\n' + body + '\n');
}

// 4) Durum dosyasi (veri kalitesi kontrolu icin)
let latest = '';
for (const bars of rows.values()) { const d = iso(bars[bars.length - 1].date); if (d > latest) latest = d; }
writeFileSync(`${OUT}/_status.json`, JSON.stringify({
  guncelleme_utc: new Date().toISOString(), son_islem_gunu: latest, hisse_sayisi: rows.size, basarisiz: failed,
}, null, 2) + '\n');
console.log('tamam:', rows.size, 'hisse, basarisiz:', failed.length, 'son gun:', latest);
if (rows.size < 50) { console.error('Cok az veri geldi, is basarisiz sayildi.'); process.exit(1); }
