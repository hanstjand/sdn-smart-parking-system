# Rencana Eksperimen: Evaluasi Performa Desain SDN

Panduan menjalankan eksperimen evaluasi SDN di Ubuntu, dari instalasi sampai hasil siap dimasukkan ke report.

## 1. Tujuan dan cakupan

Eksperimen ini menguji **performa desain SDN kita**: routing **static** (baseline) dibandingkan routing **dynamic** (congestion-aware + failover). Semua pengukuran dilakukan dari host ke host di dalam Mininet, yaitu dari host kamera **h1** ke host server **srv1**.

Unity, Kaggle, dan Firebase **tidak dipakai**. Keputusan tim: jalur dari server ke inference server di cloud adalah persoalan terpisah, bukan bagian dari desain SDN.

Skenario dan metriknya sama dengan slide 14 presentasi.

| Skenario | Yang terjadi |
|---|---|
| **Normal** | Tidak ada trafik tambahan. h1 → srv1 lewat jalur terpendek s1 → s4 |
| **Congestion** | h2 dan h3 (dua kamera Lot 1 lain milik srv1) masing-masing mengirim UDP 6 Mbps ke srv1. Total 12 Mbps masuk ke link s1–s4 yang hanya 10 Mbps |
| **Link failure** | h1 mengirim ping ke srv1 setiap 10 ms. Setelah 3 detik, link s1–s4 diputus, lalu disambung lagi di akhir |

| Metrik | Cara ukur | Skenario |
|---|---|---|
| Latency | RTT `ping` h1 → srv1, 5 ping/detik selama 20 detik | Normal, Congestion |
| Packet loss | Persentase ping tanpa balasan, ditambah loss UDP dua flow background | Normal, Congestion, Link failure |
| Throughput | `iperf` TCP h1 → srv1 selama 15 detik | Normal, Congestion |
| Recovery time | Celah terpanjang antar balasan ping setelah link diputus | Link failure |

Selain itu skrip juga mencatat:
- Kapan router mendeteksi `LINK DOWN` dan kapan rute failover terpasang (diukur dari saat link diputus). Di mode dynamic, router baru menulis `LINK DOWN` ke log setelah failover terpasang, jadi waktu deteksi diambil dari mode static.
- Waktu reaksi router terhadap congestion (`react_s`): detik sejak trafik background mulai sampai router memindahkan flow pertama.
- Berapa kali router memindahkan flow (`moves`).
- Berapa kali ONOS mencabut link yang tidak diputus siapa pun (`link_flaps`). Lihat bagian 6.

**Kenapa background-nya 2 × 6 Mbps, bukan 1 × 12 Mbps:**
- Router hanya memindahkan flow dengan demand ≥ 0,1 Mbps, satu flow per ronde, dan hanya jika rute baru lebih murah.
- Satu flow 12 Mbps tidak muat di detour mana pun (semua core link 10 Mbps), jadi router benar tidak memindahkannya.
- Dengan dua flow 6 Mbps, router seharusnya memindahkan salah satunya ke s1 → s5 → s4 atau s1 → s7 → s4.

**Repetisi:** setiap kombinasi diulang 5 kali, dan mode static dan dynamic dijalankan bergantian. Sebelum setiap run, skrip menunggu sampai ONOS menampilkan ke-16 core link tanpa putus selama 15 detik. Setelah itu baru router baru dijalankan. Kalau router ternyata start saat ada link yang hilang, router di-restart. Dengan begitu semua run berangkat dari jalur terpendek dan tidak terpengaruh run sebelumnya. Total waktunya sekitar 35 menit.

**Riwayat run:**
- **Run 1** (`results/20261209-004059/`) tetap disimpan apa adanya. Dari run ini ditemukan dua masalah prosedur:
  - Dua run normal-dynamic start saat ONOS sedang kehilangan link s1–s4, sisa efek tes TCP di run sebelumnya.
  - Masa tunggu congestion 15 detik terlalu pendek, karena router baru bereaksi sekitar 13 detik setelah overload dimulai.
- **Run 2** memperbaiki prosedurnya: ada penantian stabilitas link sebelum setiap run, dan `--settle` naik dari 15 ke 25 detik. Sistem yang diuji (topologi, router, parameter routing) tidak berubah. Instruksi lengkapnya ada di [RUN2.md](RUN2.md).

## 2. Kenapa tidak bisa di Mac

Mininet membutuhkan kernel Linux: network namespace, Open vSwitch, dan `tc` untuk membatasi bandwidth. ONOS bisa berjalan di Docker di macOS, tetapi Mininet tidak. Jadi semuanya dijalankan di Ubuntu.

## 3. Kebutuhan mesin

- **Ubuntu 22.04 LTS** (direkomendasikan). Ubuntu 24.04 kemungkinan juga bisa. Kalau `import mininet` gagal di 24.04, pakai 22.04.
- Boleh langsung di mesin Ubuntu (tidak wajib VM). Kalau memakai VM, siapkan minimal 2 vCPU, **4 GB RAM** (ONOS sendiri butuh sekitar 2 GB), dan disk 20 GB.
- Akses `sudo` dan internet (untuk instalasi).
- Dua terminal.

