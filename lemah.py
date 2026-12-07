#!/usr/bin/env python3
"""Cek 'lemah' Rumus Harian ANGKANET tanpa buka browser.

Memakai API yang sama dengan yang dipakai halaman rumus-lengkap
(POST /api/tools/filter-formula), lalu menghitung AI + lemah persis
seperti logika di halaman itu:
  - activeCols = Set Cover minimum server (boleh `patah` baris tak ter-cover)
  - AI  = nilai kolom-kolom cover pada baris terakhir (terbaru), terurut
  - lemah = nilai yang TIDAK ada di AI (untuk varian ke / tunggal,
    ringkasannya memang tertulis 'lemah'; untuk shio/ai, lemah = nilai
    di kolom pink pada baris terakhir)

Pemakaian:
  python3 lemah.py                                   # Macau 00, shio, A1, 15 baris
  python3 lemah.py --variant as --market mce         # as lemah Macau 00
  python3 lemah.py --variant jumlah-depan --baris 30
  python3 lemah.py --all                             # semua varian sekaligus (Macau 00)
  python3 lemah.py --market sgp --variant ai --key1 A1ml
  python3 lemah.py --json                            # keluaran JSON

Rumus key ditulis seperti di alat: A1, C2, K1ml, J1, Jt2, Jd1, Js1,
J3D1, J4D1, J5D1, dst. Mistk: ml ix mb ty m0 m1 m3 m5 m7 m8 m9.
Selector ke-9 (--sf) adalah Set: mistik tambahan pada digit akhir.
"""
import argparse
import json
import subprocess
import sys

API = "https://angkanet38.com/api/tools/filter-formula"
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

MARKETS = {
    "macau-00": "mce", "macau-13": "mca", "macau-16": "mcb",
    "macau-19": "mcc", "macau-22": "mcd", "macau-23": "mcf",
    "singapore": "sgp", "hongkong": "hkg", "hongkong-pools": "hkg",
    "sydney": "syd", "sydneypools": "syd", "taiwan": "twn",
    "hongkong-lotto": "hklt", "sydney-lotto": "sdlt",
}
MARKET_NAMES = {
    "mce": "Toto Macau 00", "mca": "Toto Macau 13", "mcb": "Toto Macau 16",
    "mcc": "Toto Macau 19", "mcd": "Toto Macau 22", "mcf": "Toto Macau 23",
    "sgp": "Singapore", "hkg": "Hongkong Pools", "syd": "Sydneypools",
    "twn": "Taiwan", "hklt": "Hongkong Lotto", "sdlt": "Sydney Lotto",
}

VARIANTS = {
    "shio": "s", "shio-tengah": "st", "shio-depan": "sd",
    "ai": "ai", "ai-2d-belakang": "ai", "ai-2d-tengah": "ait",
    "ai-2d-depan": "aid", "ai-3d": "ai3d",
    "cb": "cb", "colok-bebas": "cb",
    "bbfs-2d": "bbfs2d", "bbfs-3d": "bbfs3d", "bbfs-4d": "bbfs4d",
    "as": "a", "cop": "c", "kepala": "k", "ekor": "e",
    "ke": "ke", "kepala-ekor": "ke",
    "jumlah-2d": "j", "jumlah-2d-belakang": "j",
    "jumlah-tengah": "jt", "jumlah-depan": "jd",
}
VARIANT_LABELS = {
    "s": "shio", "st": "shio tengah", "sd": "shio depan",
    "ai": "ai 2d belakang", "ait": "ai 2d tengah", "aid": "ai 2d depan",
    "ai3d": "ai 3d", "cb": "colok bebas",
    "bbfs2d": "bbfs 2d", "bbfs3d": "bbfs 3d", "bbfs4d": "bbfs 4d",
    "a": "as", "c": "cop", "k": "kepala", "e": "ekor",
    "ke": "kepala ekor", "j": "jumlah 2d", "jt": "jumlah tengah",
    "jd": "jumlah depan",
}

FORMULA_KEYS = {"A": 0, "C": 1, "K": 2, "E": 3, "J": 4, "Jt": 5,
                "Jd": 6, "Js": 7, "J3D": 8, "J4D": 9, "J5D": 10}
