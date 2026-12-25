#!/usr/bin/env bash
# shellcheck shell=bash

python_do_sistema() {
    if [[ -x /usr/bin/python3 ]]; then
        printf '/usr/bin/python3\n'
    else
        printf 'python3\n'
    fi
}

_versao_da_venv() {
    local venv="$1" achado pasta
    achado="$(sed -n 's/^version\(_info\)\{0,1\}[[:space:]]*=[[:space:]]*\([0-9][0-9]*\.[0-9][0-9]*\).*/\2/p' \
        "${venv}/pyvenv.cfg" | head -n 1)"
    if [[ -z "${achado}" ]]; then
        for pasta in "${venv}"/lib/python[0-9]*.[0-9]*; do
            [[ -d "${pasta}" ]] && achado="${pasta##*/python}"
        done
    fi
    printf '%s\n' "${achado}"
}

venv_fora_do_sistema() {
    local venv="$1" sistema="$2" casa
    [[ "${sistema}" == /usr/bin/python3 && -r "${venv}/pyvenv.cfg" ]] || return 1
    casa="$(sed -n 's/^home[[:space:]]*=[[:space:]]*//p' "${venv}/pyvenv.cfg" | head -n 1)"
    [[ -n "${casa}" && "${casa}" != /usr/bin ]] || return 1
    printf 'a .venv foi criada com um Python que não é o do sistema (%s)\n' "${casa}"
}

venv_aberta_ao_sistema() {
    local venv="$1"
    [[ -r "${venv}/pyvenv.cfg" ]] || return 1
    grep -qiE '^include-system-site-packages[[:space:]]*=[[:space:]]*true' "${venv}/pyvenv.cfg" || return 1
    printf 'a .venv enxerga todos os pacotes de Python do sistema, e não só o gi e o cairo\n'
}

ligar_o_sistema_na_venv() {
    local venv="$1" python="$2" origem="${3:-}" site
    [[ -d "${venv}" ]] || return 1
    "${python}" -I -c '
import importlib.util, os, sys
venv, origem = sys.argv[1], sys.argv[2]
sistema = os.path.join(venv, "sistema")
os.makedirs(sistema, exist_ok=True)
for nome in ("gi", "cairo"):
    if origem:
        alvo = os.path.join(origem, nome)
    else:
        achado = importlib.util.find_spec(nome)
        if achado is None or not achado.submodule_search_locations:
            print("falta", nome)
            continue
        alvo = list(achado.submodule_search_locations)[0]
    link = os.path.join(sistema, nome)
    if os.path.realpath(os.path.dirname(alvo)) == os.path.realpath(sistema):
        continue
    if os.path.islink(link) and os.readlink(link) == alvo:
        continue
    if os.path.lexists(link):
        os.remove(link)
    os.symlink(alvo, link)
    print("ligado", nome)
' "${venv}" "${origem}" || return 1
    for site in "${venv}"/lib/python[0-9]*/site-packages; do
        [[ -d "${site}" ]] && printf '../../../sistema\n' > "${site}/hefesto_do_sistema.pth"
    done
    return 0
}

_nomes_do_dito() {
    local verbo="$1" linha nomes=""
    while read -r linha; do
        if [[ "${linha}" == "${verbo} "* ]]; then
            nomes+="${nomes:+ }${linha#"${verbo} "}"
        fi
    done <<< "$2"
    printf '%s' "${nomes}"
}

criar_a_venv() {
    local copias=()
    if [[ "${1:-}" == --copies ]]; then
        copias=(--copies)
        shift
    fi
    local venv="$1" python="$2" origem="${3:-}" dito falta
    "${python}" -m venv ${copias[@]+"${copias[@]}"} "${venv}" || return 1
    dito="$(ligar_o_sistema_na_venv "${venv}" "${python}" "${origem}")" || return 1
    falta="$(_nomes_do_dito falta "${dito}")"
    [[ -z "${falta}" ]] || printf 'a .venv nasce sem %s: o Python do sistema (%s) não o tem — instale o pacote dele e rode de novo\n' \
        "${falta}" "${python}" >&2
    return 0
}

