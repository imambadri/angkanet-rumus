#!/usr/bin/env python3
"""Mesin lokal Rumus Harian ANGKANET.

Masalahnya: 9 selector rumus = 62,5 MILIAR kombinasi. Lewat API
(1 detik/kombinasi) itu butuh ~2.000 tahun. Solusinya: ambil data
pengeluaran SEKALI, lalu hitung rumus apa pun secara lokal.

Semua logika server sudah dipelajari dari kode + API-nya:
  - roda dari digit rumus (key -> mistik -> gabung akar digital -> Set)
  - hit per sel vs result baris berikutnya
  - activeCols = Set Cover minimum (boleh `patah` baris tak ter-cover,
    seri dipilih yang hurufnya paling kecil)
  - AI = nilai kolom cover di baris terakhir; lemah = komplemennya

Pemakaian:
  python3 engine.py --validasi        # bandingkan mesin lokal vs API live
  python3 engine.py --sweep2 shio     # semua kombinasi 2 key (tanpa mistik)
  python3 engine.py --sweep1 shio     # semua key tunggal (+ semua mistik)
"""
import argparse
import itertools
import json
import sys
from lemah import (call_api, decode_acc_token, wla_encode, MARKETS,
                   MARKET_NAMES, VARIANTS, VARIANT_LABELS, normalize_target)

MISTIK = {
    "ml": {0: 1, 1: 0, 2: 5, 3: 8, 4: 7, 5: 2, 6: 9, 7: 4, 8: 3, 9: 6},
    "ix": {d: (d + 5) % 10 for d in range(10)},
    "mb": {0: 8, 1: 7, 2: 6, 3: 9, 4: 5, 5: 4, 6: 2, 7: 1, 8: 0, 9: 3},
    "ty": {0: 7, 1: 4, 2: 9, 3: 6, 4: 1, 5: 8, 6: 3, 7: 0, 8: 5, 9: 2},
    "m0": {0: 6, 1: 5, 2: 8, 3: 7, 4: 9, 5: 1, 6: 0, 7: 3, 8: 2, 9: 4},
    "m1": {d: (1 - d) % 10 for d in range(10)},
    "m3": {d: (3 - d) % 10 for d in range(10)},
    "m5": {d: (5 - d) % 10 for d in range(10)},
    "m7": {d: (7 - d) % 10 for d in range(10)},
    "m8": {0: 8, 1: 7, 2: 6, 3: 5, 4: 9, 5: 3, 6: 2, 7: 1, 8: 0, 9: 4},
    "m9": {d: (9 - d) % 10 for d in range(10)},
}
MISTIK_KEYS = ["ml", "ix", "mb", "ty", "m0", "m1", "m3", "m5", "m7", "m8", "m9"]
BASES = ["A", "C", "K", "E", "J", "Js", "J4D", "J3D", "Jt", "Jd"]

# varian dengan SATU flag hit (tiap baris ditutupi tepat 1 kolom)
SINGLE_FLAG = {"s": "SH", "st": "SHt", "sd": "SHd", "a": "A", "c": "C",
               "k": "K", "e": "E", "j": "J", "jt": "Jt", "jd": "Jd"}
# varian dengan beberapa flag (OR per kolom)
OR_FLAGS = {"ai": ("K", "E"), "ait": ("C", "K"), "aid": ("A", "C"),
            "ai3d": ("C", "K", "E"), "cb": ("A", "C", "K", "E"),
            "bbfs4d": ("A", "C", "K", "E")}
# varian dengan syarat gabungan (AND antar flag)
AND_FLAGS = {"ke": ("K", "E"), "bbfs2d": ("K", "E"),
             "bbfs3d": ("C", "K", "E")}


def droot(n):
    n = abs(int(n))
    while n > 9:
        n = sum(int(d) for d in str(n))
    return n


def shio2d(n):
    v = int(n) if str(n).isdigit() else 0
    s = (100 if v == 0 else v) % 12
    return 12 if s == 0 else s


def quantities(res):
    """Semua besaran turunan dari satu result 4 digit 'abcd'."""
    a, b, c, d = (int(x) for x in res)
    return {
        "A": a, "C": b, "K": c, "E": d,
        "J": droot(c + d), "Jt": droot(b + c), "Jd": droot(a + b),
        "Js": droot(abs(d - c)), "J3D": droot(b + c + d),
        "J4D": droot(a + b + c + d), "J5D": droot(a + b + c + d),
        "SH": shio2d(int(res[2:])), "SHt": shio2d(int(res[1:3])),
        "SHd": shio2d(int(res[:2])),
    }


