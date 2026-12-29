#!/usr/bin/env bash
set -uo pipefail
SEM_PROCESSO="NÃO MEDIDO: o lote morreu por falta de processo na máquina"
MARCAS_DA_FALTA="fork: retry|fork: .*(temporariamente indisponível|temporarily unavailable)|unable to start watchdog thread|can't start new thread"
LINHA_DE_PONTOS='^([.sxXFE]+)( *\[ *[0-9]+%\]|Fatal Python error.*)?$'
BATIDAS_NO_TETO="${HEFESTO_BATIDAS_NO_TETO:-/sys/fs/cgroup/user.slice/user-$UID.slice/pids.events}"
LOTE_NO_AR=""; [ "${1:-}" != --lote ] || LOTE_NO_AR="${2:-}"

ler_a_queda() {
  local LC_ALL=C arquivo linha pontos
  CAIRAM=() MARCA="" REPROVADOS=0
  for arquivo in "$1.erros" "$1.log"; do
    [ -f "$arquivo" ] || continue
    while IFS= read -r linha || [ -n "$linha" ]; do
      case "$linha" in "FAILED "* | "ERROR "*) CAIRAM+=("$linha") ;; esac
      if [ -z "$MARCA" ] && [[ $linha =~ $MARCAS_DA_FALTA ]]; then MARCA=${BASH_REMATCH[0]}; fi
      if [[ $linha =~ $LINHA_DE_PONTOS ]]; then pontos=${BASH_REMATCH[1]//[!FE]/}; REPROVADOS=$((REPROVADOS + ${#pontos})); fi
    done < "$arquivo"
  done
}

contar_as_batidas() {
  local chave valor
  BATIDAS=0
  [ -r "$BATIDAS_NO_TETO" ] || return 0
  while read -r chave valor; do [ "$chave" != max ] || BATIDAS=$valor; done < "$BATIDAS_NO_TETO"
}

dizer_a_falta() {
  local dito="$SEM_PROCESSO ($MARCA); $REPROVADOS teste(s) reprovado(s) até ali"
  if [ -n "$LOTE_NO_AR" ] && [ -n "${O_PAI_SOMA:-}" ]; then echo "$dito" > "$LOTE_NO_AR.sem-processo"; return 0; fi
  echo "$dito"; return 75
}

nomear_os_lotes_mortos() {
  local dito linhas
  for dito in "$PASTA"/lote-*.sem-processo; do
    [ -f "$dito" ] || continue
    MORTOS=$((MORTOS + 1))
    mapfile -t linhas < "$dito"; printf '%s\n' "${linhas[@]}"
    mapfile -t linhas < "${dito%.sem-processo}"; printf '  sem medida: %s\n' "${linhas[@]}"
  done
}

ao_sair() {
  local saiu=$? erros=()
  if [ -n "${ERROS_DO_LOTE:-}" ]; then
    exec 2>&3
    mapfile -t erros < "$ERROS_DO_LOTE"; [ "${#erros[@]}" = 0 ] || printf '%s\n' "${erros[@]}" >&2
  fi
  if [ "$saiu" = 254 ]; then
    [ "${RC_DOS_LOTES:-0}" = 0 ] || exit "$RC_DOS_LOTES"
    ler_a_queda "${LOTE_NO_AR:-/dev/null}"
    [ "${#CAIRAM[@]}" = 0 ] || { printf '%s\n' "FALHA $LOTE_NO_AR.log (código 254)" "${CAIRAM[@]}"; exit 1; }
    MARCA=${MARCA:-o fork do rodador}
    dizer_a_falta; exit $?
  fi
  [ -z "${ERROS_DO_LOTE:-}" ] || rm -f "$ERROS_DO_LOTE"
  [ -z "${TMP_DO_LOTE:-}" ] || rm -rf --one-file-system "$TMP_DO_LOTE"
}
trap ao_sair EXIT

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ" || exit 2
PY="${HEFESTO_PY:-$RAIZ/.venv/bin/python}"; [ -x "$PY" ] || PY="$(command -v python3)"
FAIXAS="${FAIXAS:-4}"
PESOS="$RAIZ/docs/data/pesos-da-suite.csv"

