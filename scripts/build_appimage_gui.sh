#!/usr/bin/env bash
# build_appimage_gui.sh — Gera AppImage com GUI GTK3 bundlada via appimagetool +
# linuxdeploy-plugin-gtk. Alternativa ao build_appimage.sh (CLI-only).
#
# FEAT-APPIMAGE-GUI-WITH-GTK-01 (#33) — v3.1.0+. A versão CLI-only do
# build_appimage.sh continua valida e mais leve (~30 MB). Esta versão GUI
# bundlada gera AppImage de ~150-200 MB que roda em qualquer distro sem
# precisar instalar GTK3/PyGObject via apt.
#
# Pré-requisitos:
#   - tools baixadas em build/appimage-gui-tools/ (appimagetool, linuxdeploy,
#     linuxdeploy-plugin-gtk.sh)
#   - python3.12 disponível
#   - python3-gi + gir1.2-gtk-3.0 + gir1.2-ayatanaappindicator3-0.1 instalados
#     no host (necessários para bundlar as libs e typelibs corretamente)
#
# Uso:
#   bash scripts/build_appimage_gui.sh
#
# Saída: dist/appimage/Hefesto-Dualsense4Unix-<version>-gui-x86_64.AppImage

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"

TOOLS_DIR="$HERE/build/appimage-gui-tools"
APPDIR="$HERE/build/appimage-gui/AppDir"
OUT_DIR="$HERE/dist/appimage"

VERSION=$(python3 - <<'EOF'
import tomllib
print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])
EOF
)

# Valida ferramentas
for tool in appimagetool linuxdeploy linuxdeploy-plugin-gtk.sh; do
    if [[ ! -x "$TOOLS_DIR/$tool" ]]; then
        echo "erro: $tool ausente em $TOOLS_DIR"
        echo "Baixe via:"
        echo "  mkdir -p build/appimage-gui-tools && cd build/appimage-gui-tools"
        echo "  wget https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage -O appimagetool && chmod +x appimagetool"
        echo "  wget https://github.com/linuxdeploy/linuxdeploy/releases/download/continuous/linuxdeploy-x86_64.AppImage -O linuxdeploy && chmod +x linuxdeploy"
        echo "  wget https://raw.githubusercontent.com/linuxdeploy/linuxdeploy-plugin-gtk/master/linuxdeploy-plugin-gtk.sh && chmod +x linuxdeploy-plugin-gtk.sh"
        exit 2
    fi
done

# FEAT-I18N-CATALOGS-01 (v3.4.0): compila .mo antes do pip install -e .
# para que o package locale/ seja embarcado via candidate path #5.
if [[ ! -d "$HERE/src/hefesto_dualsense4unix/locale" ]] \
        || [[ -z "$(ls "$HERE/src/hefesto_dualsense4unix/locale" 2>/dev/null)" ]]; then
    echo "[i18n] catalogos .mo ausentes — compilando do po/..."
    bash "$HERE/scripts/i18n_compile.sh"
fi

echo "[1/6] Limpando build anterior..."
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin"
mkdir -p "$APPDIR/usr/share/applications"
mkdir -p "$APPDIR/usr/share/icons/hicolor/256x256/apps"
mkdir -p "$APPDIR/usr/share/locale"
mkdir -p "$APPDIR/usr/share/metainfo"
mkdir -p "$OUT_DIR"

echo "[2/6] Copiando .desktop + icon..."
cp "$HERE/assets/appimage/Hefesto-Dualsense4Unix.png" \
   "$APPDIR/usr/share/icons/hicolor/256x256/apps/hefesto-dualsense4unix.png"
cp "$HERE/assets/appimage/Hefesto-Dualsense4Unix.png" "$APPDIR/hefesto-dualsense4unix.png"

cat > "$APPDIR/usr/share/applications/hefesto-dualsense4unix.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Hefesto - DualSense4Unix
GenericName=DualSense Controller
Comment=Daemon de gatilhos adaptativos para DualSense no Linux
Exec=hefesto-dualsense4unix-gui
Icon=hefesto-dualsense4unix
Categories=Settings;HardwareSettings;
Terminal=false
StartupNotify=true
StartupWMClass=Hefesto-Dualsense4Unix
DESKTOP
cp "$APPDIR/usr/share/applications/hefesto-dualsense4unix.desktop" "$APPDIR/hefesto-dualsense4unix.desktop"

echo "[3/6] Criando venv embarcada no AppDir (com system-site-packages para gi)..."
python3.12 -m venv --system-site-packages "$APPDIR/usr"
"$APPDIR/usr/bin/python3" -m pip install --quiet --upgrade pip
# As chaves em "${HERE}" não são estilo: sem elas o shell lê "$HERE[...]" como
# indice de array (shellcheck SC1087) e o portao de shellcheck reprova. O texto
# produzido e identico -- o colchete continua sendo literal para o pip.
"$APPDIR/usr/bin/pip" install --quiet "${HERE}[emulation,cosmic,tray]"

