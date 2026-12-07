#!/usr/bin/env python3
"""Konsensus lemah: jangan percaya satu rumus/varian saja.

Ide user: gabungkan beberapa sinyal, lalu ambil 1-2 kandidat
terbaik untuk meminimalkan kesalahan.
  - shio: gabungkan 3 varian (depan/tengah/belakang)
  - jumlah: gabungkan 3 varian (depan/tengah/2d)
  - as/cop/kepala/ekor: gabungkan banyak rumus (1 digit lemah di
    bawah banyak rumus = sinyal lebih kuat)

Untuk tiap nilai, hitung skor konsensus = di berapa sinyal dia
disebut lemah. Lalu backtest: apakah nilai dengan skor konsensus
tinggi memang lebih jarang muncul dibanding yang skornya rendah?

Pemakaian:
  python3 consensus.py --market mce --limit 200
"""
import argparse
import sys
from collections import Counter, defaultdict

from engine import (fetch_results, read_results_file, evaluate,
                    terms_from_keys, quantities)

FORMULAS_POSISI = ["A1", "A2", "A3", "C1", "K1", "E1",
                   "J1", "J2", "Js1", "Jt1", "Jd1", "J4D1"]


def lemah_set(results, market, fcol, keys, baris=15, patah=0):
    terms, ops = terms_from_keys(keys, [])
    r = evaluate(results, market, fcol, terms, ops, "", baris, patah)
    return set(int(x) for x in r["lemah"]), set(int(x) for x in r["ai"])