## 4. Instalasi (sekali saja)

### 4.1 Paket

```bash
sudo apt update
sudo apt install -y mininet openvswitch-switch iperf iputils-ping iproute2 python3 git curl docker.io
sudo systemctl enable --now openvswitch-switch docker
sudo python3 -c "import mininet.net; print('mininet OK')"
iperf -v            # harus iperf versi 2.x (bukan iperf3)
```

### 4.2 ONOS di Docker

```bash
sudo docker run -d --name onos-parking --restart unless-stopped \
  -p 6653:6653 -p 8181:8181 -p 8101:8101 \
  -e ONOS_APPS=drivers,openflow \
  onosproject/onos:2.7.0
```

ONOS butuh waktu 1–3 menit untuk start. Cek dengan perintah berikut. Hasilnya harus `"state":"ACTIVE"`:

```bash
curl -s -u onos:rocks http://127.0.0.1:8181/onos/v1/applications/org.onosproject.openflow | grep -o '"state":"[A-Z]*"'
```

Aplikasi `fwd` tidak perlu diaktifkan manual. Skrip menyalakannya sebentar untuk host discovery, lalu mematikannya lagi.

### 4.3 Repo

Folder `sdn/experiments/` (file ini dan `run_eval.py`) ada di branch `sdn-evaluation`, jadi clone branch itu:

```bash
git clone -b sdn-evaluation https://github.com/hanstjand/sdn-smart-parking-system.git ~/sdn-smart-parking-system
```

Kalau repo sudah pernah di-clone: `git fetch && git checkout sdn-evaluation`.

## 5. Menjalankan eksperimen

### Terminal 1: topologi

```bash
cd ~/sdn-smart-parking-system/sdn
sudo mn -c
sudo python3 parking_topo.py
```

Topologi harus dijalankan dengan setting default (core link 10 Mbps, delay 2 ms), jadi **jangan** pakai `--core-bw`. Tunggu sampai muncul prompt `mininet>`. Prompt ini dibiarkan saja selama eksperimen.

Cek bahwa ONOS melihat 7 switch dan 32 directed link (16 core link × 2 arah):

```bash
curl -s -u onos:rocks http://127.0.0.1:8181/onos/v1/devices | grep -o '"available":true' | wc -l   # 7
curl -s -u onos:rocks http://127.0.0.1:8181/onos/v1/links   | grep -o '"state":"ACTIVE"' | wc -l  # 32
```

### Terminal 2: eksperimen

Jalankan bertahap. Langkah berikutnya baru dijalankan kalau langkah sebelumnya lancar.

```bash
cd ~/sdn-smart-parking-system/sdn

# A. Smoke test, sekitar 4 menit: hanya skenario normal, 1 kali
sudo python3 experiments/run_eval.py --reps 1 --scenarios normal

# B. Cek cepat semua skenario, sekitar 8 menit: 1 repetisi
sudo python3 experiments/run_eval.py --reps 1

# C. Eksperimen penuh, sekitar 35 menit: 5 repetisi
sudo python3 experiments/run_eval.py
```

Setelah setiap run, skrip mencetak ringkasan seperti `rtt_ms=..., loss_pct=..., tcp_mbps=...`. Kalau ada nilai `None` di skenario normal, berhenti dulu dan kirim output terminalnya.

Selama eksperimen berjalan:
- Jangan mengetik apa pun di `mininet>`.
- Jangan menjalankan `start_unity.py`. Skrip eksperimen akan menghentikannya kalau sedang jalan.

**Catatan:** `run_eval.py` sudah berjalan penuh di Ubuntu 24.04 (run 1). Logika penantian dan restart router untuk run 2 baru diuji lewat simulasi, belum di Linux. Karena itu tetap jalankan smoke test (langkah A) dulu. Saat menunggu, skrip mungkin mencetak `router started while ONOS was missing a link; restarting it`. Pesan itu normal selama tidak muncul tiga kali berturut-turut. Kalau ada traceback Python, kirim seluruh outputnya.

## 6. Tanda hasilnya wajar

Batas RTT dan throughput di bawah diturunkan dari konfigurasi topologi. Angka `react_s` diambil dari hasil run 1.

| Skenario | Static | Dynamic |
|---|---|---|
| Normal | RTT sedikit di atas 4 ms (delay 2 ms × 2 arah di satu core link), loss 0%, TCP sedikit di bawah 10 Mbps, `moves=0` | Sama dengan static: RTT sekitar 4 ms di **semua** run. `moves=0`, kecuali ada `link_flaps` |
| Congestion | RTT jauh lebih tinggi daripada normal, loss > 0%, TCP jauh di bawah 10 Mbps, `moves=0` | `router.out` memuat `MOVE h2>srv1` atau `MOVE h3>srv1` ke `s1-s5-s4` atau `s1-s7-s4`. `react_s` sekitar 10–15 detik, RTT mendekati normal |
| Link failure | `recovery_ms=None` (tidak pulih), loss besar | `recovery_ms` berupa angka (milidetik). `router.out` memuat `LINK DOWN s1>s4` lalu `MOVE ... (failover)` |

