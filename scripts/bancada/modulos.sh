#!/usr/bin/env bash
set -uo pipefail
[ $# -eq 3 ] || { echo "uso: modulos.sh <árvore> <guarda> <leva>" >&2; exit 2; }
ARVORE=$1; GUARDA=$2; LEVA=$3
KVER=$(uname -r)
KSRC=/lib/modules/$KVER/build
PASTA=
trap '[ -z "$PASTA" ] || rm -rf "$PASTA"' EXIT
trap 'exit 143' TERM INT HUP
rm -rf "$LEVA"; mkdir -p "$LEVA" "$GUARDA"
find "$GUARDA" -mindepth 1 -maxdepth 1 -mtime +14 -exec rm -rf {} +

construir() (
    export dkms_tree=$PASTA kernelver=$KVER kernel_source_dir=$KSRC
    cd "$1" || exit 1
    # shellcheck source=/dev/null
    source ./dkms.conf
    $PRE_BUILD || exit
    ${MAKE[0]} || exit
    cp "${BUILT_MODULE_NAME[0]}.ko" "$PASTA/leva/"
)

for modulo in usb-f-hid hid-playstation hid-nintendo; do
    fonte=$ARVORE/assets/dkms/$modulo
    nome=${modulo//-/_}
    [ -f "$fonte/dkms.conf" ] || { printf '%s\t\ta árvore não traz o módulo\n' "$nome" >> "$LEVA/lista.txt"; continue; }
    chave=$modulo-$({ echo "$KVER"; cksum < "$KSRC/Module.symvers"; cd "$fonte" && find . -type f -print0 | sort -z | xargs -0 sha256sum; } 2>/dev/null | sha256sum | cut -c1-16)
    if [ ! -d "$GUARDA/$chave" ]; then
        PASTA=$(mktemp -d "$GUARDA/.nova.XXXXXX")
        pacote=$(sed -n 's/^PACKAGE_NAME="\(.*\)"$/\1/p' "$fonte/dkms.conf")/$(sed -n 's/^PACKAGE_VERSION="\(.*\)"$/\1/p' "$fonte/dkms.conf")
        mkdir -p "$PASTA/leva" "$PASTA/$pacote"
        cp -a "$fonte" "$PASTA/$pacote/build"
        if construir "$PASTA/$pacote/build" > "$PASTA/diario.txt" 2>&1; then
            mv -T "$PASTA/leva" "$GUARDA/$chave" 2>/dev/null || true
        else
            printf '%s\t\tnão se construiu para o %s: %s\n' "$nome" "$KVER" "$(tail -3 "$PASTA/diario.txt" | tr '\t\n' '  ' | cut -c1-400)" >> "$LEVA/lista.txt"
        fi
        rm -rf "$PASTA"; PASTA=
        [ -d "$GUARDA/$chave" ] || continue
    fi
    touch "$GUARDA/$chave"
    cp "$GUARDA/$chave"/*.ko "$LEVA/"
    printf '%s\t%s\t\n' "$nome" "$(modinfo -F srcversion "$GUARDA/$chave"/*.ko)" >> "$LEVA/lista.txt"
done
