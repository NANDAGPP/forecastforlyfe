# Catatan untuk Naskah

Keputusan teknis yang perlu tertulis atau diselaraskan di naskah. Daftar ini masih bertambah sampai Tahap C.

## Subbab 3.5.8 Teknologi dan Lingkungan Implementasi
- Subbab ini perlu daftar teknologi backend yang setara dengan daftar frontend: FastAPI, PostgreSQL, systemd, Nginx, Certbot, Python 3.13 beserta versi pustaka yang dikunci (`requirements-kunci.txt`), cache di memori, dan satu worker.
- Sistem dipasang langsung di VPS dengan systemd, tanpa Docker dan tanpa Redis.

## Subbab 3.5.7 Arsitektur Sistem
- Lapis masukan bertambah satu layanan, yaitu kurs USDT/IDR dari ticker publik Indodax.
- Peran penyimpanan sementara dipenuhi cache di memori proses API, sehingga panah dari Proses Batch Harian ke Penyimpanan Sementara pada Gambar 3.10 perlu disesuaikan: yang mengisi cache adalah layanan API, bukan batch.

## Subbab 3.5.2, 3.8, atau pembahasan hasil
- Model dan seluruh perhitungan bekerja dalam USDT; rupiah hanya lapisan tampilan dengan satu kurs batch terakhir per jawaban.
- Batch harian berjalan pukul 00:05 UTC (07:05 WIB), setelah candle harian Binance ditutup pada 00:00 UTC.
- Uji Kupiec dilakukan pada portofolio acuan, bukan per aset.
- MDD pada KF-07 dan KF-10 memakai jendela 250 hari yang sama dengan VaR.
- Tabel penelitian pada KF-12 sampai KF-14 tetap memakai 95 persen dan jendela 30 hari, serta MAE dan RMSE tetap dalam USDT.
- Tingkat kepercayaan dan jendela bobot dikunci selama masa penelitian; super administrator hanya dapat mengubah portofolio ilustratif dan waktu batch.
- Akurasi arah model Naive Random Walk tidak berlaku, karena ramalan naive menyalin harga hari ini sehingga tidak punya arah.

## Privasi dan etika penelitian
- Log akses Nginx dan uvicorn dimatikan karena alamat IP termasuk data pengguna; log galat tetap hidup.
- Isi permintaan kalkulator tidak ditulis ke basis data, berkas log, atau layanan analitik mana pun.