PLUGIN_DO_LOTE='import os
MARCA = os.environ.pop("MARCA_DO_LOTE", "")
CONTA = os.environ.pop("CONTA_DO_LOTE", "")
PESAR = os.environ.pop("GRAVAR_OS_PESOS", "")
SEGUNDOS = {}
PARCIAL = []
for nome in ("PULADOS_EM", "PULADOS_DA_ILHA", "RAIZ_DA_ILHA", "O_PAI_SOMA"):
    os.environ.pop(nome, None)
AQUI = os.getcwd()
RAIZ = [AQUI]
def pytest_configure(config):
    RAIZ[0] = str(config.rootpath)
def pytest_runtest_logstart(nodeid, location):
    if MARCA:
        with open(MARCA, "w", encoding="utf-8") as f:
            f.write(nodeid)
def anotar(sufixo, no, *mais):
    if not CONTA:
        return
    arquivo, dois, resto = no.partition("::")
    caminho = os.path.normpath(os.path.join(RAIZ[0], arquivo))
    if os.path.isfile(caminho):
        perto = os.path.relpath(caminho, AQUI)
        no = (caminho if perto.startswith("..") else perto) + dois + resto
    with open(CONTA + sufixo, "a", encoding="utf-8", errors="replace") as f:
        f.write("\t".join([no, *mais]) + "\n")
def razao(report):
    texto = report.longrepr[2] if isinstance(report.longrepr, tuple) else str(report.longrepr)
    return " ".join(texto.removeprefix("Skipped: ").split())[:200]
def pytest_collectreport(report):
    if report.skipped:
        anotar(".pulados.tsv", report.nodeid, razao(report))
def pytest_deselected(items):
    PARCIAL.extend(items)
def pytest_sessionfinish(session):
    if PARCIAL or any("::" in pedido for pedido in session.config.args):
        return
    for arquivo, segundos in SEGUNDOS.items():
        anotar(".pesos", arquivo, f"{segundos:.1f}")
def pytest_runtest_logreport(report):
    if PESAR:
        arquivo = report.nodeid.partition("::")[0]
        SEGUNDOS[arquivo] = SEGUNDOS.get(arquivo, 0) + report.duration
    if report.skipped and not hasattr(report, "wasxfail"):
        anotar(".pulados.tsv", report.nodeid, razao(report))
    elif report.when == "call" or report.failed:
        anotar(".rodados", report.nodeid)'

processamento_da_arvore() {
  cat /proc/[0-9]*/stat 2> /dev/null | awk -v raiz="$1" -v hz="$(getconf CLK_TCK)" '
    { s = $0; sub(/^[^ ]+ \(.*\) /, "", s); split(s, f, " "); pai[$1] = f[2]; cpu[$1] = f[12] + f[13] + f[14] + f[15] }
    END { em[raiz] = 1; for (mudou = 1; mudou;) { mudou = 0; for (p in pai) if (!(p in em) && (pai[p] in em)) { em[p] = 1; mudou = 1 } }
          for (p in em) t += cpu[p]; printf "%d\n", t / hz }'
}

vigiar() {
  local pid="$1" corte="$2" cpu inicio=$SECONDS
  while sleep 1 && kill -0 "$pid" 2> /dev/null; do
    cpu=$(processamento_da_arvore "$pid")
    if [ "$cpu" -ge "$teto" ]; then echo "pelo teto de $teto s de processamento" > "$corte"
    elif [ $((SECONDS - inicio)) -ge "$relogio" ]; then echo "pelo relógio de $relogio s, parado com $cpu s de processamento" > "$corte"
    else continue; fi
    cortar_o_grupo "$pid"; return
  done
}

cortar_o_grupo() {
  local espera=10
  kill -TERM -- "-$1" 2> /dev/null || return 0
  while [ "$espera" -gt 0 ]; do sleep 1; kill -0 -- "-$1" 2> /dev/null || return 0; espera=$((espera - 1)); done
  kill -KILL -- "-$1" 2> /dev/null
}

os_argumentos() {
  local linha palavras
  ARGUMENTOS=()
  while read -r linha || [ -n "$linha" ]; do
    case "$linha" in *::*) ARGUMENTOS+=("$linha") ;; *) read -r -a palavras <<< "$linha"; ARGUMENTOS+=(${palavras[@]+"${palavras[@]}"}) ;; esac
  done < "$1"
}

