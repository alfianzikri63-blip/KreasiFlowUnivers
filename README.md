# KFU PWA v0.1 — Bedah Klasik MVP
Satu studio, bukan renderer baru. Backend Python stdlib membuat judul/naskah dan overlay episode dengan Gemini; workflow asli `kfu-cloud-render.yml` di BedahKlasik menangani TTS Edge, validasi dan render. UI memantau run dan mengekstrak video.mp4 dari artifact. Tidak perlu mengunggah ZIP episode secara manual. Belum ada bukti render end-to-end dengan Gemini sungguhan.

## Menjalankan
1. Pastikan repo BedahKlasik memiliki workflow `kfu-cloud-render.yml` asli dan ZIP support/skill yang dirujuk. Jangan ganti sandbox. Untuk pengujian awal, jangan aktifkan `KFU_DISTRIBUTED` sebelum memeriksa jalur keamanan distributed.
2. Buat GitHub fine-grained token hanya untuk repo tersebut (Actions read/write; metadata read). Simpan token dan Gemini key di environment backend, jangan commit. Salin `.env.example` menjadi `.env`, isi nilai yang benar, model Gemini yang tersedia, dan kode akses panjang acak. Jangan kirim key ke chat.
3. Host backend yang bisa berjalan terus. Contoh Docker: `docker build -t kfu-pwa .` lalu `docker run --env-file .env -p 8080:8080 -v kfu-data:/data kfu-pwa`. Tanpa Docker: ekspor variabel environment secara manual lalu `python server.py`. File `.env` tidak dimuat otomatis oleh Python.
4. Buka URL server, masukkan kode akses KFU. Untuk akses internet dan instalasi PWA gunakan HTTPS melalui reverse proxy/hosting. GitHub Pages saja tidak cukup karena backend diperlukan. Simpan volume /data. PWA shell dapat dibuka offline tetapi produksi membutuhkan internet.
5. Pilih pemeriksaan naskah atau One Click. Klik mulai berarti menyetujui pengiriman teks ke Gemini/Edge dan penggunaan kuota Actions. One Click tidak menunggu persetujuan naskah. Mode review mengizinkan penyuntingan sebelum episode. Periksa fakta sendiri; aplikasi belum melakukan riset eksternal.
6. Status proyek disimpan server-side. Pembuatan AI berjalan selama proses server hidup. Render GitHub terus berjalan setelah PWA ditutup. Buka kembali proyek untuk sinkron. Jika server mati sebelum dispatch, lanjutkan tahap terakhir. Jika status dispatching tidak jelas, periksa log Actions untuk job ID yang sama sebelum mengulang; tidak ada retry otomatis agar tidak menggandakan biaya.
7. Unduh MP4 sebelum artifact kedaluwarsa (workflow asli 7 hari). Kegagalan render menampilkan link log; fitur perbaikan episode / retry scene belum ada.

## Batasan
- Hanya Bedah Klasik. Engine lain, Gemini TTS, ElevenLabs, upload audio, preview suara, Turbo V1.3 dan publish otomatis belum diintegrasikan. Workflow asli mengabaikan audio_options dan memilih suara Edge Indonesia. Jalur cloud mungkin memakai mode distribusi jika variabel repo mengaktifkannya, bukan otomatis workflow Turbo V1.3.
- Gemini menghasilkan kode model/state baru; pemeriksaan overlay adalah pemeriksaan struktur, bukan bukti keamanan atau ketepatan visual. Kode tidak dieksekusi backend; render melalui sandbox workflow asli. Validasi/QC tetap dapat menolak episode. Tidak ada angka progres fiktif.
- Default model mengikuti contoh workflow lama; ketersediaan dan tarif tergantung akun. Ubah GEMINI_MODEL bila perlu. Edge TTS bukan API resmi dan dapat gagal.
- Single-user MVP, tidak untuk layanan multi-tenant publik. Gunakan HTTPS, kode akses acak, pembatasan trafik reverse proxy, dan backend privat. Jangan menyimpan secrets di repo PWA. Unduhan dibatasi 300 MiB MP4 dan memakai RAM backend; bukan streaming produksi skala besar.
- Backend wajib aktif untuk AI; hosting belum disediakan. Tidak mengubah repo GitHub pengguna.

## Uji lokal
`python -m unittest discover -s tests -v` ; `node --check public/app.js`.
Tes memakai respons Gemini/GitHub tiruan, bukan render cloud aktual.