def key_digit(q, base):
    return q[base]


def apply_mistik(d, m):
    if not m or m == "off":
        return d
    return MISTIK[m][d]


def formula_starts(results, terms, ops, sf):
    """Digit awal roda untuk tiap baris (results = list result, tertua->terbaru).
    terms: list (base, lag, mistik); ops: list '+'/'-' antar suku."""
    starts = []
    for i in range(len(results)):
        vals = []
        for (base, lag, mist) in terms:
            src = results[i - (lag - 1)]
            vals.append(apply_mistik(key_digit(quantities(src), base), mist))
        total = vals[0]
        for op, v in zip(ops, vals[1:]):
            total = total + v if op == "+" else total - v
        d = droot(total)
        d = apply_mistik(d, sf)
        starts.append(d)
    return starts


def wheel(start, is_shio):
    if is_shio:
        s0 = 12 if start == 0 else start
        return [(s0 + i - 1) % 12 + 1 for i in range(12)]
    return [(start + i) % 10 for i in range(10)]


def fetch_results(market, limit=40):
    """Satu panggilan API: ambil `limit`+1 result terbaru (tertua->terbaru)."""
    state = {"market": market, "limit": limit, "patah": 0, "fCol": "ai",
             "k1": 0, "m1": 1, "s1": "off", "op1": "+",
             "k2": -1, "m2": 1, "s2": "off", "op2": "+",
             "k3": -1, "m3": 1, "s3": "off", "sf": "off",
             "days": [], "targetD": 0}
    data = call_api(state)
    return [r["res"] for r in data["rows"]]


def read_results_file(path):
    """Baca result dari file teks: satu angka 4 digit per baris.
    Baris yang mengandung angka 4 digit diambil angkanya (jadi boleh
    ada tanggal/teks lain di baris yang sama); baris tanpa angka
    4 digit dilewati. Urutan file = tertua -> terbaru."""
    import re
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.search(r"(\d{4})", line)
            if m:
                out.append(m.group(1))
    if not out:
        raise ValueError("tidak ada result 4 digit di " + path)
    return out


def min_cover_single(hit_col, patah, maxcols):
    """Set Cover untuk varian 1 flag: tiap baris ditutupi tepat 1 kolom.
    hit_col[i] = kolom yang menutupi baris i. Buang kolom dengan hit
    paling sedikit (seri: buang indeks terbesar dulu) selama total
    baris yang tak ter-cover masih <= patah."""
    from collections import Counter
    cnt = Counter(hit_col)
    cols = sorted(set(hit_col))
    # urutan buang: hit paling sedikit dulu, seri -> indeks terbesar dulu
    drop_order = sorted(cols, key=lambda c: (cnt[c], -c))
    dropped, uncovered = [], 0
    for c in drop_order:
        if uncovered + cnt[c] <= patah:
            dropped.append(c)
            uncovered += cnt[c]
    return sorted(set(cols) - set(dropped))


def min_cover_generic(flag_masks, fcol, patah, maxcols, nrows):
    """Set Cover umum (varian multi-flag): cari subset terkecil
    (urutan leksikografis) yang baris tak ter-cover-nya <= patah."""
    allrows = (1 << nrows) - 1

    def covered(subset):
        if fcol in AND_FLAGS:
            need = AND_FLAGS[fcol]
            acc = None
            for fl in need:
                m = 0
                for c in subset:
                    m |= flag_masks[fl][c]
                acc = m if acc is None else (acc & m)
            return acc
        flags = OR_FLAGS.get(fcol, (fcol,))
        m = 0
        for c in subset:
            for fl in flags:
                m |= flag_masks[fl][c]
        return m

    for size in range(0, maxcols + 1):
        for subset in itertools.combinations(range(maxcols), size):
            cov = covered(subset)
            if nrows - bin(cov).count("1") <= patah:
                return list(subset)
    return list(range(maxcols))


