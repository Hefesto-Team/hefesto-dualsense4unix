#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"

DOMAIN="hefesto-dualsense4unix"
POT="po/${DOMAIN}.pot"
PYTHON_SRC="src/hefesto_dualsense4unix"
VERSAO="$(sed -n 's/^version = "\(.*\)"$/\1/p' pyproject.toml | head -n 1)"

if ! command -v xgettext >/dev/null 2>&1; then
    echo "ERRO: xgettext ausente. Instale: sudo apt install gettext" >&2
    exit 1
fi

trap 'rm -f "$POT.python"' EXIT

mkdir -p po locale

if [[ -z "$VERSAO" ]]; then
    echo "ERRO: a versão não saiu do pyproject.toml." >&2
    exit 1
fi

frases_do_catalogo() {
    if [[ -f "$1" ]]; then
        grep -c '^msgid ' "$1" | awk '{ print ($1 > 0) ? $1 - 1 : 0 }'
    else
        echo 0
    fi
}

ANTES="$(frases_do_catalogo "$POT")"

echo "[1/2] extraindo strings Python..."
find "$PYTHON_SRC" -type f -name "*.py" \
    -not -path "*/tests/*" \
    -not -path "*/__pycache__/*" \
    -print0 \
    | xargs -0 xgettext \
        --language=Python \
        --keyword=_ \
        --keyword=N_ \
        --from-code=UTF-8 \
        --add-comments=TRANSLATORS \
        --copyright-holder="Hefesto - DualSense4Unix project" \
        --package-name="$DOMAIN" \
        --package-version="$VERSAO" \
        --msgid-bugs-address="[REDACTED]" \
        --output="$POT.python"

echo "[2/2] gravando $POT..."
mv -f "$POT.python" "$POT"

for po in po/*.po; do
    [[ -f "$po" ]] || continue
    lang="$(basename "$po" .po)"
    echo "  merging $lang..."
    msgmerge --update --no-fuzzy-matching --backup=none --quiet "$po" "$POT"
    msgattrib --no-obsolete --output-file="$po" "$po"
    sed -i "s/^\"Project-Id-Version: .*\\\\n\"$/\"Project-Id-Version: ${DOMAIN} ${VERSAO}\\\\n\"/" "$po"
done

if [[ "${1:-}" == "--add" ]] && [[ -n "${2:-}" ]]; then
    new_lang="$2"
    new_po="po/${new_lang}.po"
    if [[ -f "$new_po" ]]; then
        echo "aviso: $new_po já existe; pulando criação"
    else
        echo "  criando po/${new_lang}.po a partir do .pot..."
        msginit --no-translator --locale="$new_lang" \
            --input="$POT" --output-file="$new_po"
    fi
fi

DEPOIS="$(frases_do_catalogo "$POT")"
echo ""
echo "Catálogo: ${ANTES} frases antes, ${DEPOIS} agora (saíram $((ANTES > DEPOIS ? ANTES - DEPOIS : 0)), entraram $((DEPOIS > ANTES ? DEPOIS - ANTES : 0)))."
if (( DEPOIS < ANTES )); then
    echo "O catálogo encolheu: o que saiu não existe mais no código, e o texto fica no histórico do git."
fi
echo ""
echo "Extração concluída: $POT"
echo "Idiomas presentes: $(ls po/*.po 2>/dev/null | xargs -n1 basename | sed 's/.po//' | tr '\n' ' ')"
echo ""
echo "Próximo passo: bash scripts/i18n_compile.sh"