rodar_na_venv_fechada() {
    local venv="$1"
    shift
    "${venv}/bin/python" -I -c '
import os, runpy, sys
casa = os.path.realpath(sys.prefix) + os.sep
sys.path[:] = [p for p in sys.path if "-packages" not in p or os.path.realpath(p).startswith(casa)]
runpy.run_module(sys.argv.pop(1), run_name="__main__", alter_sys=True)
' "$@"
}

fechar_a_venv() {
    local venv="$1" python="$2"
    ligar_o_sistema_na_venv "${venv}" "${python}" >/dev/null || return 1
    sed -i -E 's/^(include-system-site-packages[[:space:]]*=[[:space:]]*)true/\1false/I' "${venv}/pyvenv.cfg"
}

trocar_a_venv() {
    local nova="$1" lugar="$2" python="$3" velha
    velha="$(mktemp -d "${nova}-velha.XXXXXX")" || return 1
    "${python}" -I -c '
import os, sys
nova, lugar, velha = sys.argv[1:]
arquivos = [e.path for e in os.scandir(os.path.join(nova, "bin")) if e.is_file(follow_symlinks=False)]
for arquivo in [*arquivos, os.path.join(nova, "pyvenv.cfg")]:
    with open(arquivo, "rb") as aberto:
        antes = aberto.read()
    if b"\0" not in antes and os.fsencode(nova) in antes:
        with open(arquivo, "wb") as aberto:
            aberto.write(antes.replace(os.fsencode(nova), os.fsencode(lugar)))
if os.path.lexists(lugar):
    os.rename(lugar, velha)
try:
    os.rename(nova, lugar)
except OSError:
    if os.path.lexists(velha):
        os.rename(velha, lugar)
    raise
' "${nova}" "${lugar}" "${velha}/venv" || { rmdir "${velha}"; return 1; }
    rm -rf -- "${velha}" || printf 'a .venv nova está no lugar, mas sobrou da antiga o que não se apaga: %s\n' "${velha}" >&2
}

venv_doente() {
    local venv="$1" sistema="$2" casa versao_do_sistema
    [[ -d "${venv}" ]] || return 1
    if [[ ! -r "${venv}/pyvenv.cfg" ]]; then
        printf 'a .venv não tem o pyvenv.cfg (ficou pela metade)\n'
        return 0
    fi
    if ! "${venv}/bin/python" -c '' >/dev/null 2>&1; then
        printf 'o python da .venv não roda (o link sumiu ou ficou pela metade)\n'
        return 0
    fi
    versao_do_sistema="$("${sistema}" -c 'import sys;print("%d.%d"%sys.version_info[:2])' 2>/dev/null || true)"
    casa="$(_versao_da_venv "${venv}")"
    if [[ -n "${versao_do_sistema}" && -n "${casa}" && "${casa}" != "${versao_do_sistema}" ]]; then
        printf 'a .venv é do Python %s, e o sistema agora está no %s\n' "${casa}" "${versao_do_sistema}"
        return 0
    fi
    return 1
}

venv_condicao_da_partida() {
    local venv="$1" sistema="$2" partida="$3" ping="$4" motivo
    if [[ ! -d "${venv}" ]]; then
        motivo="a .venv não está em ${venv} (a pasta do clone mudou de lugar ou foi apagada)"
    elif ! motivo="$(venv_doente "${venv}" "${sistema}")"; then
        "${sistema}" -I "${partida}" limpar >/dev/null 2>&1 || true
        return 0
    fi
    "${sistema}" -I "${partida}" gravar "${motivo}" >/dev/null 2>&1 || true
    "${sistema}" -I "${ping}" >/dev/null 2>&1 || true
    return 1
}

instalar_as_travas() {
    local pip="$1" travas="$2" nasceu="$3" registro="$4"
    [[ "${nasceu}" == "1" && -r "${travas}" ]] || return 0
    "${pip}" install --disable-pip-version-check --no-deps -r "${travas}" > "${registro}" 2>&1
}
