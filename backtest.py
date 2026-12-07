#!/usr/bin/env python3
"""Backtest Rumus Harian: apakah 'lemah' benar-benar lemah?

Untuk tiap result di masa lalu, hitung lemah dari 15 result SEBELUMNYA
(persis seperti yang dilakukan tool), lalu periksa apakah result
berikutnya jatuh di dalam himpunan lemah atau tidak.

Kalau lemah itu murni kebetulan, tingkat kemunculannya harus sama
dengan ukuran himpunan lemah dibagi ukuran semestanya:
  - shio: lemah ~3 dari 12  -> peluang acak ~25%
  - digit (as/cop/kepala/ekor): lemah ~3 dari 10 -> peluang acak ~30%
Kalau jauh di bawah itu, lemah memang cenderung tidak keluar
(pemangkasan punya nilai). Kalau di atas itu, lemah justru
cenderung keluar (hati-hati).

Juga melacak 'cold streak': berapa lama sebuah shio/digit bertahan
di dalam himpunan lemah berturut-turut, dan apa yang terjadi setelah
streak panjang — apakah dia muncul, atau keluar dari lemah begitu saja.

Pemakaian:
  python3 backtest.py --market mce --limit 200
"""
import argparse
import sys
from collections import Counter
from engine import (fetch_results, read_results_file, evaluate,
                    terms_from_keys, quantities, normalize_target)
from lemah import VARIANTS, VARIANT_LABELS


def backtest(results, market, fcol, keys, ops=None, sf="", baris=15, patah=0):
    fcol = normalize_target(VARIANTS.get(fcol, fcol))
    terms, o = terms_from_keys(keys, ops)
    is_shio = fcol in ("s", "sd", "st")
    universe = 12 if is_shio else 10
    flag = {"s": "SH", "st": "SHt", "sd": "SHd", "a": "A", "c": "C",
            "k": "K", "e": "E", "j": "J", "jt": "Jt", "jd": "Jd"}[fcol]
    total = 0
    lemah_hits = 0
    ai_hits = 0
    lemah_sizes = []
    ai_sizes = []
    streak = {s: 0 for s in (range(1, 13) if is_shio else range(10))}
    ended_by_hit = []      # (panjang streak, nilai) saat dia muncul
    ended_by_exit = []     # (panjang streak, nilai) saat dia keluar dari lemah
    for i in range(baris + 1 + 8, len(results)):
        r = evaluate(results[:i], market, fcol, terms, o, sf, baris, patah)
        lemah = set(int(x) for x in r["lemah"])
        ai = set(int(x) for x in r["ai"])
        target = quantities(results[i])[flag]
        total += 1
        lemah_sizes.append(len(lemah))
        ai_sizes.append(len(ai))
        if target in lemah:
            lemah_hits += 1
            if streak[target] > 0:
                ended_by_hit.append((streak[target] + 1, target))
            streak[target] = 0
        if target in ai:
            ai_hits += 1
        for s in list(streak):
            if s == target:
                continue
            if s in lemah:
                streak[s] += 1
            else:
                if streak[s] > 0:
                    ended_by_exit.append((streak[s], s))
                streak[s] = 0
    avg_lemah = sum(lemah_sizes) / max(1, len(lemah_sizes))
    return {
        "varian": VARIANT_LABELS.get(fcol, fcol),
        "rumus": " ".join(keys) + ((" ." + sf) if sf else ""),
        "total": total,
        "lemah_hit": lemah_hits,
        "lemah_rate": lemah_hits / total if total else 0,
        "lemah_chance": avg_lemah / universe,
        "avg_lemah": avg_lemah,
        "ai_hit": ai_hits,
        "ai_rate": ai_hits / total if total else 0,
        "ai_chance": (sum(ai_sizes) / max(1, len(ai_sizes))) / universe,
        "ended_by_hit": ended_by_hit,
        "ended_by_exit": ended_by_exit,
        "streak_terpanjang_hit": max([s for s, _ in ended_by_hit], default=0),
        "streak_terpanjang_exit": max([s for s, _ in ended_by_exit], default=0),
    }


def main():
    ap = argparse.ArgumentParser(description="Backtest lemah Rumus Harian.")
    ap.add_argument("--market", default="mce")
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--baris", type=int, default=15)
    ap.add_argument("--patah", type=int, default=0)
    ap.add_argument("--key1", default="A1")
    ap.add_argument("--file", default="",
                    help="pakai result dari file ini (satu angka 4 digit per baris), bukan dari API")
    args = ap.parse_args()

    results = (read_results_file(args.file) if args.file
               else fetch_results(args.market, limit=args.limit))
    print("data: %d result (%s..%s), backtest %d draw"
          % (len(results), results[0], results[-1], len(results) - args.baris - 1),
          file=sys.stderr)
    for fcol in ["s", "a", "c", "k", "e", "j", "jt", "jd"]:
        r = backtest(results, args.market, fcol, [args.key1],
                     baris=args.baris, patah=args.patah)
        print("%-14s rumus %-4s | %3d draw | lemah kena %3d (%5.1f%%, acak %5.1f%%) | "
              "AI kena %3d (%5.1f%%, acak %5.1f%%) | streak terpanjang: muncul %d, keluar %d"
              % (r["varian"], args.key1, r["total"], r["lemah_hit"],
                 r["lemah_rate"] * 100, r["lemah_chance"] * 100,
                 r["ai_hit"], r["ai_rate"] * 100, r["ai_chance"] * 100,
                 r["streak_terpanjang_hit"], r["streak_terpanjang_exit"]))
        if fcol == "s":
            long_hits = [s for s, _ in r["ended_by_hit"] if s >= 5]
            long_exits = [s for s, _ in r["ended_by_exit"] if s >= 5]
            print("   streak shio >=5 draw yang berakhir dengan MUNCUL: %d %s"
                  % (len(long_hits), sorted(long_hits, reverse=True)[:10]))
            print("   streak shio >=5 draw yang berakhir dengan KELUAR dari lemah: %d %s"
                  % (len(long_exits), sorted(long_exits, reverse=True)[:10]))


if __name__ == "__main__":
    main()
