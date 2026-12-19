#!/usr/bin/env bash
set -uo pipefail
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ" || exit 2
PY="${HEFESTO_PY:-$RAIZ/.venv/bin/python}"; [ -x "$PY" ] || PY="$(command -v python3)"
FAIXAS="${FAIXAS:-4}"

rodar_um() {
  local lote="$1" rc tmp="${1/lote-/t}" teto="${HEFESTO_TETO_DO_LOTE_S:-600}"
  if [ "${#tmp}" -le 20 ]; then mkdir -p "$tmp"; else tmp=$(mktemp -d /tmp/l.XXXXXX) || return 2; fi
  TMP_DO_LOTE=$tmp
  trap 'rm -rf --one-file-system "$TMP_DO_LOTE"' EXIT
  trap 'exit 143' TERM INT
  # shellcheck disable=SC2046
  TMPDIR="$tmp" timeout "$teto" "$PY" -m pytest -q -p no:cacheprovider $(cat "$lote") > "$lote.log" 2>&1
  rc=$?
  if [ "$rc" = 124 ]; then
    rm -rf --one-file-system "$tmp"
    echo "CORTADO pelo teto de $teto s, antes do resumo: $lote.log"
    echo "testes reprovados até o corte: $(grep -aoE '^[.sxFE]+' "$lote.log" | tr -cd 'FE' | wc -c); parou em: $(grep -aoE '\[ *[0-9]+%\]' "$lote.log" | tail -n 1)"
    return 1
  fi
  grep -oE '^(FAILED|ERROR) [^ ]+' "$lote.log" | cut -d' ' -f2 > "$lote.outra-vez"
  if [ "$rc" = 1 ] && [ -s "$lote.outra-vez" ]; then
    # shellcheck disable=SC2046
    TMPDIR="$tmp" timeout "$teto" "$PY" -m pytest -q -p no:cacheprovider $(cat "$lote.outra-vez") > "$lote.segunda.txt" 2>&1 \
      && { rc=0; sed 's/^/INSTÁVEL, passou na segunda vez: /' "$lote.outra-vez"; }
  fi
  rm -rf --one-file-system "$tmp"
  [ "$rc" = 0 ] || [ "$rc" = 5 ] || { echo "FALHA $lote.log"; grep -E '^(FAILED|ERROR) ' "$lote.log" || grep -m1 -B6 -A14 'Fatal Python error' "$lote.log" || tail -n 15 "$lote.log"; return 1; }
}
if [ "${1:-}" = --lote ]; then rodar_um "$2"; exit; fi
case "${1:-}" in -*) echo "uso: scripts/rodar-a-suite.sh [arquivo de teste...]" >&2; exit 2 ;; esac
JOGO_ABERTO="${JOGO_ABERTO:-SteamLaunch AppId=|reaper SteamLaunch|/proton waitforexitandrun|wineserver}"
if [ "$#" -eq 0 ] && [ -z "${LISTAR_O_WEBKIT:-}" ] && pgrep -f "$JOGO_ABERTO" > /dev/null 2>&1; then
  echo "rodar-a-suite: há jogo aberto; a suíte inteira espera o jogo fechar (com arquivos de teste, roda)" >&2; exit 3
fi
RAIZ_DO_TMP="${RAIZ_DO_TMP:-/tmp}"
find "$RAIZ_DO_TMP" -maxdepth 1 -name 'suite-*' -user "${USER:-$(id -un)}" -mmin +1440 -exec rm -rf --one-file-system {} + 2> /dev/null
PASTA="$(mktemp -d "$RAIZ_DO_TMP/suite-XXXXXX")" || exit 2

calar_os_portais() {
  local servicos="$PASTA/dados/dbus-1/services" nome
  mkdir -p "$servicos"; mkdir -m 700 "$PASTA/r"
  for nome in org.freedesktop.portal.Desktop org.freedesktop.portal.Documents \
      $(basename -s .service -a /usr/share/dbus-1/services/org.gtk.vfs.*.service 2> /dev/null); do
    printf '[D-BUS Service]\nName=%s\nExec=/bin/false\n' "$nome" > "$servicos/$nome.service"
  done
}

if [ "$#" -gt 0 ]; then printf '%s\n' "$@"; else find tests -name 'test_*.py'; fi | sort > "$PASTA/todos"
xargs -d '\n' grep -lE 'WebKit|hefesto_vivo|webview' < "$PASTA/todos" > "$PASTA/janela"
[ -z "${LISTAR_O_WEBKIT:-}" ] || { cat "$PASTA/janela"; rm -rf --one-file-system "$PASTA"; exit 0; }
grep -vxFf "$PASTA/janela" "$PASTA/todos" | split -l 25 -d -a 3 - "$PASTA/lote-"
split -l 1 -d -a 3 "$PASTA/janela" "$PASTA/lote-j"
calar_os_portais
inicio=$(date +%s)
find "$PASTA" -name 'lote-*' | sort | XDG_DATA_HOME="$PASTA/dados" XDG_RUNTIME_DIR="$PASTA/r" PYTHONPATH="$RAIZ/src" \
  dbus-run-session -- env -u XDG_DATA_HOME -u WAYLAND_DISPLAY GDK_BACKEND=x11 GIO_USE_VFS=local NO_AT_BRIDGE=1 xvfb-run -a -s "-screen 0 1280x1024x24" \
  xargs -P "$FAIXAS" -I{} bash "$RAIZ/scripts/rodar-a-suite.sh" --lote {} 2> "$PASTA/dbus.log"
rc=$?
times > "$PASTA/tempo"
passaram=$(cat "$PASTA"/lote-*.log | grep -oE '[0-9]+ passed' | awk '{s += $1} END {print s + 0}')
echo "$(wc -l < "$PASTA/todos") arquivos, $passaram testes verdes, $(($(date +%s) - inicio)) s; processamento: $(tail -1 "$PASTA/tempo")"
if [ "$rc" = 0 ]; then rm -rf --one-file-system "$PASTA"; else echo "logs em $PASTA"; fi
exit "$rc"
