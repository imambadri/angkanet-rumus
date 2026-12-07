#!/usr/bin/env python3
"""Sweep rumus shio dinilai dari BACKTEST, bukan dari besar lemah.

Untuk tiap rumus, hitung lemah dari 15 result sebelum tiap draw
(persis seperti tool), lalu periksa apakah result berikutnya jatuh
di dalam himpunan lemah. Rumus yang bagus = lemahnya JARANG kena
dibanding peluang acak (ratio = hit_rate / chance < 1).

Supaya tidak tertipu overfitting, data dibagi dua:
  - TRAIN: draw awal  -> untuk memilih rumus terbaik
  - TEST : draw akhir  -> untuk memeriksa apakah yang terbaik di train
    tetap bagus di data yang belum pernah dilihat
Kalau yang terbaik di train jeblok di test, artinya tidak ada rumus
yang benar-benar unggul — yang bagus di train itu cuma kebetulan.

Kecepatan: mesin lokal, ~8 ms per rumus (1 panggilan API untuk
ambil data, sisanya dihitung sendiri).

Pemakaian:
  python3 sweep_backtest.py --market mce --limit 200
"""
import argparse
import itertools
import sys
import time
from collections import Counter

from engine import (fetch_results, read_results_file, quantities, droot,
                    apply_mistik, MISTIK_KEYS, BASES, min_cover_single)


def starts_for_formula(all_q, terms, ops, sf):
    """Digit awal roda untuk tiap baris (None kalau sumber lag tak ada)."""
    starts = []
    for i in range(len(all_q)):
        vals = []
        ok = True
        for (base, lag, mist) in terms:
            j = i - (lag - 1)
            if j < 0:
                ok = False
                break
            vals.append(apply_mistik(all_q[j][base], mist))
        if not ok:
            starts.append(None)
            continue
        total = vals[0]
        for op, v in zip(ops, vals[1:]):
            total = total + v if op == "+" else total - v
        d = droot(total)
        starts.append(apply_mistik(d, sf))
    return starts


def backtest_shio(all_q, starts, idxs, baris=15, patah=0):
    """Untuk tiap draw i di idxs: lemah dari window [i-16, i-1].
    Kembalikan (hits, n, total_lemah_size)."""
    hits = 0
    lemah_total = 0
    n = 0
    for i in idxs:
        win = list(range(i - baris - 1, i))  # 16 baris: i-16 .. i-1
        if any(starts[j] is None for j in win):
            continue
        hit_col = []
        for j in win[:-1]:  # 15 baris cover (kecuali baris terakhir)
            s0 = 12 if starts[j] == 0 else starts[j]
            hit_col.append((all_q[j + 1]["SH"] - s0) % 12)
        active = min_cover_single(hit_col, patah, 12)
        last = starts[win[-1]]
        s0 = 12 if last == 0 else last
        wheel = [(s0 + c - 1) % 12 + 1 for c in range(12)]
        kf = set(wheel[c] for c in active)
        lemah = set(range(1, 13)) - kf
        lemah_total += len(lemah)
        n += 1
        if all_q[i]["SH"] in lemah:
            hits += 1
    return hits, n, lemah_total