entregar_a_ilha() {
  [ -s "$1.pulados.tsv" ] && [ -n "${PULADOS_DA_ILHA:-}" ] && [ "${RAIZ_DA_ILHA:-}" = "$RAIZ" ] || return 0
  awk -F'\t' -v py="$PY" -v leva="$PULADOS_DA_ILHA" -v fica="$1.ficam" '
    index($2, "sem novos privilégios") == 1 { print py "\t" $0 >> leva; next } { print > fica }' "$1.pulados.tsv"
  rm -f "$1.pulados.tsv"; [ ! -f "$1.ficam" ] || mv "$1.ficam" "$1.pulados.tsv"
}

nao_medidos() {
  cat "$@" 2> /dev/null | awk -F'\t' 'index($2, "não se aplica") != 1 && !visto[$1]++ { print "NÃO MEDIDO " $1 " (" $2 ")" }'
}

guardar_a_conta() {
  local casa="$RAIZ/docs/process/ferramentas-da-leva/vaga-remota.sh"
  if [ -n "${PULADOS_EM:-}" ]; then
    [ ! -f "$lote.pulados.tsv" ] || cp "$lote.pulados.tsv" "$PULADOS_EM/${lote##*/}.tsv"
  elif [ -f "$casa" ]; then
    VEZ_REMOTA='' VEZ_SEM_REMOTA=1 bash "$casa" --guardar-pulados "$lote" "$PY" > /dev/null 2>&1
  fi
  rm -f "$lote.rodados"
}

pytest_vigiado() {
  local vigia rc
  rm -f "$lote.corte" "$lote.marca"
  mkdir -p "$tmp/.marca" && printf '%s\n' "$PLUGIN_DO_LOTE" > "$tmp/.marca/hefesto_marca_do_lote.py"
  os_argumentos "$1"
  TMPDIR="$tmp" MARCA_DO_LOTE="$lote.marca" CONTA_DO_LOTE="$lote" PYTHONPATH="$tmp/.marca${PYTHONPATH:+:$PYTHONPATH}" \
    setsid -w "$PY" -m pytest -q -p no:cacheprovider -p hefesto_marca_do_lote "${@:3}" ${ARGUMENTOS[@]+"${ARGUMENTOS[@]}"} > "$2" 2>&1 3>&- &
  PYTEST_DO_LOTE=$!
  vigiar "$PYTEST_DO_LOTE" "$lote.corte" > /dev/null 2>&1 3>&- &
  vigia=$!
  wait "$PYTEST_DO_LOTE"; rc=$?
  if [ -s "$lote.corte" ]; then wait "$vigia"; rc=124; else kill "$vigia" 2> /dev/null; wait "$vigia" 2> /dev/null; fi
  PYTEST_DO_LOTE=
  return "$rc"
}

