#!/usr/bin/env bash
set -euo pipefail

REGRA="${1:-}"
DESTINO="${2:-}"
ROTEIROS="${3:-}"

if [[ -z "${REGRA}" || -z "${DESTINO}" || -z "${ROTEIROS}" ]]; then
    echo "uso: bash scripts/regra_do_pacote.sh REGRA DIRETORIO_DAS_REGRAS PASTA_DOS_ROTEIROS" >&2
    exit 2
fi
if [[ ! "${ROTEIROS}" =~ ^/[A-Za-z0-9_./+-]+$ ]]; then
    echo "ERRO: a pasta dos roteiros tem de ser um caminho absoluto simples: ${ROTEIROS}" >&2
    exit 2
fi
[[ -f "${REGRA}" ]] || { echo "ERRO: regra ausente: ${REGRA}" >&2; exit 1; }

CAMINHO_DO_INSTALL="/usr/local/lib/hefesto-dualsense4unix"
if ! grep -qF "${CAMINHO_DO_INSTALL}/" "${REGRA}"; then
    echo "ERRO: ${REGRA} não roda nenhum roteiro de ${CAMINHO_DO_INSTALL}" >&2
    exit 1
fi

mkdir -p "${DESTINO}"
SAIDA="${DESTINO}/${REGRA##*/}"
_parcial="${SAIDA}.parcial"
sed "s|${CAMINHO_DO_INSTALL}/|${ROTEIROS%/}/|g" "${REGRA}" > "${_parcial}"
if grep -qF "${CAMINHO_DO_INSTALL}/" "${_parcial}"; then
    rm -f "${_parcial}"
    echo "ERRO: a regra do pacote ainda aponta para ${CAMINHO_DO_INSTALL}" >&2
    exit 1
fi
chmod 644 "${_parcial}"
mv -f "${_parcial}" "${SAIDA}"