MISTIK_KEYS = ["ml", "ix", "mb", "ty", "m0", "m1", "m3", "m5", "m7", "m8", "m9"]
DAYS = {"Minggu": "0", "Senin": "1", "Selasa": "2", "Rabu": "3",
        "Kamis": "4", "Jumat": "5", "Sabtu": "6"}

ALL_VARIANTS = ["s", "a", "c", "k", "e", "ke", "j", "jt", "jd"]


def decode_acc_token(val):
    """'A1' -> (k=0, m=1, s='off'); 'A1ml' -> (0, 1, 'ml'); '' -> (-1, 1, 'off')."""
    if not val:
        return {"k": -1, "m": 1, "s": "off"}
    up = val.upper()
    for base in sorted(FORMULA_KEYS, key=len, reverse=True):
        if up.startswith(base.upper()):
            rem = val[len(base):]
            import re
            mm = re.match(r"^(\d+)(.*)$", rem)
            if not mm:
                return {"k": -1, "m": 1, "s": "off"}
            return {"k": FORMULA_KEYS[base], "m": int(mm.group(1)) or 1,
                    "s": mm.group(2).lower() if mm.group(2) else "off"}
    return {"k": -1, "m": 1, "s": "off"}


def normalize_target(raw):
    f = str(raw or "").lower()
    if f == "ac":
        return "aid"
    if f == "ck":
        return "ait"
    return f or "ai"


def wla_encode(cfg):
    """Replika WlaURLCoder.encode dari halaman."""
    col_map = {v: k.upper() for k, v in FORMULA_KEYS.items()}
    fcol = (cfg["fCol"] or "ai").lower()
    market = (cfg["market"] or "sgp").upper()

    def build(k, m, s):
        if k in (None, -1, "-1", ""):
            return ""
        c = col_map.get(k)
        if not c:
            return ""
        ms = s.lower() if s and s != "off" else ""
        return c + str(m or 1) + ms

    formula = build(cfg["k1"], cfg["m1"], cfg["s1"])
    p2 = build(cfg["k2"], cfg["m2"], cfg["s2"])
    p3 = build(cfg["k3"], cfg["m3"], cfg["s3"])
    if p2:
        formula += (cfg.get("op1") or "-") + p2
    if p3:
        formula += (cfg.get("op2") or "+") + p3
    formula = formula.lstrip("-+")
    if cfg.get("sf") and cfg["sf"] != "off":
        formula += "." + cfg["sf"].lower()
    days_str = ""
    if cfg.get("days"):
        nums = sorted(DAYS[d] for d in cfg["days"] if d in DAYS)
        if nums:
            days_str = "-H" + "".join(nums)
    settings = ("L%d-P%d-D%d%s" % (cfg.get("limit") or 10, cfg.get("patah") or 0,
                                   cfg.get("targetD") or 0, days_str))
    is_shio = fcol in ("s", "sd", "st")
    max_cols = 12 if is_shio else 10
    hidden = set(cfg.get("manualHidden") or [])
    col_str = "".join(chr(65 + i) for i in range(max_cols) if i not in hidden)
    return "#%s_%s_%s_%s_%s" % (market, fcol, formula, settings, col_str)