partir_por_peso() {
  local pesos="$PESOS"
  [ -f "$pesos" ] || pesos=/dev/null
  LC_ALL=C awk -F, -v raiz="$RAIZ/" -v pasta="$PASTA" -v k="$1" '
    function arquivo(no) { sub(/::.*/, "", no); return index(no, raiz) == 1 ? substr(no, length(raiz) + 1) : no }
    function pesa(a) { return a in peso ? peso[a] : maior }
    function ordenar(v, p, n,   i, j, x) {
      for (i = 2; i <= n; i++) { x = v[i]; for (j = i - 1; j > 0 && p[v[j]] < p[x]; j--) v[j + 1] = v[j]; v[j + 1] = x }
    }
    BEGIN { maior = 1 }
    FILENAME == ARGV[1] { if ($2 > 0) { peso[$1] = $2 + 0; if (peso[$1] > maior) maior = peso[$1] } next }
    FILENAME == ARGV[2] { janela[$0]; next }
    { a = arquivo($0) }
    $0 in janela { lotes++; sai[lotes] = lotes; carga[lotes] = pesa(a); nos[lotes] = $0 "\n"; next }
    { if (!(a in dele)) { fila[++n] = a; cada[a] = pesa(a) } dele[a] = dele[a] $0 "\n" }
    END {
      if (k < 1) k = 1
      ordenar(fila, cada, n)
      for (cabe = !n; !cabe; k++) {
        cabe = 1
        for (i = 1; i <= k; i++) { monte[i] = 0; leva[i] = "" }
        for (i = 1; i <= n; i++) {
          leve = 1
          for (j = 2; j <= k; j++) if (monte[j] < monte[leve]) leve = j
          monte[leve] += cada[fila[i]]; leva[leve] = leva[leve] dele[fila[i]]
          if (monte[leve] > maior) cabe = 0
        }
      }
      for (i = 1; i < k && n; i++) if (monte[i]) { lotes++; sai[lotes] = lotes; carga[lotes] = monte[i]; nos[lotes] = leva[i] }
      ordenar(sai, carga, lotes)
      for (i = 1; i <= lotes; i++) {
        nome = sprintf("lote-%03d", i - 1); corpo = nos[sai[i]]
        printf "%s", corpo > (pasta "/" nome); close(pasta "/" nome)
        gsub(/\n/, " ", corpo); sub(/ $/, "", corpo)
        printf "%s\t%d\t%s\n", nome, carga[sai[i]], corpo
      }
    }' "$pesos" "$PASTA/janela" "$PASTA/todos"
}

gravar_os_pesos() {
  [ -f "$PESOS" ] || echo "arquivo,segundos" > "$PESOS"
  cat "$PASTA"/lote-*.pesos > "$PASTA/pesos" 2> /dev/null || return 0
  { echo "arquivo,segundos"
    LC_ALL=C awk -F '[,\t]' '
      FILENAME == ARGV[1] { s = int($2 + 0.5); if (s < 1) s = 1; if (s > peso[$1]) peso[$1] = s; next }
      FNR > 1 && !($1 in peso) { peso[$1] = $2 }
      END { for (a in peso) if ((getline linha < a) >= 0) print a "," peso[a] }' "$PASTA/pesos" "$PESOS" | LC_ALL=C sort
  } > "$PASTA/tabela" && cp "$PASTA/tabela" "$PESOS"
}

os_que_cairam_passam() {
  grep -aoE '^(FAILED|ERROR) [^ []+' "$lote.log" | cut -d' ' -f2 | awk '!visto[$0]++' > "$lote.outra-vez"
  [ -s "$lote.outra-vez" ] && pytest_vigiado "$lote.outra-vez" "$lote.segunda.txt" || return 1
  sed 's/^/INSTÁVEL, passou na segunda vez: /' "$lote.outra-vez"
}

sem_processo() {
  ler_a_queda "$lote"
  [ "${#CAIRAM[@]}" = 0 ] || return 1
  contar_as_batidas
  if [ -z "$MARCA" ] && [ "$rc" -gt 128 ] && [ "$BATIDAS" -gt "$batidas" ]; then
    MARCA="morto por sinal, código $rc, com o teto de tarefas do usuário batido durante o lote"
  fi
  [ -n "$MARCA" ]
}

