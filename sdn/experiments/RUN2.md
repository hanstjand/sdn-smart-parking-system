# Instruksi Run 2: Eksperimen Evaluasi SDN

Instruksi untuk agent AI di mesin Ubuntu: jalankan ulang eksperimen evaluasi SDN proyek "SDN-Enabled Cloud-Based Smart Parking System". Ini **run 2**. Balas pengguna dalam Bahasa Indonesia; istilah teknis boleh tetap bahasa Inggris.

## Konteks

- Repo: `~/sdn-smart-parking-system`, branch `sdn-evaluation` (https://github.com/hanstjand/sdn-smart-parking-system).
- Run 1 sudah selesai dan tersimpan di `sdn/experiments/results/20261209-004059/`. **Jangan ubah atau hapus folder itu.**
- Run 1 menunjukkan dua masalah prosedur, dan `run_eval.py` sudah diperbaiki (commit `589e73d`):
  - Sebelum setiap run, skrip menunggu ke-16 core link stabil di ONOS. Router yang start saat ada link hilang akan di-restart.
  - `--settle` naik dari 15 ke 25 detik.
  - `runs.jsonl` sekarang juga mencatat `react_s` (waktu reaksi router terhadap congestion) dan `link_flaps` (link yang dicabut ONOS tanpa ada yang memutusnya).
- Sistem yang diuji (topologi, router, parameter routing) tidak berubah.
- Sebelum mulai, baca juga `sdn/experiments/PLAN.md`, terutama bagian 1 (Riwayat run), 5 (Menjalankan), dan 6 (Tanda hasilnya wajar, termasuk penjelasan `link_flaps`).

## Langkah

1. Pastikan branch `sdn-evaluation` sudah ter-pull dan commit `589e73d` ada di history: `git log --oneline | grep 589e73d`.
2. Pastikan container ONOS `onos-parking` berjalan dan topologi Mininet aktif di sesi tmux `topo` dengan setting default. Kalau belum aktif:
   ```bash
   sudo mn -c && tmux new -d -s topo 'cd ~/sdn-smart-parking-system/sdn && sudo python3 parking_topo.py'
   ```
   Lalu cek bahwa ONOS melihat 7 switch dan 32 directed link (perintahnya ada di PLAN.md bagian 5).
3. **Smoke test (A).** Dari folder `sdn`:
   ```bash
   sudo python3 experiments/run_eval.py --reps 1 --scenarios normal
   ```
   - RTT kedua mode harus sekitar 4 ms, dan tidak boleh ada traceback.
   - Pesan `router started while ONOS was missing a link; restarting it` boleh muncul, asalkan tidak sampai menyebabkan abort.
4. **Cek cepat (B).**
   ```bash
   sudo python3 experiments/run_eval.py --reps 1
   ```
   Bandingkan hasilnya dengan PLAN.md bagian 6. Perhatikan terutama dua hal di congestion dynamic: `react_s` sekitar 10–15 detik, dan RTT yang mendekati normal.
5. **Eksperimen penuh (C), sekitar 35 menit.** Jalankan di tmux dan simpan log-nya:
   ```bash
   tmux new -d -s eval2 'cd ~/sdn-smart-parking-system/sdn && sudo python3 experiments/run_eval.py 2>&1 | tee /tmp/run_eval_run2.log'
   ```
   Cek progresnya sesekali dari log. Jangan mengetik apa pun ke sesi `topo` selama eksperimen berjalan.
6. Setelah C selesai:
   - Salin `/tmp/run_eval_run2.log` sebagai `run_eval.log` ke dalam folder hasil C (`sdn/experiments/results/<tanggal-jam>/`).
   - Commit **hanya** folder hasil C itu ke branch `sdn-evaluation`, lalu push. Hasil A dan B tidak perlu di-commit.

## Aturan

- Jangan ubah sistem yang sedang diuji: `parking_topo.py`, `sdn_router.py`, `run_router.py`, `onos_rest.py`, `start_unity.py`.
- Jangan ubah parameter eksperimen. Pakai default skrip apa adanya.
- `link_flaps` > 0 di skenario congestion atau saat tes TCP adalah perilaku yang diharapkan: LLDP terbuang saat link jenuh. Itu bukan alasan mengulang run atau mengubah apa pun.
- Kalau `run_eval.py` punya bug, perbaiki seminimal mungkin hanya di file itu dan pertahankan kompatibilitas Python 3.5. Commit perbaikannya terpisah dengan penjelasan, dan beri tahu pengguna.
- Kalau hasil menyimpang dari PLAN.md bagian 6, laporkan apa adanya beserta `router.out` dari run terkait. Tanyakan pengguna sebelum mengulang.
- Jangan pernah mengedit `runs.jsonl` atau file hasil mentah.
- Kalau `sudo` meminta password, minta pengguna menjalankan `sudo -v`.
- Push hanya ke branch `sdn-evaluation`, jangan ke `main`.

## Laporan akhir

Setelah selesai, berikan ke pengguna:

1. Tabel rata-rata (dan min–max) per skenario untuk static vs dynamic, diambil langsung dari `runs.jsonl` run C: `rtt_ms`, `loss_pct`, `tcp_mbps`, `bg_loss_pct`, `react_s`, `recovery_ms`, `detect_ms`, `reroute_ms`, `moves`, `link_flaps`.
2. Berapa kali router di-restart karena ada link hilang. Hitung baris `restarting it` di log.
3. Kejanggalan apa pun dibandingkan PLAN.md bagian 6.
4. Perubahan kode (kalau ada), path folder hasil, dan hash commit yang sudah di-push.