**`link_flaps` > 0 bukan error.** ONOS mendeteksi link lewat paket LLDP, yang mengantre di queue yang sama dengan data. Saat link s1–s4 jenuh (congestion, atau tes TCP), LLDP ikut terbuang dan ONOS mencabut link itu selama kurang dari satu detik. Di run 1, ini terjadi di semua run congestion.

Di mode dynamic, flap seperti ini memicu failover untuk sekitar 66 pasangan host, sehingga `moves` melonjak. Itu perilaku sistem yang sebenarnya, jadi tetap dicatat dan jangan dihindari.

Yang **tidak** boleh terjadi adalah flap di **awal** run, karena prosedur baru seharusnya mencegahnya.

Kalau hasilnya tidak sesuai tabel ini, kirim `runs.jsonl` dan file `router.out` dari run yang bermasalah.

## 7. Output dan yang perlu dibawa kembali

```
sdn/experiments/results/<tanggal-jam>/
├── meta.json                    parameter run, setting tc link s1–s4, versi iperf
├── runs.jsonl                   satu baris metrik per run (bahan utama tabel report)
└── <skenario>_<mode>_r<n>/      data mentah per run
    ├── router.out, router.jsonl     keputusan router (MOVE, LINK DOWN, utilisasi)
    ├── *_ping.txt, *_tcp.txt        output ping dan iperf
    ├── bg_h2_*.txt, bg_h3_*.txt     trafik background (congestion)
    └── linkfail_ping.txt            ping 10 ms di sekitar pemutusan link
```

**Bawa kembali seluruh folder `results/<tanggal-jam>/`** (lewat scp, USB, atau git push). Ukurannya kecil. Dari folder itu akan dibuat:
- Tabel LaTeX (mean ± std, static vs dynamic) untuk report.
- Kalau perlu, grafik timeline link failure.

Opsional, tapi bagus untuk figure report:
- Screenshot ONOS GUI (`http://127.0.0.1:8181/onos/ui`, login `onos` / `rocks`), saat normal dan saat link s1–s4 putus. Kalau halamannya tidak terbuka, aktifkan GUI dulu:
  ```bash
  curl -u onos:rocks -X POST http://127.0.0.1:8181/onos/v1/applications/org.onosproject.gui2/active
  ```
- Screenshot terminal `router.out` yang menunjukkan baris `MOVE`.

## 8. Troubleshooting

| Masalah | Solusi |
|---|---|
| ONOS melihat kurang dari 7 switch | Tunggu 30 detik. Cek `sudo ovs-vsctl show`, harus ada `is_connected: true`. Kalau tetap kurang: `exit` di Mininet, `sudo mn -c`, lalu jalankan topologi lagi |
| `Mininet host h1 not found` | Topologi di terminal 1 belum jalan |
| `cannot reach ONOS REST` | `sudo docker ps` untuk memastikan container jalan; `sudo docker logs onos-parking` untuk melihat error |
| `ONOS has not learned hosts` | Cek bahwa app fwd tersedia: `curl -u onos:rocks http://127.0.0.1:8181/onos/v1/applications/org.onosproject.fwd` |
| Router gagal memasang rule | Lihat `router.out` di folder run terkait |
| Eksperimen terhenti di tengah | Skrip otomatis menyambung lagi link s1–s4. Kalau belum tersambung, ketik `link s1 s4 up` di `mininet>`. Run yang sudah selesai tetap tersimpan di `runs.jsonl` |
| `iperf` tidak ditemukan | `sudo apt install iperf` (versi 2, bukan iperf3) |

Setelah eksperimen selesai, ONOS `fwd` tetap OFF. `start_unity.py` tetap bisa dipakai seperti biasa.

## 9. Checklist

- [ ] Ubuntu siap, semua paket terpasang (4.1)
- [ ] Container ONOS jalan, app `openflow` ACTIVE (4.2)
- [ ] Repo dan folder `sdn/experiments/` ada di Ubuntu (4.3)
- [ ] Topologi jalan: 7 switch, 32 directed link (5)
- [ ] Smoke test (A) berhasil tanpa `None`
- [ ] Cek cepat (B) sesuai tabel di bagian 6
- [ ] Eksperimen penuh (C) selesai
- [ ] Folder `results/<tanggal-jam>/` dibawa kembali
- [ ] (Opsional) screenshot ONOS GUI dan `router.out`

Di luar eksperimen jaringan, untuk bagian deteksi di report:
- [ ] Folder hasil training YOLO (`runs/detect/train*/results.csv`) atau 20 frame validasi beserta labelnya
