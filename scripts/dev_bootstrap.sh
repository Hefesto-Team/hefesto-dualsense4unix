#!/usr/bin/env bash
set -euo pipefail
AQUI="${BASH_SOURCE[0]%/*}"
[[ "$AQUI" == "${BASH_SOURCE[0]}" ]] && AQUI=.
RAIZ="$(cd "$AQUI/.." && pwd)"

WITH_TRAY=0
SEM_PERGUNTAR=0
for arg in "$@"; do
    case "$arg" in
        --with-tray) WITH_TRAY=1 ;;
        --sem-perguntar) SEM_PERGUNTAR=1 ;;
        *) echo "aviso: argumento desconhecido ignorado: $arg" ;;
    esac
done

GERENTE=""
OS_RELEASE="${HEFESTO_DUALSENSE4UNIX_OS_RELEASE:-/etc/os-release}"
if [[ -r "$OS_RELEASE" ]]; then
    # shellcheck source=/dev/null
    DISTRO="$(. "$OS_RELEASE" && echo " ${ID:-} ${ID_LIKE:-} ")"
    case "$DISTRO" in
        *" debian "* | *" ubuntu "*) GERENTE="apt" ;;
        *" arch "*) GERENTE="pacman" ;;
        *" fedora "* | *" rhel "*) GERENTE="dnf" ;;
    esac
fi

FALTAM=()
faltando() {
    local presente="$1" apt="$2" dnf="$3" pacman="$4"
    if eval "$presente" >/dev/null 2>&1; then
        return
    fi
    case "$GERENTE" in
        pacman) FALTAM+=("$pacman") ;;
        dnf) FALTAM+=("$dnf") ;;
        *) FALTAM+=("$apt") ;;
    esac
}

echo "[1/4] conferindo as bibliotecas do sistema..."
faltando "pkg-config --exists hidapi-hidraw" "libhidapi-dev libhidapi-hidraw0" hidapi-devel hidapi
faltando "pkg-config --exists libudev" libudev-dev systemd-devel systemd-libs
faltando "pkg-config --exists xi" libxi-dev libXi-devel libxi
if [[ "$WITH_TRAY" == "1" ]]; then
    faltando "command -v pkg-config" pkg-config pkgconf-pkg-config pkgconf
    faltando "pkg-config --exists gobject-introspection-1.0" libgirepository1.0-dev gobject-introspection-devel gobject-introspection
    faltando "pkg-config --exists cairo" libcairo2-dev cairo-devel cairo
    faltando "pkg-config --exists python3" python3-dev python3-devel python
    faltando "python3 -I -c 'import gi'" python3-gi python3-gobject python-gobject
    faltando "command -v Xvfb" xvfb xorg-x11-server-Xvfb xorg-server-xvfb
    faltando "command -v xdotool" xdotool xdotool xdotool
    faltando "command -v convert" imagemagick ImageMagick imagemagick
fi
if (( ${#FALTAM[@]} )); then
    case "$GERENTE" in
        pacman) COMANDO="sudo pacman -S --needed" ;;
        dnf) COMANDO="sudo dnf install" ;;
        apt) COMANDO="sudo apt install" ;;
        *) COMANDO="" ;;
    esac
    if [[ -n "$COMANDO" ]]; then
        echo "      faltam bibliotecas; para instalá-las, se quiser: $COMANDO ${FALTAM[*]}"
    else
        echo "      faltam bibliotecas (nomes do Debian), a instalar pelo gerenciador da sua distribuição: ${FALTAM[*]}"
    fi
    if [[ "$SEM_PERGUNTAR" == "1" ]]; then
        echo "erro: com --sem-perguntar, o que falta no sistema para aqui: ${COMANDO:-instale} ${FALTAM[*]}" >&2
        exit 1
    fi
fi

echo "[2/4] criando virtualenv..."
# shellcheck source=scripts/lib/saude_da_venv.sh
. "${RAIZ}/scripts/lib/saude_da_venv.sh"
VENV_ABERTA=0
if ! venv_doente "${RAIZ}/.venv" python3 >/dev/null && venv_aberta_ao_sistema "${RAIZ}/.venv"; then
    VENV_ABERTA=1
    pip() { rodar_na_venv_fechada "${RAIZ}/.venv" pip "$@"; }
else
    criar_a_venv "${RAIZ}/.venv" python3
fi
# shellcheck disable=SC1091
. "${RAIZ}/.venv/bin/activate"

echo "[3/4] instalando Hefesto - DualSense4Unix em modo dev..."
EXTRAS="dev,emulation"
[[ "$WITH_TRAY" == "1" ]] && EXTRAS="$EXTRAS,tray"
pip install --upgrade pip
pip install -c "${RAIZ}/constraints.txt" -c "${RAIZ}/travas-python.txt" -e "${RAIZ}[$EXTRAS]"
[[ "$VENV_ABERTA" == "0" ]] || fechar_a_venv "${RAIZ}/.venv" python3

if git -C "$RAIZ" rev-parse --git-dir >/dev/null 2>&1; then
    if [[ -z "$(git -C "$RAIZ" config --get core.hooksPath || true)" ]]; then
        git -C "$RAIZ" config --local core.hooksPath scripts/hooks
        echo "      ganchos ligados: o commit se conserta sozinho, e o envio roda python3 scripts/conferir.py"
    else
        echo "      ganchos: esta máquina já tem os seus (core.hooksPath); nada mudou"
    fi
fi

echo "[4/4] próximo passo: HEFESTO_NA_TELA=1 ./run.sh --dev abre a janela com um controle simulado, num lar provisório;"
echo "      o ./scripts/install_udev.sh só é preciso para usar um controle de verdade."
echo "Bootstrap concluído."