# Copia catalogos .mo para AppDir/usr/share/locale/ — gettext acha via
# XDG_DATA_DIRS exportado no AppRun (candidate path #3 do utils/i18n.py).
# Redundante com candidate #5 (package locale) mas barato e explicito.
if [[ -d "$HERE/locale" ]]; then
    cp -r "$HERE/locale"/. "$APPDIR/usr/share/locale/"
fi

# Glyphs SVG dos botoes (aba Status): NAO vao no wheel; o resolvedor de
# button_glyph.py procura em sys.prefix/share/hefesto-dualsense4unix/glyphs.
# Espelha o módulo hefesto do manifest Flatpak. Sem isto a aba Status abre
# sem os icones de botao no AppImage GUI.
if [[ -d "$HERE/assets/glyphs" ]]; then
    install -Dm644 -t "$APPDIR/usr/share/hefesto-dualsense4unix/glyphs/" \
        "$HERE/assets/glyphs/"*.svg
fi

# FIX-APPIMAGE-PRESET-SEED-01: presets default para a semeadura runtime
# (profiles/loader.py procura em sys.prefix/share/.../assets/profiles_default;
# sem esta cópia o AppImage nunca semeia coop_local/ficticio07_nativo/etc.).
if [[ -d "$HERE/assets/profiles_default" ]]; then
    install -Dm644 -t \
        "$APPDIR/usr/share/hefesto-dualsense4unix/assets/profiles_default/" \
        "$HERE/assets/profiles_default/"*.json
fi

# PERFIS-SAO-PERFIS-01 (06/09): os oito gêneros saíram de profiles_default para
# assets/estilos_de_jogo/ — não são perfil, são Estilo de Jogo (decisão dela).
# Eles NÃO são semeados; o loader lê esta pasta só para comparar antes de tirar
# da lista um gênero já semeado. Sem a cópia, a migração recua por não ter com
# o que comparar e as oito linhas ficam na aba Perfis.
if [[ -d "$HERE/assets/estilos_de_jogo" ]]; then
    install -Dm644 -t \
        "$APPDIR/usr/share/hefesto-dualsense4unix/assets/estilos_de_jogo/" \
        "$HERE/assets/estilos_de_jogo/"*.json
fi

# OS CINCO SCRIPTS QUE O PRODUTO EXECUTA (25/08/2026, BG-04). Até aqui só o
# .deb os levava (build_deb.sh:234): quem instalava por AppImage apertava
# "Deixar tudo pronto" ou o botão do microfone e recebia "Script do WirePlumber
# não encontrado", com um único conselho — rodar um ./install.sh que não existe
# na máquina de quem não clonou o repositório. Quem consome cada um está
# escrito no manifesto do Flatpak, dono único dessa lista.
#
# A METADE QUE ESTÁ AQUI E A METADE QUE FALTA, dito de frente: dentro do bundle
# este diretório é $APPDIR/usr/share/hefesto-dualsense4unix/scripts, e
# BASES_DE_INSTALACAO (app/actions/daemon_actions.py) NÃO o conhece — ela
# conhece a raiz do checkout, /app/share (Flatpak), /usr/share e
# /usr/local/share, e nenhuma delas é o AppDir. Levar os arquivos é condição
# NECESSÁRIA e não suficiente: enquanto o consumidor não olhar para
# `sys.prefix/share/hefesto-dualsense4unix`, o botão continua sem achar. A
# lacuna está DECLARADA em _PRODSCRIPT_LACUNAS_HOJE, em
# scripts/check_packaging_parity.sh, e o portão reprova quando ela caducar.
install -Dm755 -t "$APPDIR/usr/share/hefesto-dualsense4unix/scripts/" \
    "$HERE/scripts/doctor.sh" \
    "$HERE/scripts/bluez_config.sh" \
    "$HERE/scripts/disable_steam_input.sh" \
    "$HERE/scripts/fix_wireplumber_default_source.sh" \
    "$HERE/scripts/install_snd_quirk.sh"

# O PROTOCOLO DO BÁSICO (O-BASICO-MEDIDO-01, 28/09/2026): o comando do básico
# acha o `scripts/o_basico.py` pelas mesmas bases do doctor, e ele roda os
# ensaios de `scripts/ensaios/` (e o que eles importam) e as sondas de
# `scripts/sondas/`. Vale para ele a mesma metade que falta aos cinco acima:
# levar é condição necessária, e o AppDir ainda não é uma das bases.
install -Dm755 -t "$APPDIR/usr/share/hefesto-dualsense4unix/scripts/" \
    "$HERE/scripts/o_basico.py" \
    "$HERE/scripts/identidade_do_vpad.py"
