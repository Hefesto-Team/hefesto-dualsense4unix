#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"

DOMAIN="hefesto-dualsense4unix"

if ! command -v msgfmt >/dev/null 2>&1; then
    echo "ERRO: msgfmt ausente. Instale: sudo apt install gettext" >&2
    exit 1
fi

PKG_LOCALE="src/hefesto_dualsense4unix/locale"
rm -rf locale
mkdir -p locale "$PKG_LOCALE"
find "$PKG_LOCALE" -mindepth 1 -maxdepth 1 -type d -exec rm -rf {} +

count=0
for po in po/*.po; do
    [[ -f "$po" ]] || continue
    lang="$(basename "$po" .po)"
    target_dir="locale/${lang}/LC_MESSAGES"
    mkdir -p "$target_dir"
    target="${target_dir}/${DOMAIN}.mo"
    msgfmt --check-format --check-domain --statistics --output-file="$target" "$po" 2>&1 \
        | sed "s|^|  [${lang}] |"
    [[ "${PIPESTATUS[0]}" -eq 0 ]] || { echo "ERRO: po/${lang}.po não compilou. Rode: python3 scripts/linguas.py conferir" >&2; exit 1; }
    pkg_target_dir="${PKG_LOCALE}/${lang}/LC_MESSAGES"
    mkdir -p "$pkg_target_dir"
    cp -f "$target" "${pkg_target_dir}/${DOMAIN}.mo"
    count=$((count + 1))
done

echo ""
echo "Compilados $count idiomas em locale/ + $PKG_LOCALE/"
echo "Idiomas: $(ls locale/ | tr '\n' ' ')"
echo ""
echo "Próximo passo: bundling via build_deb.sh / build_appimage*.sh /"
echo "               build_flatpak.sh / install.sh"