def call_api(state):
    out = subprocess.run(
        ["curl", "-sS", "-m", "60", "-X", "POST", API,
         "-H", "Content-Type: application/json",
         "-H", "Accept: application/json",
         "-H", "Referer: https://angkanet38.com/rumus-lengkap/",
         "-H", "User-Agent: " + UA,
         "--data", json.dumps(state)],
        capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError("curl gagal: " + out.stderr.strip())
    data = json.loads(out.stdout)
    if "rows" not in data:
        raise RuntimeError("API error: " + json.dumps(data)[:300])
    return data


def check(market, variant, key1="A1", key2="", key3="",
          op1="+", op2="+", sf="", baris=15, patah=0, day=""):
    fcol = normalize_target(VARIANTS.get(variant, variant))
    v1, v2, v3 = (decode_acc_token(key1), decode_acc_token(key2),
                  decode_acc_token(key3))
    state = {
        "market": market, "limit": max(1, min(200, baris)), "patah": patah,
        "fCol": fcol,
        "k1": v1["k"], "m1": v1["m"], "s1": v1["s"], "op1": op1 or "+",
        "k2": v2["k"], "m2": v2["m"], "s2": v2["s"], "op2": op2 or "+",
        "k3": v3["k"], "m3": v3["m"], "s3": v3["s"],
        "sf": sf or "off", "days": [day] if day else [], "targetD": 0,
    }
    data = call_api(state)
    rows = data["rows"]
    active = sorted(data.get("activeCols") or [])
    is_shio = fcol in ("s", "sd", "st")
    max_cols = 12 if is_shio else 10
    last = rows[-1]
    kf = [last["seq"][ci]["v"] for ci in active
          if ci < len(last["seq"]) and last["seq"][ci] is not None]
    possible = list(range(1, 13)) if is_shio else [1, 2, 3, 4, 5, 6, 7, 8, 9, 0]
    missing = [n for n in possible if n not in kf]

    def fmt(vals):
        if is_shio:
            return [str(v).zfill(2) for v in vals]
        return [str(v) for v in vals]

    if fcol == "ke":
        label, vals = "ke lemah", fmt(missing)
    elif fcol in ("ai", "cb", "bbfs2d", "bbfs3d", "bbfs4d") or is_shio:
        label, vals = fcol.upper(), fmt(sorted(kf))
    else:
        label, vals = "Lemah " + fcol.upper(), fmt(missing)
    lemah = fmt(missing)
    code = wla_encode(dict(state, targetD=len(active),
                           manualHidden=[i for i in range(max_cols)
                                         if i not in set(active)]))
    return {
        "pasaran": MARKET_NAMES.get(market, market),
        "market": market,
        "varian": VARIANT_LABELS.get(fcol, fcol),
        "fCol": fcol,
        "rumus": (key1 or "-") + ((" " + op1 + " " + key2) if key2 else "")
                 + ((" " + op2 + " " + key3) if key3 else "")
                 + ((" ." + sf) if sf else ""),
        "baris": len(rows),
        "result_tertua": rows[0]["res"],
        "result_terbaru": rows[-1]["res"],
        "patah": patah,
        "kolom_aktif": "".join(chr(65 + i) for i in active),
        "kolom_pink": "".join(chr(65 + i) for i in range(max_cols)
                              if i not in set(active)),
        "ai_label": label,
        "ai": vals,
        "lemah": lemah,
        "kode_wla": code,
    }


def check_local(results, market, variant, key1="A1", key2="", key3="",
                op1="+", op2="+", sf="", baris=15, patah=0):
    """Seperti check(), tapi dari daftar result lokal (bukan API).
    Dipakai saat user memberi data result sendiri lewat --file.
    (Import engine dilakukan di dalam fungsi supaya tidak circular
    import, karena engine.py mengimpor dari lemah.py.)"""
    from engine import evaluate, terms_from_keys
    fcol = normalize_target(VARIANTS.get(variant, variant))
    keys = [k for k in (key1, key2, key3) if k]
    ops = [op1, op2][:max(0, len(keys) - 1)]
    terms, o = terms_from_keys(keys, ops)
    r = evaluate(results, market, fcol, terms, o, sf or "", baris, patah)
    is_shio = fcol in ("s", "sd", "st")
    max_cols = 12 if is_shio else 10
    active = r["active"]
    return {
        "pasaran": MARKET_NAMES.get(market, market),
        "market": market,
        "varian": VARIANT_LABELS.get(fcol, fcol),
        "fCol": fcol,
        "rumus": (key1 or "-") + ((" " + op1 + " " + key2) if key2 else "")
                 + ((" " + op2 + " " + key3) if key3 else "")
                 + ((" ." + sf) if sf else ""),
        "baris": len(r["window"]),
        "result_tertua": r["window"][0],
        "result_terbaru": r["window"][-1],
        "patah": patah,
        "kolom_aktif": "".join(chr(65 + i) for i in active),
        "kolom_pink": "".join(chr(65 + i) for i in range(max_cols)
                              if i not in set(active)),
        "ai_label": r["ai_label"],
        "ai": r["ai"],
        "lemah": r["lemah"],
        "kode_wla": r["kode"],
    }


def sweep_local(results, market, variant, baris=15, patah=0,
                include_mistik=False):
    """Seperti sweep(), tapi dari daftar result lokal."""
    bases = ["A", "C", "K", "E", "J", "Js", "J4D", "J3D", "Jt", "Jd"]
    keys = ["%s%d" % (b, lag) for b in bases for lag in range(1, 10)]
    if include_mistik:
        keys += ["A1" + m for m in MISTIK_KEYS]
    out = []
    for key in keys:
        r = check_local(results, market, variant, key, "", "", "+", "+",
                        "", baris, patah)
        out.append({"key": key, "lemah_n": len(r["lemah"]),
                    "lemah": r["lemah"], "ai_n": len(r["ai"]),
                    "kode": r["kode_wla"]})
    out.sort(key=lambda x: (-x["lemah_n"], x["key"]))
    return out


def droot(n):
    n = abs(int(n))
    while n > 9:
        n = sum(int(d) for d in str(n))
    return n


def hitung_sisa_4d(as_lemah, cop_lemah, kep_lemah, ek_lemah,
                   j_lemah=(), jt_lemah=(), jd_lemah=()):
    """Berapa kombinasi 4D (0000-9999) yang tersisa setelah lemah tiap posisi
    dan lemah jumlah diterapkan. Mengembalikan (sisa, rincian)."""
    A = [d for d in range(10) if d not in as_lemah]
    C = [d for d in range(10) if d not in cop_lemah]
    K = [d for d in range(10) if d not in kep_lemah]
    E = [d for d in range(10) if d not in ek_lemah]
    sisa = 0
    for a in A:
        for c in C:
            if droot(a + c) in jd_lemah:
                continue
            for k in K:
                if droot(c + k) in jt_lemah:
                    continue
                for e in E:
                    if droot(k + e) in j_lemah:
                        continue
                    sisa += 1
    return sisa, {"As": len(A), "Cop": len(C), "Kepala": len(K), "Ekor": len(E)}


def sweep(market, variant, baris=15, patah=0, include_mistik=False):
    """Coba semua key tunggal (10 basis x lag 1-9) untuk satu varian,
    urutkan berdasarkan jumlah lemah terbanyak (= pemangkasan terkuat)."""
    import time
    bases = ["A", "C", "K", "E", "J", "Js", "J4D", "J3D", "Jt", "Jd"]
    keys = ["%s%d" % (b, lag) for b in bases for lag in range(1, 10)]
    if include_mistik:
        keys += ["A1" + m for m in MISTIK_KEYS]
    out = []
    for key in keys:
        try:
            r = check(market, variant, key, "", "", "+", "+", "", baris, patah, "")
            out.append({"key": key, "lemah_n": len(r["lemah"]),
                        "lemah": r["lemah"], "ai_n": len(r["ai"]),
                        "kode": r["kode_wla"]})
        except Exception as e:
            out.append({"key": key, "lemah_n": -1, "lemah": [],
                        "ai_n": -1, "kode": "ERROR: %s" % e})
        time.sleep(0.15)
    out.sort(key=lambda x: (-x["lemah_n"], x["key"]))
    return out


def main():
    ap = argparse.ArgumentParser(description="Cek lemah Rumus Harian ANGKANET (tanpa browser).")
    ap.add_argument("--market", default="mce", help="pid pasaran atau nama (macau-00, sgp, ...)")
    ap.add_argument("--variant", default="shio", help="varian: shio/as/cop/kepala/ekor/ke/jumlah-2d/jumlah-tengah/jumlah-depan/ai/dll")
    ap.add_argument("--key1", default="A1")
    ap.add_argument("--key2", default="")
    ap.add_argument("--key3", default="")
    ap.add_argument("--op1", default="+")
    ap.add_argument("--op2", default="+")
    ap.add_argument("--sf", default="", help="Set (mistik tambahan pada digit akhir)")
    ap.add_argument("--baris", type=int, default=15)
    ap.add_argument("--patah", type=int, default=0)
    ap.add_argument("--day", default="", help="Senin..Minggu, kosong = Harian")
    ap.add_argument("--all", action="store_true", help="cek semua varian tunggal + shio")
    ap.add_argument("--sweep", default="", help="sweep semua key tunggal untuk varian ini (cth: shio)")
    ap.add_argument("--sweep-mistik", action="store_true", help="ikut sertakan A1 + semua mistik dalam sweep")
    ap.add_argument("--sisa-4d", action="store_true",
                    help="hitung sisa kombinasi 4D dari lemah A1 (semua varian)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--file", default="",
                    help="pakai result dari file ini (satu angka 4 digit per baris), bukan dari API")
    args = ap.parse_args()

    market = MARKETS.get(args.market.lower(), args.market.lower())
    results_file = None
    if args.file:
        from engine import read_results_file
        results_file = read_results_file(args.file)

    def cek(v):
        if results_file is not None:
            return check_local(results_file, market, v, args.key1,
                               args.key2, args.key3, args.op1, args.op2,
                               args.sf, args.baris, args.patah)
        return check(market, v, args.key1, args.key2, args.key3,
                     args.op1, args.op2, args.sf, args.baris,
                     args.patah, args.day)

    if args.sisa_4d:
        res = {}
        for v in ["a", "c", "k", "e", "j", "jt", "jd"]:
            res[v] = cek(v)
        sisa_pos, rincian = hitung_sisa_4d(
            set(map(int, res["a"]["lemah"])), set(map(int, res["c"]["lemah"])),
            set(map(int, res["k"]["lemah"])), set(map(int, res["e"]["lemah"])))
        sisa_all, _ = hitung_sisa_4d(
            set(map(int, res["a"]["lemah"])), set(map(int, res["c"]["lemah"])),
            set(map(int, res["k"]["lemah"])), set(map(int, res["e"]["lemah"])),
            set(map(int, res["j"]["lemah"])), set(map(int, res["jt"]["lemah"])),
            set(map(int, res["jd"]["lemah"])))
        if args.json:
            print(json.dumps({"lemah": {k: v["lemah"] for k, v in res.items()},
                              "sisa_posisi_saja": sisa_pos, "sisa_dengan_jumlah": sisa_all,
                              "rincian": rincian}, ensure_ascii=False))
            return
        print("lemah posisi (rumus %s, %d baris, Patah %d):" % (args.key1, args.baris, args.patah))
        for v in ["a", "c", "k", "e", "j", "jt", "jd"]:
            print("  %-14s lemah: %s" % (res[v]["varian"], ", ".join(res[v]["lemah"]) or "-"))
        print("10.000 kombinasi 4D -> %d setelah lemah posisi (As %d x Cop %d x Kepala %d x Ekor %d)"
              % (sisa_pos, rincian["As"], rincian["Cop"], rincian["Kepala"], rincian["Ekor"]))
        print("                 -> %d setelah ditambah lemah jumlah (2d/tengah/depan)" % sisa_all)
        return
    if args.sweep:
        if results_file is not None:
            rows = sweep_local(results_file, market, args.sweep, args.baris,
                               args.patah, args.sweep_mistik)
        else:
            rows = sweep(market, args.sweep, args.baris, args.patah, args.sweep_mistik)
        if args.json:
            print(json.dumps(rows, indent=2, ensure_ascii=False))
            return
        print("Sweep %s | %s | %d baris | Patah %d | diurutkan lemah terbanyak:"
              % (MARKET_NAMES.get(market, market),
                 VARIANT_LABELS.get(normalize_target(VARIANTS.get(args.sweep, args.sweep)),
                                    args.sweep), args.baris, args.patah))
        for r in rows[:15]:
            print("  %-6s lemah %2d: %-28s (AI %d)  %s"
                  % (r["key"], r["lemah_n"], ", ".join(r["lemah"]) or "-", r["ai_n"], r["kode"]))
        print("  ... (total %d kombinasi key, %d di antaranya lemah 0)"
              % (len(rows), sum(1 for r in rows if r["lemah_n"] == 0)))
        return
    variants = ALL_VARIANTS if args.all else [args.variant]
    results = []
    for v in variants:
        try:
            results.append(cek(v))
        except Exception as e:
            print("Gagal varian %s: %s" % (v, e), file=sys.stderr)
    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return
    for r in results:
        print("%s | %s | rumus %s | %d baris (%s..%s) | Patah %d"
              % (r["pasaran"], r["varian"], r["rumus"], r["baris"],
                 r["result_tertua"], r["result_terbaru"], r["patah"]))
        print("  %s : %s" % (r["ai_label"], ".".join(r["ai"])))
        print("  lemah : %s   (kolom pink: %s)"
              % (", ".join(r["lemah"]) if r["lemah"] else "-", r["kolom_pink"]))
        print("  %s" % r["kode_wla"])


if __name__ == "__main__":
    main()
