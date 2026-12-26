#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2
PY="${HEFESTO_PY:-.venv/bin/python}"; [ -x "$PY" ] || PY="$(command -v python3)"
BIN="$(dirname "$PY")"

LISTA=(
  "ruff|$BIN/ruff check src tests"
  "mypy|$BIN/mypy src/hefesto_dualsense4unix"
  "shellcheck|ls install.sh uninstall.sh run.sh scripts/*.sh scripts/lib/*.sh | xargs -n 1 shellcheck -S error"
  "versao|$PY scripts/check_version_consistency.py"
  "empacotamento|bash scripts/check_packaging_parity.sh"
  "contrato-ipc|$PY scripts/check_contrato_ipc.py"
  "icones|bash scripts/gerar_icones.sh --check"
  "acentuacao|$PY scripts/validar-acentuacao.py --all"
  "glifos|$PY scripts/validar-glifos.py --all"
  "tela-citada|$PY scripts/check_a_tela_citada_existe.py"
  "arquivo-citado|$PY scripts/check_o_arquivo_citado_existe.py"
  "anonimato|bash scripts/check_anonymity.sh"
  "endereco-de-radio|$PY scripts/check_endereco_de_radio.py"
  "numero-de-serie|$PY scripts/check_numero_de_serie.py"
  "biblioteca-pessoal|$PY scripts/check_a_biblioteca_pessoal_fica_fora.py"
  "vocabulario-vedado|$PY scripts/check_o_vocabulario_vedado_fica_fora.py"
  "autoria|$PY scripts/check_autoria.py arvore"
  "sem-uso|$PY scripts/enxuto.py sem-uso"
  "fichas-de-mordida|$PY scripts/troca_de_area.py fichas"
  "mapa-da-bancada|$PY scripts/bancada/mapa.py conferir"
  "linguas|$PY scripts/linguas.py conferir"
)

case "${1:-}" in
  --listar) printf '%s\n' "${LISTA[@]}"; exit 0 ;;
  --so) shift; SO=" $* " ;;
  "") SO="" ;;
  *) echo "uso: scripts/portoes.sh [--listar | --so <nome>...]" >&2; exit 2 ;;
esac

ruim=0
saida="$(mktemp)"; trap 'rm -f "$saida"' EXIT
for linha in "${LISTA[@]}"; do
  nome="${linha%%|*}"
  [ -z "$SO" ] || case "$SO" in *" $nome "*) ;; *) continue ;; esac
  if PYTHONPATH=src bash -c "${linha#*|}" > "$saida" 2>&1; then
    echo "ok     $nome"
  else
    echo "FALHA  $nome"; tail -n 25 "$saida"; ruim=1
  fi
done
exit "$ruim"
