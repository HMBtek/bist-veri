// BIST gunluk ham veri indirici (kaynak: Is Yatirim halka acik fiyat servisi).
// Yalnizca halka acik fiyat/hacim verisi yazar. Kisisel liste, pozisyon veya not ICERMEZ.
// Not: kaynak acilis fiyati vermez; open sutunu bos birakilir. volume = lot (TL hacim / agirlikli ort. fiyat).
import { mkdirSync, writeFileSync, readFileSync, existsSync } from 'node:fs';
import { symbols } from 'borsajs';

const OUT = 'data';
mkdirSync(OUT, { recursive: true });
const PERIOD = process.env.PERIOD || '3mo'; // ilk calistirmada PERIOD=2y verin
const URL = 'https://www.isyatirim.com.tr/_layouts/15/Isyatirim.Website/Common/Data.aspx/HisseTekil';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// 1) Evren: borsajs listesi + (varsa) tickers.txt
const universe = new Set(symbols());
if (existsSync('tickers.txt')) {
  readFileSync('tickers.txt', 'utf8').split(/\s+/).filter(Boolean).forEach((s) => universe.add(s.toUpperCase()));
}
const list = [...universe].sort();
console.log('evren:', list.length, 'hisse');

// 2) Tarih araligi
const days = { '5d': 7, '1mo': 31, '3mo': 93, '6mo': 186, '1y': 366, '2y': 731 }[PERIOD] || 93;
const end = new Date();
const start = new Date(end.getTime() - days * 86400000);
const dmy = (d) => `${String(d.getUTCDate()).padStart(2, '0')}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${d.getUTCFullYear()}`;
const isoFromDmy = (s) => { const [d, m, y] = s.split('-'); return `${y}-${m}-${d}`; };

async function getBars(sym) {
  const url = `${URL}?hisse=${encodeURIComponent(sym)}&startdate=${dmy(start)}&enddate=${dmy(end)}`;
  let lastErr;
  for (let attempt = 1; attempt <= 3; attempt++) {
    try {
      const res = await fetch(url, { headers: { 'User-Agent': 'Mozilla/5.0 (compatible; bist-veri)', Accept: 'application/json' } });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const j = await res.json();
      if (!j.ok) throw new Error(String(j.errorDescription || 'ok=false').slice(0, 80));
      const bars = [];
      for (const r of j.value || []) {
        const close = Number(r.HGDG_KAPANIS), high = Number(r.HGDG_MAX), low = Number(r.HGDG_MIN), aof = Number(r.HGDG_AOF), tl = Number(r.HGDG_HACIM);
        if (![close, high, low].every(Number.isFinite) || close <= 0) continue;
        const lot = aof > 0 && Number.isFinite(tl) ? Math.round(tl / aof) : '';
        bars.push({ date: isoFromDmy(r.HGDG_TARIH), high, low, close, lot });
      }
      return bars;
    } catch (e) { lastErr = e; await sleep(1000 * attempt); }
  }
  throw lastErr;
}

// 3) Indir (yavas ve kibar) ve CSV'lerle birlestir
const rows = new Map();
const failed = [];
const errors = {};
for (let i = 0; i < list.length; i += 5) {
  const chunk = list.slice(i, i + 5);
  await Promise.all(chunk.map(async (s) => {
    try {
      const bars = await getBars(s);
      if (bars.length) rows.set(s, bars); else failed.push(s);
    } catch (e) { failed.push(s); const k = String(e).slice(0, 60); errors[k] = (errors[k] || 0) + 1; }
  }));
  await sleep(300);
}
if (Object.keys(errors).length) console.log('hata ozeti:', JSON.stringify(errors));

for (const [s, bars] of rows) {
  const file = `${OUT}/${s}.csv`;
  const map = new Map();
  if (existsSync(file)) {
    readFileSync(file, 'utf8').split('\n').slice(1).filter(Boolean).forEach((l) => map.set(l.split(',')[0], l));
  }
  for (const b of bars) map.set(b.date, [b.date, '', b.high, b.low, b.close, b.lot].join(','));
  const body = [...map.keys()].sort().map((k) => map.get(k)).join('\n');
  writeFileSync(file, 'date,open,high,low,close,volume\n' + body + '\n');
}

// 4) Durum dosyasi
let latest = '';
for (const bars of rows.values()) { const d = bars[bars.length - 1].date; if (d > latest) latest = d; }
writeFileSync(`${OUT}/_status.json`, JSON.stringify({
  guncelleme_utc: new Date().toISOString(), son_islem_gunu: latest, hisse_sayisi: rows.size, basarisiz: failed,
}, null, 2) + '\n');
console.log('tamam:', rows.size, 'hisse, basarisiz:', failed.length, 'son gun:', latest);
if (rows.size < 50) { console.error('Cok az veri geldi, is basarisiz sayildi.'); process.exit(1); }