def main():
    ap = argparse.ArgumentParser(description="Sweep rumus shio by backtest.")
    ap.add_argument("--market", default="mce")
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--baris", type=int, default=15)
    ap.add_argument("--patah", type=int, default=0)
    ap.add_argument("--train-n", type=int, default=120)
    ap.add_argument("--file", default="",
                    help="pakai result dari file ini (satu angka 4 digit per baris), bukan dari API")
    args = ap.parse_args()

    results = (read_results_file(args.file) if args.file
               else fetch_results(args.market, limit=args.limit))
    all_q = [quantities(r) for r in results]
    n = len(results)
    # draw pertama yang bisa di-backtest (butuh 16 baris + lag s/d 9)
    first = args.baris + 1 + 8
    idxs = list(range(first, n))
    train_idx = idxs[:args.train_n]
    test_idx = idxs[args.train_n:]
    print("data: %d result (%s..%s); backtest %d draw "
          "(train %d, test %d)" % (n, results[0], results[-1], len(idxs),
                                   len(train_idx), len(test_idx)),
          file=sys.stderr)

    keys = ["%s%d" % (b, lag) for b in BASES for lag in range(1, 10)]
    from lemah import decode_acc_token
    base_map = {"A": 0, "C": 1, "K": 2, "E": 3, "J": 4, "Jt": 5,
                "Jd": 6, "Js": 7, "J3D": 8, "J4D": 9, "J5D": 10}

    def base_of(tok):
        for b in sorted(base_map, key=len, reverse=True):
            if tok.upper().startswith(b.upper()):
                return b
        return None

    formulas = []  # (label, terms, ops, sf)
    for k in keys:
        for m in [""] + MISTIK_KEYS:
            tok = k + m
            d = decode_acc_token(tok)
            formulas.append((tok, [(base_of(tok), d["m"], d["s"])], [], ""))
    for k1 in keys:
        for op in ("+", "-"):
            for k2 in keys:
                t1 = decode_acc_token(k1)
                t2 = decode_acc_token(k2)
                formulas.append(("%s %s %s" % (k1, op, k2),
                                 [(base_of(k1), t1["m"], t1["s"]),
                                  (base_of(k2), t2["m"], t2["s"])],
                                 [op], ""))

    t0 = time.time()
    out = []
    for label, terms, ops, sf in formulas:
        starts = starts_for_formula(all_q, terms, ops, sf)
        th, tn, tl = backtest_shio(all_q, starts, train_idx,
                                   args.baris, args.patah)
        sh, sn, sl = backtest_shio(all_q, starts, test_idx,
                                   args.baris, args.patah)
        if tn == 0 or sn == 0:
            continue
        train_rate = th / tn
        train_chance = (tl / tn) / 12
        test_rate = sh / sn
        test_chance = (sl / sn) / 12
        ratio = train_rate / train_chance if train_chance else 9.9
        test_ratio = test_rate / test_chance if test_chance else 9.9
        out.append({"rumus": label, "train_hits": th, "train_n": tn,
                    "train_rate": train_rate, "train_chance": train_chance,
                    "ratio": ratio, "avg_lemah": tl / tn,
                    "test_hits": sh, "test_n": sn, "test_rate": test_rate,
                    "test_chance": test_chance, "test_ratio": test_ratio})
    dt = time.time() - t0
    print("sweep: %d rumus dalam %.1f detik (%.0f rumus/detik)"
          % (len(out), dt, len(out) / dt), file=sys.stderr)
    out.sort(key=lambda x: (x["ratio"], x["rumus"]))
    print("\nTOP 15 by ratio train (lemah kena / peluang acak; <1 = lebih dingin dari acak):")
    print("%-16s %8s %8s %7s %7s | %8s %8s %7s %7s" %
          ("rumus", "train", "rate", "acak", "ratio", "test", "rate", "acak", "ratio"))
    for r in out[:15]:
        print("%-16s %3d/%-4d %6.1f%% %6.1f%% %6.2f | %3d/%-4d %6.1f%% %6.1f%% %6.2f  (lemah rata-rata %.2f)"
              % (r["rumus"], r["train_hits"], r["train_n"], r["train_rate"] * 100,
                 r["train_chance"] * 100, r["ratio"], r["test_hits"], r["test_n"],
                 r["test_rate"] * 100, r["test_chance"] * 100, r["test_ratio"],
                 r["avg_lemah"]))
    import json
    json.dump(out, open("sweep-backtest-%s.json" % args.market, "w"), ensure_ascii=False)
    print("\nhasil lengkap tersimpan di sweep-backtest-%s.json" % args.market, file=sys.stderr)


if __name__ == "__main__":
    main()