def evaluate(results, market, fcol, terms, ops, sf="", baris=15, patah=0):
    """Hitung AI + lemah + kode WLA secara lokal dari daftar result.
    results: list result tertua->terbaru (harus cukup panjang untuk lag)."""
    fcol = normalize_target(fcol)
    is_shio = fcol in ("s", "sd", "st")
    maxcols = 12 if is_shio else 10
    window = results[-(baris + 1):]
    # digit awal roda untuk tiap baris window (lag diambil dari results penuh)
    base_idx = len(results) - len(window)
    starts = formula_starts(results, terms, ops, sf)[base_idx:]
    # hit per baris: kolom mana yang menutupi baris itu (per flag)
    nrows = len(window) - 1  # baris terakhir tak punya 'next', tak dihitung
    qtys = [quantities(r) for r in window]
    flag_masks = {fl: [0] * maxcols for fl in
                  ("A", "C", "K", "E", "J", "Jt", "Jd", "SH", "SHt", "SHd")}
    hit_col_single = []
    for i in range(nrows):
        w = wheel(starts[i], is_shio)
        nxt = qtys[i + 1]
        for c, v in enumerate(w):
            for fl in flag_masks:
                if v == nxt[fl]:
                    flag_masks[fl][c] |= (1 << i)
        if fcol in SINGLE_FLAG:
            fl = SINGLE_FLAG[fcol]
            hit_col_single.append(w.index(nxt[fl]))
    if fcol in SINGLE_FLAG:
        active = min_cover_single(hit_col_single, patah, maxcols)
    else:
        active = min_cover_generic(flag_masks, fcol, patah, maxcols, nrows)
    last_w = wheel(starts[-1], is_shio)
    kf = [last_w[c] for c in active]
    possible = list(range(1, 13)) if is_shio else [1, 2, 3, 4, 5, 6, 7, 8, 9, 0]
    missing = [n for n in possible if n not in kf]

    def fmt(vals):
        return [str(v).zfill(2) if is_shio else str(v) for v in vals]

    if fcol == "ke":
        label, vals = "ke lemah", fmt(missing)
    elif fcol in ("ai", "cb", "bbfs2d", "bbfs3d", "bbfs4d") or is_shio:
        label, vals = fcol.upper(), fmt(sorted(kf))
    else:
        label, vals = "Lemah " + fcol.upper(), fmt(missing)
    # 'ai' selalu = himpunan cover (kf), 'lemah' selalu = komplemennya,
    # terlepas dari label tampilan ringkasannya.
    # kode WLA
    v = [decode_acc_token(t[0] + str(t[1]) + (t[2] or "")) for t in terms]
    state = {"market": market, "limit": baris, "patah": patah, "fCol": fcol,
             "k1": v[0]["k"] if len(v) > 0 else -1,
             "m1": v[0]["m"] if len(v) > 0 else 1,
             "s1": v[0]["s"] if len(v) > 0 else "off",
             "op1": ops[0] if len(ops) > 0 else "+",
             "k2": v[1]["k"] if len(v) > 1 else -1,
             "m2": v[1]["m"] if len(v) > 1 else 1,
             "s2": v[1]["s"] if len(v) > 1 else "off",
             "op2": ops[1] if len(ops) > 1 else "+",
             "k3": v[2]["k"] if len(v) > 2 else -1,
             "m3": v[2]["m"] if len(v) > 2 else 1,
             "s3": v[2]["s"] if len(v) > 2 else "off",
             "sf": sf or "off", "days": [], "targetD": len(active),
             "manualHidden": [i for i in range(maxcols) if i not in set(active)]}
    return {"active": active, "ai_label": label, "ai": fmt(sorted(kf)),
            "lemah": fmt(missing), "kode": wla_encode(state),
            "window": window}


def terms_from_keys(keys, ops=None):
    """keys: ['A1', 'C1ml', ...] -> terms + ops."""
    terms = []
    for k in keys:
        d = decode_acc_token(k)
        base = None
        for b in sorted({"A": 0, "C": 1, "K": 2, "E": 3, "J": 4, "Jt": 5,
                         "Jd": 6, "Js": 7, "J3D": 8, "J4D": 9, "J5D": 10},
                        key=len, reverse=True):
            if k.upper().startswith(b.upper()):
                base = b
                break
        terms.append((base, d["m"], d["s"]))
    return terms, (ops or ["+"] * (len(keys) - 1))


