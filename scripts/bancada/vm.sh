#!/usr/bin/env bash
set -euo pipefail
[ $# -ge 3 ] && [ "$2" = "--" ] || { echo "uso: vm.sh <pasta> -- <comando...>" >&2; exit 2; }
PASTA=$(cd "$1" && pwd -P); shift 2
NOME=$(basename "$PASTA")
[[ $NOME =~ ^[a-zA-Z0-9_-]+$ ]] || { echo "vm.sh: nome de pasta inesperado" >&2; exit 2; }
NOME=$NOME-$(printf %s "$PASTA" | sha256sum | cut -c1-8)
TETO=${BANCADA_TETO_S:-300}
NUCLEOS=${BANCADA_NUCLEOS:-4}
MEMORIA=${BANCADA_MEMORIA:-3G}
MIB=$(($(numfmt --from=iec "$MEMORIA") / 1048576))
DAQUI=$(dirname "$(readlink -f "$0")")
FILA_PY=${BANCADA_FILA:-$DAQUI/../../docs/process/ferramentas-da-leva/fila.py}
QUATRO=$(dirname "$FILA_PY")/quatro-nucleos.sh
[ -f "$FILA_PY" ] || FILA_PY=/dev/null
ONDE=${BANCADA_ONDE:-}
[ -n "$ONDE" ] || [ "$FILA_PY" = /dev/null ] || ONDE=$(python3 "$FILA_PY" escolher --nucleos "$NUCLEOS" --mib "$MIB") || ONDE=
ONDE=${ONDE:-aqui}
LONGE=$ONDE: PRESA=()
if [ "$ONDE" = aqui ]; then
    LONGE=$HOME/
    if [ -f "$QUATRO" ] && bash "$DAQUI/../jogo-aberto.sh"; then
        eval "$(grep -m1 '^NUCLEOS_COM_JOGO=' "$QUATRO")"
        PRESA=(taskset -c "${NUCLEOS_COM_JOGO:-}")
        "${PRESA[@]}" true || { echo "vm.sh: com jogo aberto, a máquina só sobe presa aos núcleos do quatro-nucleos.sh" >&2; exit 75; }
    fi
fi
SSH=(ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=4)
export RSYNC_RSH="${SSH[*]}"
la() {
    [ "$ONDE" = aqui ] || exec "${SSH[@]}" "$ONDE" "$1"
    cd || exit
    exec env -i HOME="$HOME" PATH="$PATH" USER="$(id -un)" LANG="${LANG:-C.UTF-8}" "${PRESA[@]}" bash -c "$1"
}
LA=.cache/hefesto-bancada/$NOME
RAIZ=${BANCADA_RAIZ:-}
[ -z "$RAIZ" ] || [ -d "$RAIZ/usr" ] || { echo "vm.sh: BANCADA_RAIZ não é a raiz de um sistema" >&2; exit 2; }
RODAS=$DAQUI/pacotes.txt
EM_FONTE=(
    "442fb3f4c8dfc9e61e901133c356220c02d663eca8f34722e0cecdd637eba504 2e/07/eb30593524303d1367f0dc00c1c66582c994dba412a47751e34bad9fa29b/evdev-2.0.0.tar.gz"
    "853697344b64df5537d4ae32ba6fbcf0515d51a9010910f5d5019959038b6eba 1d/58/f0ac92b19b3a9eda6a1d88d48bd17993d8a749600d981715b9be372ded5d/python-uinput-1.0.1.tar.gz"
)
MARCA=$({ cat "$RODAS"; printf '%s\n' "${EM_FONTE[@]}"; } | sha256sum | cut -c1-12)-$(python3 -I -c 'import sys; print("%d.%d" % sys.version_info[:2])')-conferidos
PACOTES=$HOME/.cache/hefesto-bancada/pacotes/$MARCA
baixar_os_pacotes() {
    local linha arquivo
    python3 -I -m pip download -q --disable-pip-version-check --only-binary=:all: --no-deps --require-hashes -d "$1/rodas" -r "$RODAS" || return 1
    python3 -I -m pip install -q --disable-pip-version-check --no-index --no-deps --only-binary=:all: --require-hashes --find-links "$1/rodas" --target "$1" -r "$RODAS" || return 1
    for linha in "${EM_FONTE[@]}"; do
        arquivo=$1/rodas/${linha##*/}
        curl -fsSL --proto '=https' -o "$arquivo" "https://files.pythonhosted.org/packages/${linha#* }" || return 1
        sha256sum -c --quiet <<<"${linha%% *}  $arquivo" || return 1
    done
}
if [ ! -d "$PACOTES" ]; then
    mkdir -p "$(dirname "$PACOTES")"
    NOVO=$(mktemp -d "$PACOTES.XXXXXX")
    baixar_os_pacotes "$NOVO" >&2 || { rm -rf "$NOVO"; echo "vm.sh: os pacotes do produto não baixaram ou não conferem" >&2; exit 69; }
    chmod 755 "$NOVO"
    mv -T "$NOVO" "$PACOTES" 2>/dev/null || rm -rf "$NOVO"
fi
coproc VEZ { la "mkdir -p $LA && exec 9> $LA.vez && { flock -w ${BANCADA_VEZ_S:-900} 9 || { echo ocupada; exit 75; }; } && echo minha && cat"; }
read -r DITO <&"${VEZ[0]}" || DITO=
[ "$DITO" != ocupada ] || { echo "vm.sh: outra corrida desta pasta não saiu" >&2; exit 75; }
[ "$DITO" = minha ] || { echo "vm.sh: $ONDE não respondeu ao pedido da vez; nada rodou" >&2; exit 75; }
(la "[ ! -L $LA ] && [ -z \"\$(find $LA -maxdepth 1 -type l)\" ]") \
    || { echo "vm.sh: há um atalho simbólico na pasta do bloco em $ONDE; nada rodou" >&2; exit 78; }
rsync -a --delete --exclude .git --exclude __pycache__ --exclude .venv --exclude /saida-da-vm "$PASTA/" "$LONGE$LA/arvore/"
rsync -a --delete --exclude __pycache__ "$PACOTES/" "$LONGE$LA/pacotes/"
[ -z "$RAIZ" ] || rsync -a --delete "$RAIZ/" "$LONGE$LA/raiz/"
(la "cat > $LA/fila.py") < "$FILA_PY"
(la "cat > $LA/comando-$$.sh") <<<"$(printf '%q ' "$@")"
(la "cat > $LA/modulos.sh") < "$DAQUI/modulos.sh"
for emprestado in ${BANCADA_LER:-}; do
    [[ $emprestado =~ ^[a-z0-9-]+=[A-Za-z0-9._%/-]+$ ]] || { echo "vm.sh: BANCADA_LER é nome=caminho no PC que roda a máquina (espaço vira %20)" >&2; exit 2; }
done
(la "cat > $LA/emprestados.txt") < <(tr ' ' '\n' <<<"${BANCADA_LER:-}")
RC=0
PONTA=
trap '[ -z "$PONTA" ] || kill "$PONTA" 2>/dev/null; exit 143' TERM INT HUP
la "bash -s -- $LA $TETO $NUCLEOS $MEMORIA $NOME $$ ${BANCADA_FILA_S:-3600} $MIB ${BANCADA_VEZ_S:-900} ${BANCADA_SOZINHA:-0} ${RAIZ:+raiz}" <<'LA_FORA' &
set -u
LA=$HOME/$1; TETO=$2; NUCLEOS=$3; MEMORIA=$4; NOME=$5; MEU=$LA/comando-$6.sh; SAI=$LA.saida; FILA=$7
MIB=$8; SOZINHA=${10}
DE_FORA=${11:+--root $LA/raiz --rodir $LA=$LA}
exec 9>"$LA/trava"
flock -w "$9" 9 || { echo "vm.sh: outra máquina deste bloco não saiu" >&2; exit 75; }
da_maquina() {
    local p
    for p in $(pgrep -u "$(id -u)" -f "$LA/entrada.sh"); do
        [ "$p" != $$ ] && tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null | grep -q "bancada-$NOME" && echo "$p"
    done
}
matar_a_maquina() {
    local p
    rm -f "$MEU"
    for p in $(da_maquina); do kill -TERM "$p" 2>/dev/null; done
    for _ in $(seq 20); do [ -z "$(da_maquina)" ] && return 0; sleep 0.1; done
    for p in $(da_maquina); do kill -KILL "$p" 2>/dev/null; done
}
trap matar_a_maquina EXIT
rm -rf "$SAI"; mkdir -p "$SAI"
echo "$6" > "$SAI/de-quem"; : > "$LA/kernel.txt"
quem_pediu_saiu() { [ "$(cut -d' ' -f4 "/proc/$$/stat")" != "$PPID" ]; }
NA_VEZ=()
[ ! -s "$LA/fila.py" ] || NA_VEZ=(python3 "$LA/fila.py" segurar --tipo vm --nucleos "$NUCLEOS" --mib "$MIB" --nome "bancada-$NOME" --teto-s "$FILA")
[ ${#NA_VEZ[@]} -eq 0 ] || { [ "$SOZINHA" = 0 ] || NA_VEZ+=(--sozinha); NA_VEZ+=(--); }
exec 8>"$HOME/.cache/hefesto-bancada/maquina.trava"
until [ ${#NA_VEZ[@]} -gt 0 ] || flock -n 8; do
    ! quem_pediu_saiu || { echo "vm.sh: quem pediu saiu" >&2; exit 129; }
    [ "$SECONDS" -lt "$FILA" ] || { echo "vm.sh: outra máquina deste PC não saiu em $FILA s" >&2; exit 75; }
    sleep 1
done
timeout -k 5 300 nice -n 10 bash "$LA/modulos.sh" "$LA/arvore" "$HOME/.cache/hefesto-bancada/modulos" "$LA/modulos" </dev/null >&2 8>&- 9>&- \
    || echo "vm.sh: os módulos da árvore não saíram" >&2
cat /sys/class/dmi/id/product_name > "$SAI/notebook.txt" 2>/dev/null || true
uname -r > "$SAI/versao-do-kernel.txt"
if [ -n "$DE_FORA" ]; then
    ponto=$LA/raiz
    while read -r -d / parte; do
        ponto=$ponto/$parte
        [ ! -L "$ponto" ] || { echo "vm.sh: a raiz de fora tem um atalho em ${ponto#"$LA/raiz"}" >&2; exit 78; }
    done <<<"${LA#/}/"
    mkdir -p "$ponto" "$ponto.saida"
else rm -rf "$LA/raiz"; fi
cat > "$LA/entrada.sh" <<ENTRADA
grep -q virtme /proc/cmdline || { echo "fora da máquina virtual"; exit 97; }
mount -t tmpfs lar /root
mkdir -p /root/lar /tmp/arvore /tmp/pacotes /tmp/saida
cp -a "$LA/arvore/." /tmp/arvore/
cp "$MEU" /tmp/comando.sh
mount --bind "$LA/pacotes" /tmp/pacotes
mount --bind "$SAI" /tmp/saida
{
    DA_CASA=/lib/modules/\$(uname -r)/updates/dkms
    mkdir -p "\$DA_CASA"
    for ko in "$LA"/modulos/*.ko; do
        [ -f "\$ko" ] || continue
        rm -f "\$DA_CASA/\$(basename "\$ko")"*
        cp "\$ko" "\$DA_CASA/"
    done
    depmod
    cp "$LA/modulos/lista.txt" /tmp/saida/modulos.txt
} > /tmp/saida/modulos-entrada.txt 2>&1
while IFS='=' read -r nome caminho; do
    [ -n "\$caminho" ] || continue
    caminho=\${caminho//%20/ }
    case \$caminho in /*) ;; *) caminho=$HOME/\$caminho ;; esac
    mkdir -p "/tmp/emprestado/\$nome"
    mount --bind "\$caminho" "/tmp/emprestado/\$nome" && mount -o remount,bind,ro "/tmp/emprestado/\$nome"
done < "$LA/emprestados.txt"
mount -t tmpfs -o mode=755 lar /home
export HOME=/root/lar BANCADA_NA_VM=1 LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1
cd /tmp/arvore
export PYTHONPATH=/tmp/arvore/src:/tmp/arvore/scripts:/tmp/pacotes:/tmp/construidos BANCADA_SAIDA=/tmp/saida
python3 -I -m pip install -q --disable-pip-version-check --root-user-action ignore --no-index --no-deps --find-links /tmp/pacotes/rodas \
    --target /tmp/construidos /tmp/pacotes/rodas/*.tar.gz > /tmp/saida/construidos.txt 2>&1 \
    || { cat /tmp/saida/construidos.txt > /tmp/saida/saida.txt; echo 69 > /tmp/saida/rc; exit 69; }
bash /tmp/comando.sh > /tmp/saida/saida.txt 2>&1
echo \$? > /tmp/saida/rc
ENTRADA
"${NA_VEZ[@]}" bash -c 'exec "$@" 2>/dev/null' maquina script -qec "exec timeout -k 5 $TETO vng --run $HOME/.local/share/hefesto-bancada/vmlinuz-$(uname -r) --disable-microvm --name bancada-$NOME --user root --cpus $NUCLEOS --memory $MEMORIA $DE_FORA --rwdir $SAI=$SAI --verbose -- bash $LA/entrada.sh" "$LA/kernel.txt" </dev/null >/dev/null 8>&- 9>&- &
VNG=$!
while kill -0 "$VNG" 2>/dev/null; do
    ! quem_pediu_saiu || { echo "vm.sh: quem pediu saiu" >&2; exit 129; }
    sleep 0.2
done
wait "$VNG"
VEIO=$?
matar_a_maquina
de_verdade() { [ -f "$1" ] && [ ! -L "$1" ]; }
if de_verdade "$SAI/saida.txt"; then cat "$SAI/saida.txt"; fi
SAIU=
if de_verdade "$SAI/rc"; then SAIU=$(head -c 4 "$SAI/rc"); fi
if [[ $SAIU =~ ^[0-9]+$ ]]; then exit "$SAIU"; fi
if [ ${#NA_VEZ[@]} -gt 0 ] && [ "$VEIO" = 75 ]; then echo "vm.sh: a vez não chegou em $FILA s; nada rodou" >&2; exit 75; fi
echo "vm.sh: a máquina não terminou o comando; o fim do kernel:" >&2
tail -15 "$LA/kernel.txt" >&2
exit 124
LA_FORA
PONTA=$!
wait "$PONTA" || RC=$?
if [ -n "${BANCADA_TRAZER:-}" ]; then
    mkdir -p "$BANCADA_TRAZER"
    DONA=0
    (la "grep -qsx $$ $LA.saida/de-quem") || DONA=$?
    [ "$DONA" != 0 ] || rsync -rt --no-links "$LONGE$LA.saida/" "$LONGE$LA/kernel.txt" "$BANCADA_TRAZER/" || DONA=255
    case $DONA in
        0) ;;
        255) echo "vm.sh: a saída não veio de $ONDE" >&2 ;;
        *) echo "vm.sh: a saída que está em $ONDE é de outra corrida; não veio" >&2 ;;
    esac
fi
exit "$RC"