install -Dm755 -t "$APPDIR/usr/share/hefesto-dualsense4unix/scripts/ensaios/" \
    "$HERE/scripts/ensaios/a_entrada_que_nasce_sozinha.py" \
    "$HERE/scripts/ensaios/audio_por_transporte.py" \
    "$HERE/scripts/ensaios/comum.py" \
    "$HERE/scripts/ensaios/entrada_em_repouso.py" \
    "$HERE/scripts/ensaios/escrita_pelo_broker.py" \
    "$HERE/scripts/ensaios/giro_e_buraco.py" \
    "$HERE/scripts/ensaios/imu_no_cabo.py" \
    "$HERE/scripts/ensaios/microfone_no_cabo.py" \
    "$HERE/scripts/ensaios/o_caminho_do_mic_no_cabo.py" \
    "$HERE/scripts/ensaios/o_jogo_para_de_ver_o_giro.py" \
    "$HERE/scripts/ensaios/os_endpoints_de_haptica.py" \
    "$HERE/scripts/ensaios/os_nos_de_som_por_controle.py" \
    "$HERE/scripts/ensaios/quem_e_quem.py" \
    "$HERE/scripts/ensaios/taxa_no_hidraw.py"
install -Dm644 -t "$APPDIR/usr/share/hefesto-dualsense4unix/scripts/sondas/" \
    "$HERE/scripts/sondas/nucleo-por-processo.bt" \
    "$HERE/scripts/sondas/trava-por-pad.bt" \
    "$HERE/scripts/sondas/uhid-raw-request.bt"

echo "[4/6] Criando AppRun (entrypoint da GUI)..."
cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/bash
# AppRun do Hefesto - DualSense4Unix GUI AppImage.
# Resolve paths relativos ao próprio bundle e exporta as envs que GTK/PyGObject
# precisam para encontrar typelibs, gdk-pixbuf loaders, etc.

HERE="$(dirname "$(readlink -f "${0}")")"

# Python bundlado + pacote Hefesto
export PATH="${HERE}/usr/bin:${PATH}"

# GTK + GdkPixbuf + GObject Introspection paths
export GI_TYPELIB_PATH="${HERE}/usr/lib/girepository-1.0:${HERE}/usr/lib/x86_64-linux-gnu/girepository-1.0:${GI_TYPELIB_PATH:-}"
export GDK_PIXBUF_MODULE_FILE="${HERE}/usr/lib/x86_64-linux-gnu/gdk-pixbuf-2.0/2.10.0/loaders.cache"
export GDK_PIXBUF_MODULEDIR="${HERE}/usr/lib/x86_64-linux-gnu/gdk-pixbuf-2.0/2.10.0/loaders"
export XDG_DATA_DIRS="${HERE}/usr/share:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"

# Detect CLI-only vs GUI args
if [[ $# -eq 0 ]] || [[ "$1" == "--gui" ]]; then
    [[ "${1:-}" == "--gui" ]] && shift
    exec "${HERE}/usr/bin/hefesto-dualsense4unix-gui" "$@"
fi

# Subcomando CLI direto
exec "${HERE}/usr/bin/hefesto-dualsense4unix" "$@"
APPRUN
chmod +x "$APPDIR/AppRun"

echo "[5/6] Bundling GTK3 + dependências via linuxdeploy-plugin-gtk..."
export DEPLOY_GTK_VERSION=3
"$TOOLS_DIR/linuxdeploy" --appdir "$APPDIR" \
    --plugin gtk \
    --desktop-file "$APPDIR/usr/share/applications/hefesto-dualsense4unix.desktop" \
    --icon-file "$APPDIR/usr/share/icons/hicolor/256x256/apps/hefesto-dualsense4unix.png" \
    || { echo "erro: linuxdeploy falhou"; exit 3; }

echo "[6/6] Gerando AppImage final via appimagetool..."
ARCH=x86_64 "$TOOLS_DIR/appimagetool" --no-appstream \
    "$APPDIR" \
    "$OUT_DIR/Hefesto-Dualsense4Unix-${VERSION}-gui-x86_64.AppImage" \
    || { echo "erro: appimagetool falhou"; exit 4; }

echo ""
echo "AppImage GUI gerado:"
ls -lh "$OUT_DIR/Hefesto-Dualsense4Unix-${VERSION}-gui-x86_64.AppImage"
echo ""
echo "Teste com:"
echo "  $OUT_DIR/Hefesto-Dualsense4Unix-${VERSION}-gui-x86_64.AppImage --gui"
echo "Ou versão (CLI):"
echo "  $OUT_DIR/Hefesto-Dualsense4Unix-${VERSION}-gui-x86_64.AppImage version"
