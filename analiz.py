#!/usr/bin/env python3
"""BIST gunluk veri analizi (bist-veri deposu). Kullanim: python3 analiz.py data [HISSE ...]
Yalnizca halka acik fiyat/hacim verisini okur; kisisel liste icermez.
Cikti: piyasa nefesi, 1 ay / 3 ay / 5 gun momentum siralamalari, kurulum (K1/K2/K4) adaylari, istenen hisselerin satiri.
Not: open sutunu bos; volume = lot (tahmini). TL hacim = lot * kapanis (yaklasik)."""
import csv, glob, json, math, os, statistics as st, sys

D = sys.argv[1] if len(sys.argv) > 1 else 'data'
ASK = [a.upper() for a in sys.argv[2:]]

def load(fn):
    rows = []
    with open(fn, newline='') as f:
        for r in csv.DictReader(f):
            try:
                x = (r['date'], float(r['high']), float(r['low']), float(r['close']), float(r['volume'] or 0))
                if x[1] > 0 and x[2] > 0 and x[3] > 0: rows.append(x)
            except (ValueError, KeyError):
                pass
    rows.sort()
    return rows

def sma(x, n, end=None):
    end = len(x) if end is None else end
    return sum(x[end - n:end]) / n if end >= n else None

def rsi(c, n=14):
    if len(c) < n + 2: return None
    g = [max(c[i] - c[i - 1], 0) for i in range(1, len(c))]
    l = [max(c[i - 1] - c[i], 0) for i in range(1, len(c))]
    ag, al = sum(g[:n]) / n, sum(l[:n]) / n
    for i in range(n, len(g)):
        ag = (ag * (n - 1) + g[i]) / n; al = (al * (n - 1) + l[i]) / n
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)

def atr(h, l, c, n=14):
    if len(c) < n + 2: return None
    tr = [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))]
    a = sum(tr[:n]) / n
    for i in range(n, len(tr)): a = (a * (n - 1) + tr[i]) / n
    return a

def ret(c, n):
    return (c[-1] / c[-1 - n] - 1) * 100 if len(c) > n and c[-1 - n] > 0 else None

def bbw(c, end):
    if end < 20: return None
    w = c[end - 20:end]; m = sum(w) / 20
    return 4 * st.pstdev(w) / m * 100 if m else None