rodar_um() {
  local lote="$1" rc batidas tmp="${1/lote-/t}" teto="${HEFESTO_TETO_DO_LOTE_S:-600}" relogio
  relogio="${HEFESTO_RELOGIO_DO_LOTE_S:-$((teto * 4))}"
  if [ "${#tmp}" -le 20 ]; then mkdir -p "$tmp"; else tmp=$(mktemp -d /tmp/l.XXXXXX) || return 2; fi
  TMP_DO_LOTE=$tmp
  ERROS_DO_LOTE="$lote.erros"; exec 3>&2 2> "$ERROS_DO_LOTE"
  trap '[ -z "${PYTEST_DO_LOTE:-}" ] || cortar_o_grupo "$PYTEST_DO_LOTE"; exit 143' TERM INT
  rm -f "$lote.pulados.tsv" "$lote.rodados" "$lote.sem-processo"
  contar_as_batidas; batidas=$BATIDAS
  pytest_vigiado "$lote" "$lote.log"
  rc=$?
  if [ "$rc" = 1 ] && os_que_cairam_passam; then
    rc=0
    if grep -aqE '^!+ stopping after [0-9]+ failures' "$lote.log"; then
      pytest_vigiado "$lote" "$lote.log" --maxfail=0
      rc=$?
      [ "$rc" != 1 ] || ! os_que_cairam_passam || rc=0
    fi
  fi
  if [ "$rc" = 124 ]; then
    guardar_a_conta
    rm -rf --one-file-system "$tmp"
    echo "CORTADO $(cat "$lote.corte"), antes do resumo: $lote.log"
    echo "testes reprovados até o corte: $(grep -aoE '^[.sxFE]+' "$lote.log" | tr -cd 'FE' | wc -c); parou em: $(cat "$lote.marca" 2> /dev/null) $(grep -aoE '\[ *[0-9]+%\]' "$lote.log" | tail -n 1)"
    rm -f "$lote.corte" "$lote.marca"
    return 1
  fi
  rm -rf --one-file-system "$tmp"; rm -f "$lote.corte" "$lote.marca"
  if [ "$rc" != 0 ] && [ "$rc" != 5 ] && sem_processo; then
    rm -f "$lote.pulados.tsv" "$lote.rodados"
    dizer_a_falta; return
  fi
  entregar_a_ilha "$lote"
  guardar_a_conta
  [ "$rc" = 0 ] || [ "$rc" = 5 ] || { echo "FALHA $lote.log (código $rc)"; grep -am40 '^E ' "$lote.log" | cut -c1-300; grep -aE '^(FAILED|ERROR) ' "$lote.log" || grep -am1 -B6 -A14 'Fatal Python error' "$lote.log" || tail -n 15 "$lote.log"; [ -n "${PULADOS_EM:-}${O_PAI_SOMA:-}" ] || nao_medidos "$lote.pulados.tsv"; return 1; }
  [ -z "${PULADOS_EM:-}${O_PAI_SOMA:-}" ] || return 0
  ! nao_medidos "$lote.pulados.tsv" | grep . || return 75
}
if [ "${1:-}" = --lote ]; then rodar_um "$2"; exit; fi
if [ "${1:-}" = --plugin ]; then printf '%s\n' "$PLUGIN_DO_LOTE"; exit; fi
TUDO="${SUITE_INTEIRA:-}"
if [ "${1:-}" = --tudo ] && [ "$#" -eq 1 ]; then TUDO=1; shift; fi
case "${1:-}" in -*) echo "uso: scripts/rodar-a-suite.sh <arquivo de teste...> | --tudo" >&2; exit 2 ;; esac
if [ "$#" -eq 0 ] && [ -z "$TUDO" ] && [ -z "${LISTAR_O_WEBKIT:-}" ]; then
  echo "rodar-a-suite: sem arquivo de teste, nada roda; a suíte inteira pede --tudo (ou SUITE_INTEIRA=1)" >&2; exit 2
fi
if [ "$#" -eq 0 ] && [ -z "${LISTAR_O_WEBKIT:-}${LISTAR_A_SUITE:-}${LISTAR_OS_LOTES:-}" ] && bash "$RAIZ/scripts/jogo-aberto.sh"; then
  echo "rodar-a-suite: há jogo aberto; a suíte inteira espera o jogo fechar (com arquivos de teste, roda)" >&2; exit 3
fi
VEZ="${VEZ_DA_SUITE:-$RAIZ/docs/process/ferramentas-da-leva/vez-do-pytest.sh}"
if [ "$#" -gt 0 ] && [ -f "$VEZ" ] && [ -z "${VEZ_COM_AS_VAGAS:-}${LISTAR_O_WEBKIT:-}${LISTAR_A_SUITE:-}${LISTAR_OS_LOTES:-}" ] && ! readlink "/proc/$$/fd/9" 2> /dev/null | grep -q '/vaga-[0-9]*$'; then
  exec bash "$VEZ" bash scripts/rodar-a-suite.sh "$@"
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

