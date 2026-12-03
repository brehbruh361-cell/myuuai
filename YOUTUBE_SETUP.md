# Mengaktifkan Login YouTube di MyuuAI

Backend dan panel YouTube sudah ditambahkan ke repo. Agar login benar-benar aktif, pemilik akun harus menyiapkan kredensial Google sendiri.

## 1. Buat OAuth Client Google
1. Buka https://console.cloud.google.com/
2. Buat/pilih project, aktifkan **YouTube Data API v3**.
3. Siapkan OAuth consent screen. Tambahkan akun Google sendiri sebagai test user bila aplikasi masih berstatus Testing.
4. Buat OAuth Client ID dengan tipe **Web application**.
5. Tambahkan Authorized redirect URI persis:
   `https://DOMAIN-WORKER-KAMU/api/youtube/callback`
   Gunakan domain yang sama dengan URL Worker yang dipakai MyuuAI. Jangan tambahkan garis miring di akhir.

## 2. Tambahkan Secrets Cloudflare
Di Cloudflare > Workers & Pages > myuuai > Settings > Variables and Secrets, tambahkan sebagai **Secret**:
- `YOUTUBE_CLIENT_ID` = OAuth Client ID dari Google
- `YOUTUBE_CLIENT_SECRET` = OAuth Client Secret dari Google
- `YOUTUBE_SESSION_SECRET` = string acak panjang (minimal 32 karakter)

Jangan masukkan secret ke GitHub, HTML, atau chat. Deploy ulang Worker setelah menambahkan secrets.

## 3. Gunakan panel
1. Buka situs MyuuAI dan pastikan Worker URL di Settings benar.
2. Tekan **Login Google / YouTube**, lalu izinkan akses upload.
3. Pilih video, isi judul/deskripsi, pilih privasi, lalu tekan Upload.

## Catatan
- Panel membatasi file video sampai 64 MB per file.
- Login memakai OAuth; refresh token disimpan terenkripsi dalam cookie HttpOnly, Secure, SameSite=Lax.
- Bila Google OAuth consent screen masih Testing, refresh token dapat kedaluwarsa setelah 7 hari.
- Untuk aplikasi publik, selesaikan verifikasi OAuth Google bila diminta.
- Jangan bagikan Client Secret atau Session Secret kepada siapa pun.
