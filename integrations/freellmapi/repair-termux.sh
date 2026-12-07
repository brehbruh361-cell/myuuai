#!/usr/bin/env bash
set -Eeuo pipefail

MYUU_ORIGIN="${1:-}"
if [[ -z "$MYUU_ORIGIN" ]]; then
  echo "Origin MyuuAI belum diberikan. Buka menu FreeLLMAPI di MyuuAI lalu salin perintah perbaikan dari sana."
  exit 1
fi

REPO=""
for candidate in "$PWD" "$HOME/freellmapi" "$HOME/FreeLLMAPI" "$HOME/FreeLlmApi" "/root/freellmapi" "/root/FreeLLMAPI"; do
  if [[ -f "$candidate/package.json" ]] && git -C "$candidate" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    REPO="$(git -C "$candidate" rev-parse --show-toplevel)"
    break
  fi
done

if [[ -z "$REPO" ]]; then
  echo "Folder repo FreeLLMAPI tidak ditemukan."
  echo "Buka Termux dari folder FreeLLMAPI, lalu jalankan ulang perintah ini."
  exit 1
fi

cd "$REPO"
if [[ "$(git branch --show-current)" != "main" ]]; then
  echo "Branch aktif bukan main. Tidak ada file yang diubah: $(git branch --show-current)"
  echo "Pindah ke branch main lalu jalankan ulang perintah dari folder repo."
  exit 1
fi

echo "Repo ditemukan: $REPO"
echo "Memeriksa perubahan lokal agar data dan konfigurasi tetap aman..."

# The only tracked local edit expected here is the previous MyuuAI iframe patch.
# Save it, restore the clean upstream file, and re-apply the compatible patch after updating.
if ! git diff --quiet -- server/src/app.ts; then
  if git diff -- server/src/app.ts | grep -Eq 'frameAncestors|frameguard: false'; then
    cp server/src/app.ts "server/src/app.ts.before-myuuai-refresh-$(date +%s).bak"
    git restore --source=HEAD -- server/src/app.ts
  else
    echo "Ada perubahan kode lain di server/src/app.ts. Dihentikan agar tidak menimpa pekerjaan lokal."
    exit 1
  fi
fi

OTHER_CHANGES="$(git status --porcelain --untracked-files=no | grep -v 'server/src/app.ts' || true)"
if [[ -n "$OTHER_CHANGES" ]]; then
  echo "Ada perubahan file lokal lain. Tidak ada yang dihapus:"
  echo "$OTHER_CHANGES"
  echo "Simpan/commit perubahan itu terlebih dahulu, lalu jalankan ulang."
  exit 1
fi

git remote set-url origin https://github.com/tashfeenahmed/freellmapi.git
git fetch origin main
git merge --ff-only FETCH_HEAD

echo "Memperbarui dependensi..."
npm install --no-audit --no-fund

echo "Mengaktifkan embed MyuuAI..."
curl -fsSL "https://raw.githubusercontent.com/brehbruh361-cell/myuuai/main/integrations/freellmapi/enable-myuuai-embed.mjs" -o enable-myuuai-embed.mjs
node enable-myuuai-embed.mjs server/src/app.ts "$MYUU_ORIGIN"

echo
echo "UPDATE SELESAI. Jangan tutup Termux selama FreeLLMAPI dipakai."
echo "Dashboard: http://localhost:5173"
echo "API:       http://localhost:3001/v1"
echo "Menyalakan FreeLLMAPI sekarang..."
npm run dev
