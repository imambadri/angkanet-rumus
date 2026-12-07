# ANGKANET Rumus — Alat Analisis Rumus Harian (Lokal)

Alat analisis untuk **Rumus Harian** di [angkanet38.com/rumus-lengkap](https://angkanet38.com/rumus-lengkap/).
Semua perhitungan dilakukan dari data pengeluaran (result) yang sudah
diambil — tidak perlu membuka browser berulang kali.

> **Baca dulu, ini penting.** Setelah menguji 17.280 rumus dengan
> backtest train/test dan membandingkannya di 3 pasaran, kesimpulannya:
> **tidak ada rumus yang punya keunggulan andal.** Rumus "terbaik" di
> data latihan selalu runtuh di data ujian (korelasi ≈ 0). Setiap
> pasaran punya juara sendiri-sendiri, tapi juara itu pun runtuh di
> ujiannya sendiri. **Lemah di sini adalah alat pemangkas, bukan
> peramal** — ia memangkas 10.000 kombinasi 4D menjadi ~2.000 supaya
> keputusan lebih cepat dan murah, bukan supaya menang. Jangan membayar
> lebih untuk rumus yang diklaim "terbaik". Atur modal; itulah satu-satunya
> bagian yang benar-benar bisa dikendalikan.

## Cara kerja alat aslinya (yang sudah diverifikasi)

* 9 selector rumus = **62,5 miliar** kombinasi per pasaran/varian/baris/patah.
  Brute force lewat API butuh ~2.000 tahun — makanya ada mesin lokal di sini.
* Roda angka: digit rumus (key → mistik → gabung akar digital → Set) lalu
  roda 0–9 (atau shio 01–12, 0 → 12).
* `activeCols` (kolom pink / AI) = **Set Cover minimum**: set kolom
  terkecil yang "menutupi" semua baris, dengan `patah` baris boleh tidak
  ter-cover. Seri dipilih set yang hurufnya paling kecil.
* `lemah` = nilai yang tidak ada di AI (untuk varian tunggal/ke, ringkasan
  memang tertulis "lemah"; untuk shio/ai, lemah = nilai di kolom pink
  pada baris terakhir).
* Mistik: `ml` (lama), `ix` (indeks, +5), `mb` (baru), `ty` (tesson),
  `m0`, `m1`, `m3`, `m5`, `m7`, `m8`, `m9` — semua peta sudah
  diverifikasi terhadap API.
* Key turunan: `J` = akar digital (Kepala+Ekor), `Jt` = (Cop+Kepala),
  `Jd` = (As+Cop), `J3D` = (Cop+Kepala+Ekor), `J4D` = (As+Cop+Kepala+Ekor),
  `Js` = akar digital |Ekor−Kepala|. Lag: `A1` = result terbaru,
  `A2` = satu result sebelumnya, dst. Selector ke-9 (`sf`/Set) = mistik
  akhir pada digit rumus.
* Shio: `(n == 0 ? 100 : n) % 12`, 0 → 12. Jadi `00` → shio 04.

## File

| File | Fungsi |
|---|---|
| `lemah.py` | Cek lemah cepat lewat API langsung (~1 detik/varian). `--all`, `--sweep`, `--sisa-4d`. |
| `engine.py` | Mesin lokal: ambil data sekali, hitung rumus apa pun secara lokal. `--validasi`, `--sweep1`, `--sweep2`. |
| `backtest.py` | Backtest satu rumus: hit rate lemah vs peluang acak, + streak dingin. |
| `sweep_backtest.py` | Sweep 17.280 rumus dengan split train/test. |
| `consensus.py` | Konsensus: gabungkan 3 varian shio, 3 varian jumlah, 12 rumus untuk as/cop/kepala/ekor; ambil 1–2 kandidat terkuat. |
| `cross_market.py` | Bandingkan ranking rumus antar pasaran. |
| `data/contoh-mce-200.txt` | Contoh 200 result Toto Macau 00 untuk mencoba alat tanpa API. |

Semua skrip Python 3 stdlib saja (plus `curl` untuk panggilan API di
`lemah.py`/`engine.py`). Tanpa API key, tanpa login.

## Pemakaian cepat

```bash
# cek lemah shio Macau 00 (default: A1, Baris 15, Patah 0)
python3 lemah.py

# semua varian sekaligus
python3 lemah.py --all

# sisa kombinasi 4D setelah pemangkasan lemah
python3 lemah.py --sisa-4d

# sweep semua key tunggal untuk shio (lokal, ~1 detik)
python3 engine.py --sweep1 shio

# sweep semua kombinasi 2 key untuk shio (lokal, ~16 detik)
python3 engine.py --sweep2 shio

# backtest satu rumus
python3 backtest.py --key A1 --variant shio

# sweep backtest 17.280 rumus (train/test)
python3 sweep_backtest.py --market mce --limit 200

# konsensus: 1-2 kandidat terkuat + backtest konsensus
python3 consensus.py --market mce --limit 200
```

## Memasukkan result sendiri (--file)

Secara default semua skrip mengambil result terbaru langsung dari API
ANGKANET, jadi tidak perlu input apa pun. Kalau kamu punya data result
sendiri (mis. 100–150 result yang kamu kumpulkan), simpan dalam file
teks — satu angka 4 digit per baris, urutan tertua → terbaru — lalu
tambahkan `--file namafile.txt` ke perintah apa pun:

```bash
# buat file result (satu angka per baris) — di Termux pakai nano:
nano resultsaya.txt

# cek lemah dari file sendiri (bukan dari API)
python3 lemah.py --file resultsaya.txt
python3 lemah.py --file resultsaya.txt --all
python3 lemah.py --file resultsaya.txt --sisa-4d

# sweep / backtest / konsensus dari file sendiri
python3 engine.py --file resultsaya.txt --sweep1 shio
python3 sweep_backtest.py --file resultsaya.txt
python3 consensus.py --file resultsaya.txt
python3 backtest.py --file resultsaya.txt
```

Contoh file: `data/contoh-mce-200.txt` (200 result Toto Macau 00).
Minimal 24 result untuk Baris 15 (16 baris window + lag s/d 9);
untuk backtest yang bermakna, pakai 100 result atau lebih.

Di web (tanpa terminal), mesin "Mesin Rumus ANGKANET" punya form
tempel result — cara yang sama, tanpa file.

* Shio lemah hit 22,7% vs peluang acak 25,9% — tidak ada keunggulan.
* Sweep 17.280 rumus: terbaik di train (E3+E5, ratio 0,59) jadi 0,98 di
  test; korelasi train-test −0,02 (nol); median ratio train dan test
  tepat 1,00 (acak).
* Antar pasaran (Macau 00 vs Singapore vs Macau 19): korelasi ratio
  ~0,000. Rumus yang bagus di satu pasaran tidak ada hubungannya dengan
  bagus di pasaran lain. Tiap pasaran punya juara sendiri, tapi juara
  itu juga runtuh di ujiannya sendiri.
* Konsensus (gabung 3 varian shio/jumlah + 12 rumus per posisi):
  hit rate tetap datar di sekitar peluang acak di semua level skor.

## Lisensi

MIT. Alat ini untuk analisis dan pembelajaran. Tidak ada jaminan
apa pun terhadap hasil undian.