def main():
    ap = argparse.ArgumentParser(description="Konsensus lemah + backtest.")
    ap.add_argument("--market", default="mce")
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--baris", type=int, default=15)
    ap.add_argument("--patah", type=int, default=0)
    ap.add_argument("--file", default="",
                    help="pakai result dari file ini (satu angka 4 digit per baris), bukan dari API")
    args = ap.parse_args()

    results = (read_results_file(args.file) if args.file
               else fetch_results(args.market, limit=args.limit))
    n = len(results)
    first = args.baris + 1 + 8
    print("data: %d result (%s..%s), backtest %d draw"
          % (n, results[0], results[-1], n - first), file=sys.stderr)

    # --- backtest konsensus ---
    # shio: target SH / SHt / SHd ; jumlah: J / Jt / Jd ; posisi: A/C/K/E
    agg = defaultdict(lambda: [0, 0])  # (kelompok, skor) -> [kena, total]
    cur = {}
    for i in range(first, n):
        sub = results[:i]
        tgt = quantities(results[i])
        # shio 3 varian
        lem = {}
        for fcol in ["s", "st", "sd"]:
            lem[fcol], _ = lemah_set(sub, args.market, fcol, ["A1"],
                                     args.baris, args.patah)
        for v in range(1, 13):
            c = sum(1 for f in ["s", "st", "sd"] if v in lem[f])
            for pos, flag in [("shio-belakang", "SH"), ("shio-tengah", "SHt"),
                              ("shio-depan", "SHd")]:
                agg[(pos, c)][1] += 1
                if tgt[flag] == v:
                    agg[(pos, c)][0] += 1
        # jumlah 3 varian
        lemj = {}
        for fcol in ["j", "jt", "jd"]:
            lemj[fcol], _ = lemah_set(sub, args.market, fcol, ["A1"],
                                      args.baris, args.patah)
        for v in range(10):
            c = sum(1 for f in ["j", "jt", "jd"] if v in lemj[f])
            for pos, flag in [("jumlah-2d", "J"), ("jumlah-tengah", "Jt"),
                              ("jumlah-depan", "Jd")]:
                agg[(pos, c)][1] += 1
                if tgt[flag] == v:
                    agg[(pos, c)][0] += 1
        # posisi: konsensus antar rumus
        for fcol, flag in [("a", "A"), ("c", "C"), ("k", "K"), ("e", "E")]:
            counts = Counter()
            for key in FORMULAS_POSISI:
                lset, _ = lemah_set(sub, args.market, fcol, [key],
                                    args.baris, args.patah)
                for v in lset:
                    counts[v] += 1
            for v in range(10):
                c = counts[v]
                bucket = "0" if c == 0 else ("1-4" if c <= 4 else
                                             ("5-8" if c <= 8 else "9-12"))
                agg[("as" if fcol == "a" else
                     "cop" if fcol == "c" else
                     "kepala" if fcol == "k" else "ekor", bucket)][1] += 1
                if tgt[flag] == v:
                    agg[("as" if fcol == "a" else
                         "cop" if fcol == "c" else
                         "kepala" if fcol == "k" else "ekor", bucket)][0] += 1
        # (konsensus draw terakhir dihitung ulang dari data penuh di bawah)
    # --- konsensus terkini dari data penuh (jendela berakhir di result terbaru) ---
    cur = {"shio": {}, "jumlah": {}}
    for fcol in ["s", "st", "sd"]:
        cur["shio"][fcol], _ = lemah_set(results, args.market, fcol, ["A1"],
                                         args.baris, args.patah)
    for fcol in ["j", "jt", "jd"]:
        cur["jumlah"][fcol], _ = lemah_set(results, args.market, fcol, ["A1"],
                                           args.baris, args.patah)

    print("\n== BACKTEST: tingkat kemunculan result berikutnya per skor konsensus ==")
    print("   (kalau konsensus berhasil, angka harus TURUN saat skor naik)")
    for pos in ["shio-belakang", "shio-tengah", "shio-depan"]:
        row = []
        for c in range(4):
            kena, total = agg[(pos, c)]
            row.append("skor %d: %d/%d (%.1f%%)" % (c, kena, total,
                                                    100 * kena / total if total else 0))
        print("  %-14s %s" % (pos, " | ".join(row)))
    for pos in ["jumlah-2d", "jumlah-tengah", "jumlah-depan"]:
        row = []
        for c in range(4):
            kena, total = agg[(pos, c)]
            row.append("skor %d: %d/%d (%.1f%%)" % (c, kena, total,
                                                    100 * kena / total if total else 0))
        print("  %-14s %s" % (pos, " | ".join(row)))
    for pos in ["as", "cop", "kepala", "ekor"]:
        row = []
        for b in ["0", "1-4", "5-8", "9-12"]:
            kena, total = agg[(pos, b)]
            row.append("%s rumus: %d/%d (%.1f%%)" % (b, kena, total,
                                                     100 * kena / total if total else 0))
        print("  %-14s %s" % (pos, " | ".join(row)))

    print("\n== KONSENSUS TERKINI (data s/d %s) — 1-2 kandidat terkuat ==" % results[-1])
    for label, lem, uni in [("shio", cur["shio"], range(1, 13)),
                            ("jumlah", cur["jumlah"], range(10))]:
        cnt = Counter()
        for f, s in lem.items():
            for v in s:
                cnt[v] += 1
        for f, s in lem.items():
            print("  %-7s lemah %s: %s" % (label, f,
                  ", ".join(str(v).zfill(2) if label == "shio" else str(v)
                            for v in sorted(s))))
        top = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:2]
        print("  -> kandidat terkuat (%s lemah di 3/3 varian): %s"
              % (label, ", ".join(str(v).zfill(2) if label == "shio" else str(v)
                                 for v, c in top if c == 3) or "-"))
        print("     skor konsensus: %s" %
              ", ".join("%s:%d/3" % (str(v).zfill(2) if label == "shio" else str(v), c)
                        for v, c in sorted(cnt.items(), key=lambda kv: -kv[1])[:5]))
    # posisi terkini
    for fcol, nama in [("a", "as"), ("c", "cop"), ("k", "kepala"), ("e", "ekor")]:
        counts = Counter()
        for key in FORMULAS_POSISI:
            lset, _ = lemah_set(results, args.market, fcol, [key],
                                args.baris, args.patah)
            for v in lset:
                counts[v] += 1
        top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:2]
        print("  %-7s kandidat terkuat (lemah di rumus terbanyak): %s"
              % (nama, ", ".join("%d (%d/%d rumus)" % (v, c, len(FORMULAS_POSISI))
                                 for v, c in top)))


if __name__ == "__main__":
    main()
