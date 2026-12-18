YOUTUBE TO WAV CONVERTER - ONLINE DEPLOYMENT
=============================================

PERSIAPAN
- Akun GitHub
- Akun Render
- Folder proyek hasil ekstrak
- Gunakan hanya untuk konten yang Anda miliki atau mendapat izin untuk mengunduh/mengonversinya.

CARA PUBLISH KE INTERNET (RENDER)
1. Download dan ekstrak ZIP proyek.
2. Buat repository baru di GitHub.
3. Upload semua isi folder proyek ke repository (termasuk Dockerfile dan render.yaml).
4. Login ke https://render.com
5. Pilih New > Blueprint.
6. Hubungkan akun GitHub dan pilih repository proyek.
7. Render akan membaca render.yaml. Periksa paket/plan dan biaya yang tampil, lalu buat service.
8. Tunggu proses build dan deploy selesai.
9. Buka URL .onrender.com yang diberikan Render. Website sudah bisa diakses publik.

PENTING TENTANG BIAYA DAN OPERASIONAL
- File render.yaml memakai paket Starter sebagai contoh agar tidak bergantung pada instance gratis yang tidur. Periksa harga dan pilihan paket terbaru di Render sebelum membuat service.
- Jangan mengandalkan paket gratis untuk pekerjaan konversi panjang. Waktu proses dan batas sumber daya bergantung pada paket hosting.
- Untuk penggunaan publik yang ramai, gunakan Redis untuk rate limiting dengan mengatur RATELIMIT_STORAGE_URI, serta tambahkan antrean pekerjaan terkelola, pemantauan, dan proteksi penyalahgunaan.
- Aplikasi membatasi 5 permintaan per jam per alamat IP dan satu proses konversi aktif pada satu waktu.
- Job disimpan di memori proses; jika service restart, pekerjaan yang sedang berjalan akan hilang.
- File hasil disimpan sementara di disk server dan dibersihkan setelah diunduh atau saat kedaluwarsa.
- YouTube dapat mengubah mekanisme akses kapan saja sehingga proses pengambilan audio mungkin perlu pembaruan yt-dlp.
- Hosting publik tidak otomatis membuat layanan ini resmi atau berafiliasi dengan YouTube. Patuhi ketentuan layanan platform, hukum hak cipta, dan aturan hosting.

JALANKAN LOKAL DENGAN DOCKER
    docker build -t youtube-to-wav .
    docker run --rm -p 10000:10000 youtube-to-wav

Lalu buka http://localhost:10000