def main():
    ap = argparse.ArgumentParser(description="Mesin lokal Rumus Harian ANGKANET.")
    ap.add_argument("--market", default="mce")
    ap.add_argument("--baris", type=int, default=15)
    ap.add_argument("--patah", type=int, default=0)
    ap.add_argument("--validasi", action="store_true")
    ap.add_argument("--sweep1", default="", help="sweep key tunggal varian ini")
    ap.add_argument("--sweep2", default="", help="sweep kombinasi 2 key varian ini")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--file", default="",
                    help="pakai result dari file ini (satu angka 4 digit per baris), bukan dari API")
    args = ap.parse_args()

    market = MARKETS.get(args.market.lower(), args.market.lower())
    results = (read_results_file(args.file) if args.file
               else fetch_results(market, limit=40))
    print("data: %d result, window %s..%s" % (len(results), results[-16], results[-1]),
          file=sys.stderr)

    if args.validasi:
        from lemah import check
        cases = [
            ("s", ["A1"], [], ""), ("s", ["A1ml"], [], ""),
            ("s", ["A1ix"], [], ""), ("s", ["A1ty"], [], ""),
            ("s", ["A2"], [], ""), ("s", ["K1"], [], ""),
            ("s", ["J4D2"], [], ""), ("s", ["A1", "C1"], ["+"], ""),
            ("s", ["A1", "C1"], ["-"], ""), ("s", ["A1m5"], [], ""),
            ("s", ["A1"], [], "ml"), ("ai", ["A1"], [], ""),
            ("a", ["A1"], [], ""), ("ke", ["A1"], [], ""),
            ("j", ["A1"], [], ""), ("s", ["A1", "C1", "K1"], ["+", "-"], ""),
        ]
        ok = 0
        for fcol, keys, ops, sf in cases:
            terms, o = terms_from_keys(keys, ops)
            loc = evaluate(results, market, fcol, terms, o, sf, args.baris, args.patah)
            api = check(market, fcol, keys[0] if len(keys) > 0 else "",
                        keys[1] if len(keys) > 1 else "",
                        keys[2] if len(keys) > 2 else "",
                        ops[0] if len(ops) > 0 else "+",
                        ops[1] if len(ops) > 1 else "+",
                        sf, args.baris, args.patah)
            match = (loc["active"] == [ord(c) - 65 for c in api["kolom_aktif"]]
                     and loc["lemah"] == api["lemah"])
            ok += match
            print("%-4s %-16s %-4s lokal lemah %-22s | API lemah %-22s %s"
                  % (fcol, "+".join(keys) + ((" ." + sf) if sf else ""), sf or "-",
                     ",".join(loc["lemah"]), ",".join(api["lemah"]),
                     "COCOK" if match else "** BEDA **"))
        print("validasi: %d/%d cocok" % (ok, len(cases)))
        return

    if args.sweep1 or args.sweep2:
        fcol = normalize_target(VARIANTS.get(args.sweep1 or args.sweep2,
                                             args.sweep1 or args.sweep2))
        combos = []
        if args.sweep1:
            keys = ["%s%d" % (b, lag) for b in BASES for lag in range(1, 10)]
            keys += ["A1" + m for m in MISTIK_KEYS]
            combos = [(k,) for k in keys]
        else:
            keys = ["%s%d" % (b, lag) for b in BASES for lag in range(1, 10)]
            combos = [(k1, op, k2) for k1 in keys for op in ("+", "-") for k2 in keys]
        out = []
        for combo in combos:
            if len(combo) == 1:
                ks, ops = [combo[0]], []
            else:
                ks, ops = [combo[0], combo[2]], [combo[1]]
            terms, o = terms_from_keys(ks, ops)
            r = evaluate(results, market, fcol, terms, o, "", args.baris, args.patah)
            out.append({"rumus": " ".join(ks) if len(ks) == 1 else
                        "%s %s %s" % (ks[0], ops[0], ks[1]),
                        "lemah_n": len(r["lemah"]), "lemah": r["lemah"],
                        "ai_n": len(r["ai"])})
        out.sort(key=lambda x: (-x["lemah_n"], x["rumus"]))
        if args.json:
            print(json.dumps(out, ensure_ascii=False))
            return
        print("sweep %s %s | %d kombinasi | %d baris | Patah %d"
              % (MARKET_NAMES.get(market, market),
                 VARIANT_LABELS.get(fcol, fcol), len(out), args.baris, args.patah))
        for r in out[:15]:
            print("  %-14s lemah %2d: %-30s (AI %d)"
                  % (r["rumus"], r["lemah_n"], ", ".join(r["lemah"]), r["ai_n"]))
        print("  lemah terbanyak: %d | rata-rata lemah: %.2f | lemah 0: %d"
              % (out[0]["lemah_n"], sum(r["lemah_n"] for r in out) / len(out),
                 sum(1 for r in out if r["lemah_n"] == 0)))
        return


if __name__ == "__main__":
    main()