if [ "$#" -gt 0 ]; then printf '%s\n' "$@"; else find tests -name 'test_*.py'; fi | LC_ALL=C sort > "$PASTA/todos"
xargs -d '\n' grep -lE 'WebKit|hefesto_vivo|webview' < "$PASTA/todos" > "$PASTA/janela" 2> /dev/null
grep '::' "$PASTA/todos" | while IFS= read -r no; do ! grep -qE 'WebKit|hefesto_vivo|webview' "${no%%::*}" || printf '%s\n' "$no"; done >> "$PASTA/janela"
[ -z "${LISTAR_A_SUITE:-}" ] || { cat "$PASTA/todos"; rm -rf --one-file-system "$PASTA"; exit 0; }
[ -z "${LISTAR_O_WEBKIT:-}" ] || { cat "$PASTA/janela"; rm -rf --one-file-system "$PASTA"; exit 0; }
partir_por_peso "$([ "$#" -gt 0 ] && echo 1 || echo "$FAIXAS")" > "$PASTA/partilha" || { echo "rodar-a-suite: a partilha dos lotes falhou" >&2; rm -rf --one-file-system "$PASTA"; exit 2; }
[ -z "${LISTAR_OS_LOTES:-}" ] || { cat "$PASTA/partilha"; rm -rf --one-file-system "$PASTA"; exit 0; }
calar_os_portais
inicio=$(date +%s)
find "$PASTA" -name 'lote-*' | sort | XDG_DATA_HOME="$PASTA/dados" XDG_RUNTIME_DIR="$PASTA/r" PYTHONPATH="$RAIZ/src" \
  dbus-run-session -- env -u XDG_DATA_HOME -u WAYLAND_DISPLAY GDK_BACKEND=x11 GIO_USE_VFS=local NO_AT_BRIDGE=1 xvfb-run -a -s "-screen 0 1280x1024x24" \
  env O_PAI_SOMA=1 xargs -P "$FAIXAS" -I{} bash "$RAIZ/scripts/rodar-a-suite.sh" --lote {} 2> "$PASTA/dbus.log"
rc=$?
RC_DOS_LOTES=$rc
MORTOS=0; nomear_os_lotes_mortos
[ "$MORTOS" = 0 ] || [ "$rc" != 0 ] || rc=75
case "$rc" in 0 | 75 | 123) ;; *)
  if LC_ALL=C grep -aqE "Cannot fork|$MARCAS_DA_FALTA" "$PASTA/dbus.log" && ! cat "$PASTA"/lote-*.log 2> /dev/null | grep -aqE '^(FAILED|ERROR) '; then
    echo "$SEM_PROCESSO (o fork de quem abre a tela dos lotes)"; sed 's/^/  sem medida: /' "$PASTA/todos"; rc=75
  fi ;;
esac
times > "$PASTA/tempo"
passaram=$(cat "$PASTA"/lote-*.log | grep -aoE '[0-9]+ passed' | awk '{s += $1} END {print s + 0}')
sem_medida=0
if [ -z "${PULADOS_EM:-}" ]; then
  nao_medidos "$PASTA"/lote-*.pulados.tsv > "$PASTA/nao-medidos"
  cat "$PASTA/nao-medidos"; sem_medida=$(wc -l < "$PASTA/nao-medidos")
fi
quantos=""; [ "$sem_medida" = 0 ] || quantos="$sem_medida não medidos, "
echo "$(wc -l < "$PASTA/todos") arquivos, $passaram testes verdes, $quantos$(($(date +%s) - inicio)) s; processamento: $(tail -1 "$PASTA/tempo")"
[ "$rc" != 0 ] || [ -z "${GRAVAR_OS_PESOS:-}" ] || gravar_os_pesos
if [ "$rc" = 0 ] && [ "$#" -gt 0 ]; then
  if [ "$sem_medida" != 0 ]; then
    rc=75
  elif [ "$passaram" = 0 ] && [ ! -s "${PULADOS_DA_ILHA:-/dev/null}" ] && ! cat "$PASTA"/lote-*.pulados.tsv 2> /dev/null | grep -q . \
      && ! grep -qE '[0-9]+ (xfailed|xpassed)' "$PASTA"/lote-*.log; then
    echo "NÃO MEDIDO: nenhum teste rodou nos arquivos pedidos"; rc=75
  fi
fi
if [ "$rc" = 0 ] || [ "$rc" = 75 ]; then rm -rf --one-file-system "$PASTA"; else echo "logs em $PASTA"; fi
exit "$rc"
