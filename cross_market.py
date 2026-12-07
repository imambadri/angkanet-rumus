#!/usr/bin/env python3
"""Perbandingan antar pasaran: apakah rumus yang bagus di satu pasaran
bagus juga di pasaran lain?"""
import json
import statistics


def load(m):
    rows = json.load(open('sweep-backtest-%s.json' % m))
    return {r["rumus"]: r for r in rows}


def corr(xs, ys):
    mx, my = statistics.mean(xs), statistics.mean(ys)
    cov = sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / len(xs)
    return cov / (statistics.pstdev(xs) * statistics.pstdev(ys))


mce = load('mce')
sgp = load('sgp')
mcc = load('mcc')
print("rumus per pasaran:", len(mce), len(sgp), len(mcc))

for a, b in [('mce', 'sgp'), ('mce', 'mcc'), ('sgp', 'mcc')]:
    da, db = load(a), load(b)
    xs = [da[k]["ratio"] for k in mce]
    ys = [db[k]["ratio"] for k in mce]
    print("korelasi train-ratio %s vs %s: %.3f" % (a, b, corr(xs, ys)))

top_mce = sorted(mce.values(), key=lambda r: (r["ratio"], r["rumus"]))[:10]
print("\nTop 10 Macau 00 (train) dan ratio mereka di pasaran lain:")
print("%-14s %6s %6s | %6s %6s | %6s %6s" %
      ("rumus", "mce-tr", "mce-te", "sgp-tr", "sgp-te", "mcc-tr", "mcc-te"))
seen = set()
for r in top_mce:
    k = r["rumus"]
    if k in seen:
        continue
    seen.add(k)
    print("%-14s %6.2f %6.2f | %6.2f %6.2f | %6.2f %6.2f" %
          (k, r["ratio"], r["test_ratio"],
           sgp[k]["ratio"], sgp[k]["test_ratio"],
           mcc[k]["ratio"], mcc[k]["test_ratio"]))

print("\nTop 5 train tiap pasaran:")
for m, d in [('mce', mce), ('sgp', sgp), ('mcc', mcc)]:
    top = sorted(d.values(), key=lambda r: (r["ratio"], r["rumus"]))[:5]
    print(" ", m, [r["rumus"] for r in top])
for m, d in [('mce', mce), ('sgp', sgp), ('mcc', mcc)]:
    print("%s: median train-ratio %.2f, median test-ratio %.2f, min train %.2f, min test %.2f" %
          (m, statistics.median([r["ratio"] for r in d.values()]),
           statistics.median([r["test_ratio"] for r in d.values()]),
           min(r["ratio"] for r in d.values()),
           min(r["test_ratio"] for r in d.values())))