S = {}
status = {}
try: status = json.load(open(os.path.join(D, '_status.json')))
except Exception: pass
for fn in glob.glob(os.path.join(D, '*.csv')):
    sym = os.path.basename(fn)[:-4]
    r = load(fn)
    if len(r) < 25: continue
    d = [x[0] for x in r]; h = [x[1] for x in r]; l = [x[2] for x in r]; c = [x[3] for x in r]; v = [x[4] for x in r]
    m20, m50 = sma(c, 20), sma(c, 50)
    m20p = sma(c, 20, len(c) - 5)
    m50p = sma(c, 50, len(c) - 5) if len(c) >= 55 else None
    av20 = sma(v[:-1], 20) if len(v) > 21 else None
    tl20 = (sum(v[-21:-1][i] * c[-21:-1][i] for i in range(20)) / 20) if len(v) > 21 else None
    hi20 = max(h[-21:-1]) if len(h) > 21 else None
    hi55 = max(h[-56:-1]) if len(h) > 56 else None
    rng = h[-1] - l[-1]
    cpos = (c[-1] - l[-1]) / rng if rng > 0 else 0.5
    a = atr(h, l, c)
    b_now = bbw(c, len(c)); b_hist = [bbw(c, e) for e in range(max(20, len(c) - 60), len(c) - 3)]
    b_hist = [x for x in b_hist if x]
    squeeze = bool(b_now and b_hist and min(bbw(c, len(c) - k) or 1e9 for k in (1, 2, 3, 4)) <= sorted(b_hist)[max(0, len(b_hist) // 5)])
    up = 0
    for i in range(len(c) - 1, 0, -1):
        if c[i] / c[i - 1] - 1 >= 0.095: up += 1
        else: break
    S[sym] = dict(
        sym=sym, date=d[-1], close=c[-1], r1=ret(c, 1), r5=ret(c, 5), r10=ret(c, 10), r21=ret(c, 21), r63=ret(c, 63),
        m20=m20, m50=m50, m20up=(m20 > m20p) if (m20 and m20p) else None, m50up=(m50 > m50p) if (m50 and m50p) else None,
        rsi=rsi(c), rsi_prev=rsi(c[:-1]), atrp=(a / c[-1] * 100) if a else None, volx=(v[-1] / av20) if av20 else None,
        tl20=tl20, hi20=hi20, hi55=hi55, cpos=cpos, squeeze=squeeze, limitup=up,
        n=len(c), dd63=(c[-1] / max(h[-63:]) - 1) * 100 if len(h) >= 63 else None,
        lowdist=(c[-1] / min(l[-63:]) - 1) * 100 if len(l) >= 63 else None,
        prev_close=c[-2], prev_m20=sma(c, 20, len(c) - 1),
    )

last = max((s['date'] for s in S.values()), default='')
cur = {k: s for k, s in S.items() if s['date'] == last}
stale = sorted(k for k, s in S.items() if s['date'] != last)

def med(key, only=None):
    xs = [s[key] for s in (only or cur.values()) if s.get(key) is not None]
    return st.median(xs) if xs else None
liq = [s for s in cur.values() if (s['tl20'] or 0) >= 50e6]
mk = {k: med(k, liq) for k in ('r1', 'r5', 'r21', 'r63')}

print(f"VERI: son gun {last}; {len(cur)} guncel hisse, {len(stale)} eski ({','.join(stale[:12])}); _status son_islem_gunu={status.get('son_islem_gunu')}")
adv = sum(1 for s in cur.values() if (s['r1'] or 0) > 0); dec = sum(1 for s in cur.values() if (s['r1'] or 0) < 0)
a50 = [s for s in cur.values() if s['m50']]; a20 = [s for s in cur.values() if s['m20']]
print(f"NEFES: yukselen {adv} / dusen {dec} | kapanis>MA50: {sum(1 for s in a50 if s['close']>s['m50'])*100//max(1,len(a50))}% | kapanis>MA20: {sum(1 for s in a20 if s['close']>s['m20'])*100//max(1,len(a20))}% | MA20 yukselen: {sum(1 for s in a20 if s['m20up'])*100//max(1,len(a20))}%")
f = lambda x, p=1: ('-' if x is None else f"{x:.{p}f}")
print(f"LIKIT(20g ort. TL hacim>=50mn) {len(liq)} hisse medyan getiri: 1g {f(mk['r1'])}% 5g {f(mk['r5'])}% 1ay {f(mk['r21'])}% 3ay {f(mk['r63'])}%  (BIST100 yerine vekil)")

def line(s):
    rs = (s['r21'] - mk['r21']) if (s['r21'] is not None and mk['r21'] is not None) else None
    fl = []
    if s['hi20'] and s['close'] > s['hi20']: fl.append('K1:20g-zirve')
    if s['hi55'] and s['close'] > s['hi55']: fl.append('55g-zirve')
    if s['limitup'] >= 1: fl.append(f"tavan{s['limitup']}")
    if s['squeeze'] and s['hi20'] and s['close'] > s['hi20']: fl.append('K4')
    return (f"{s['sym']:<6}{s['close']:>9.2f} 1g{f(s['r1']):>6} 5g{f(s['r5']):>6} 1ay{f(s['r21']):>7} 3ay{f(s['r63']):>7} RSI{f(s['rsi'],0):>4} ATR%{f(s['atrp']):>5} "
            f"hacimx{f(s['volx']):>5} TL20g{(s['tl20'] or 0)/1e6:>7.0f}mn MA20{'+' if s['m20'] and s['close']>s['m20'] else '-'}MA50{'+' if s['m50'] and s['close']>s['m50'] else '-'} RG1ay{f(rs):>6} {' '.join(fl)}")

def top(title, key, n=15, rev=True, minn=60):
    xs = [s for s in cur.values() if s[key] is not None and s['n'] >= minn]
    xs.sort(key=lambda s: s[key], reverse=rev)
    print(f"\n== {title} ==")
    for s in xs[:n]: print(line(s))

top('1 AY EN COK YUKSELEN (kisit yok, TL20g hacme bak)', 'r21')
top('3 AY EN COK YUKSELEN', 'r63')
top('5 GUN EN COK YUKSELEN', 'r5')
top('1 AY EN COK DUSEN (sert dusus: tepki/kisa pozisyon fikri)', 'r21', 10, False)
top('3 AY EN COK DUSEN', 'r63', 10, False)

# Ivme: 5g ve 1ay guclu, bugun de yukari; dipten donus: 3ay dususte, son 5g yukari
print("\n== IVME (1ay>=+15%, 5g>=+5%, MA20 ustu) ==")
for s in sorted((s for s in cur.values() if (s['r21'] or -99) >= 15 and (s['r5'] or -99) >= 5 and s['m20'] and s['close'] > s['m20']), key=lambda s: -(s['r5'] or 0))[:15]: print(line(s))
print("\n== DIPTEN DONUS (3ay<=-25%, 5g>=+5%, bugun yukari) ==")
for s in sorted((s for s in cur.values() if (s['r63'] or 0) <= -25 and (s['r5'] or -99) >= 5 and (s['r1'] or 0) > 0), key=lambda s: -(s['r5'] or 0))[:15]: print(line(s))

# Kurulumlar (likidite etiketli, kisit degil)
k1 = [s for s in cur.values() if s['hi20'] and s['close'] > s['hi20'] and (s['volx'] or 0) >= 1.5 and s['cpos'] >= 0.75]
k2 = [s for s in cur.values() if s['m50'] and s['m20'] and s['close'] > s['m50'] and s['m50up'] and s['prev_close'] <= s['prev_m20'] * 1.01 and s['close'] > s['prev_close']
      and s['rsi'] and s['rsi_prev'] and 40 <= s['rsi_prev'] <= 55 and s['rsi'] > s['rsi_prev']]
k4 = [s for s in cur.values() if s['squeeze'] and s['hi20'] and s['close'] > s['hi20'] and (s['volx'] or 0) >= 1.2]
for t, xs in (('K1 KIRILIM (20g zirve, hacim>=1.5x, kapanis ustte %25)', k1), ('K2 TREND ICI GERI CEKILME', k2), ('K4 SIKISMA SONRASI CIKIS', k4)):
    print(f"\n== {t}: {len(xs)} ==")
    for s in sorted(xs, key=lambda s: -(s['tl20'] or 0))[:12]: print(line(s))

if ASK:
    print("\n== ISTENEN HISSELER ==")
    for a in ASK:
        print(line(S[a]) if a in S else f"{a}: veri yok")
