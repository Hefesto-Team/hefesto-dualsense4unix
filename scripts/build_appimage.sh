#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"

APPDIR_SRC="$HERE/assets/appimage"
WORK_DIR="$HERE/build/appimage"
PA_HOME="$HERE/build/appimage-home"
OUT_DIR="$HERE/dist/appimage"

PYTHON_DO_APPIMAGE="3.12.15"
APPIMAGETOOL_VERSAO="1.9.1"
PATCHELF_VERSAO="0.14.3"
RUNTIME_VERSAO="20251108"
PYTHON_APPIMAGE_VERSAO="1.4.7"
BASE_NOME="python${PYTHON_DO_APPIMAGE}-cp312-cp312-manylinux2014_x86_64.AppImage"
FONTES_FIXADAS=(
    "${BASE_NOME}|https://github.com/niess/python-appimage/releases/download/python3.12/${BASE_NOME}|a6a9bf619a3e21c5623be144d8ac4e458e1a5b5c133b1cc99b142d6e71b82c76"
    "appimagetool-${APPIMAGETOOL_VERSAO}-x86_64.AppImage|https://github.com/AppImage/appimagetool/releases/download/${APPIMAGETOOL_VERSAO}/appimagetool-x86_64.AppImage|ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"
    "patchelf-${PATCHELF_VERSAO}-x86_64.tar.gz|https://github.com/NixOS/patchelf/releases/download/${PATCHELF_VERSAO}/patchelf-${PATCHELF_VERSAO}-x86_64.tar.gz|aaf20a22dc6c23086c19272dcac5c7cfbcb2f1a8e8569fa37b7516f8b7763f87"
    "excludelist|https://raw.githubusercontent.com/probonopd/AppImages/15a64c20dc23a0154622ba25829364323903b6b5/excludelist|50db0f894f34b169c47a5cbc0c17dbab61e9edebca5bc8269a1e6ac1bf4bdad9"
    "runtime-${RUNTIME_VERSAO}-x86_64|https://github.com/AppImage/type2-runtime/releases/download/${RUNTIME_VERSAO}/runtime-x86_64|2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d"
)
FONTES_DIR="${HEFESTO_APPIMAGE_FONTES:-${XDG_CACHE_HOME:-$HOME/.cache}/hefesto-dualsense4unix/appimage-fontes}"

buscar_fonte() {
    local nome="$1" url="$2" esperado="$3" destino parcial achado
    destino="$FONTES_DIR/$nome"
    if [[ -f "$destino" ]] && [[ "$(sha256sum "$destino" | cut -d' ' -f1)" == "$esperado" ]]; then
        chmod 0755 "$destino"
        return 0
    fi
    mkdir -p "$FONTES_DIR"
    parcial="$destino.parcial"
    echo "[fonte] baixando $nome"
    if ! curl --fail --silent --show-error --location --retry 3 --output "$parcial" "$url"; then
        rm -f "$parcial"
        echo "erro: não consegui baixar $nome de $url" >&2
        echo "       se a peça saiu do ar, troque, em FONTES_FIXADAS, o endereço e o hash dessa peça pelos da nova" >&2
        exit 6
    fi
    achado="$(sha256sum "$parcial" | cut -d' ' -f1)"
    if [[ "$achado" != "$esperado" ]]; then
        rm -f "$parcial"
        echo "erro: o SHA256 de $nome não é o fixado" >&2
        echo "       fixado:  $esperado" >&2
        echo "       baixado: $achado" >&2
        exit 6
    fi
    chmod 0755 "$parcial"
    mv -f "$parcial" "$destino"
}

semear_a_casa_do_python_appimage() {
    local cache="$PA_HOME/.cache/python-appimage" ferramenta tmp
    rm -rf "$PA_HOME"
    mkdir -p "$cache/bin" "$cache/share"
    ferramenta="$FONTES_DIR/appimagetool-${APPIMAGETOOL_VERSAO}-x86_64.AppImage"
    tmp="$(mktemp -d)"
    cp "$ferramenta" "$tmp/appimagetool.AppImage"
    chmod +x "$tmp/appimagetool.AppImage"
    ( cd "$tmp" && ./appimagetool.AppImage --appimage-extract >/dev/null )
    cp -r "$tmp/squashfs-root" "$cache/bin/.appimagetool-${APPIMAGETOOL_VERSAO}.appdir.x86_64"
    tar -xzf "$FONTES_DIR/patchelf-${PATCHELF_VERSAO}-x86_64.tar.gz" -C "$tmp" ./bin/patchelf
    install -m 0755 "$tmp/bin/patchelf" "$cache/bin/patchelf"
    install -m 0664 "$FONTES_DIR/excludelist" "$cache/share/excludelist"
    rm -rf "$tmp"
}

conferir_que_o_python_appimage_le_a_casa() {
    local cache="$PA_HOME/.cache/python-appimage/bin" ferramenta patchelf
    ferramenta="$(HOME="$PA_HOME" python-appimage -a "$APPIMAGETOOL_VERSAO" which appimagetool)"
    patchelf="$(HOME="$PA_HOME" python-appimage which patchelf)"
    if [[ "$ferramenta" != "$cache/.appimagetool-${APPIMAGETOOL_VERSAO}.appdir.x86_64/AppRun" ]] \
            || [[ "$patchelf" != "$cache/patchelf" ]]; then
        echo "erro: o python-appimage instalado não lê as peças fixadas da casa semeada" >&2
        echo "       appimagetool: ${ferramenta:-nenhum}" >&2
        echo "       patchelf:     ${patchelf:-nenhum}" >&2
        echo "       o script foi medido com o python-appimage ${PYTHON_APPIMAGE_VERSAO}: pip install python-appimage==${PYTHON_APPIMAGE_VERSAO}" >&2
        exit 7
    fi
    echo "[ok] o python-appimage lê as peças fixadas"
}

buscar_as_fontes() {
    local linha
    for linha in "${FONTES_FIXADAS[@]}"; do
        IFS='|' read -r _nome _url _sha <<<"$linha"
        buscar_fonte "$_nome" "$_url" "$_sha"
    done
}

if [[ "${1:-}" == "--so-as-fontes" ]]; then
    buscar_as_fontes
    semear_a_casa_do_python_appimage
    echo "[ok] as fontes do AppImage conferem com o SHA256 fixado"
    exit 0
fi

if ! command -v python-appimage >/dev/null 2>&1; then
    echo "erro: python-appimage não instalado. Execute:"
    echo "  pip install python-appimage==${PYTHON_APPIMAGE_VERSAO}"
    exit 2
fi

if [[ ! -f "$APPDIR_SRC/Hefesto-Dualsense4Unix.png" ]]; then
    echo "erro: PNG do icone ausente em $APPDIR_SRC/Hefesto-Dualsense4Unix.png"
    echo "       (o repo distribui o PNG real; verifique o checkout)"
    exit 3
fi

buscar_as_fontes
semear_a_casa_do_python_appimage
conferir_que_o_python_appimage_le_a_casa

if [[ ! -d "$HERE/src/hefesto_dualsense4unix/locale" ]] \
        || [[ -z "$(ls "$HERE/src/hefesto_dualsense4unix/locale" 2>/dev/null)" ]]; then
    echo "[i18n] catalogos .mo ausentes — compilando do po/..."
    bash "$HERE/scripts/i18n_compile.sh"
fi

if ! ls "$HERE/dist"/hefesto_dualsense4unix-*.whl >/dev/null 2>&1; then
    echo "[2/4] Nenhum wheel em dist/. Buildando..."
    python -m build --wheel
fi

rm -rf "$WORK_DIR"
mkdir -p "$WORK_DIR"
cp -r "$APPDIR_SRC/." "$WORK_DIR/"
chmod +x "$WORK_DIR/entrypoint.sh"

install -Dm755 -t "$WORK_DIR/usr/share/hefesto-dualsense4unix/scripts/" \
    "$HERE/scripts/doctor.sh" \
    "$HERE/scripts/bluez_config.sh" \
    "$HERE/scripts/disable_steam_input.sh" \
    "$HERE/scripts/fix_wireplumber_default_source.sh" \
    "$HERE/scripts/install_snd_quirk.sh"
install -Dm644 -t "$WORK_DIR/usr/share/hefesto-dualsense4unix/assets/wireplumber/" \
    "$HERE"/assets/wireplumber/*

install -Dm755 -t "$WORK_DIR/usr/share/hefesto-dualsense4unix/scripts/" \
    "$HERE/scripts/o_basico.py" \
    "$HERE/scripts/identidade_do_vpad.py"
install -Dm755 -t "$WORK_DIR/usr/share/hefesto-dualsense4unix/scripts/ensaios/" \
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
install -Dm644 -t "$WORK_DIR/usr/share/hefesto-dualsense4unix/scripts/sondas/" \
    "$HERE/scripts/sondas/nucleo-por-processo.bt" \
    "$HERE/scripts/sondas/trava-por-pad.bt" \
    "$HERE/scripts/sondas/uhid-raw-request.bt"

WHEEL=$(ls -t "$HERE/dist"/hefesto_dualsense4unix-*.whl | head -1)
cat > "$WORK_DIR/requirements.txt" <<EOF
${WHEEL}[emulation,cosmic]
EOF

mkdir -p "$OUT_DIR"
VERSION=$(python3 - <<'EOF'
import sys
try:
    import tomllib
except ImportError:
    import tomli as tomllib
with open("pyproject.toml", "rb") as f:
    data = tomllib.load(f)
print(data["project"]["version"])
EOF
)
OUT_FILE="$OUT_DIR/Hefesto-Dualsense4Unix-${VERSION}-x86_64.AppImage"
echo "Versão detectada: ${VERSION}"

echo "[3/4] Gerando AppImage com Python ${PYTHON_DO_APPIMAGE}..."
mkdir -p "$HERE/build"
cd "$HERE/build"
HOME="$PA_HOME" python-appimage -a "$APPIMAGETOOL_VERSAO" build app \
    --base-image "$FONTES_DIR/$BASE_NOME" \
    --name "Hefesto-Dualsense4Unix" \
    "$WORK_DIR" \
    --extra-data "$WORK_DIR/usr" \
    --no-packaging

cd "$HERE"
APPDIR_PRONTO="$HERE/build/Hefesto-Dualsense4Unix-x86_64"
python3 scripts/release/fontes_de_terceiros.py appimage "$APPDIR_PRONTO"
install -Dm644 "$APPDIR_PRONTO/usr/share/doc/hefesto-dualsense4unix/FONTES-DE-TERCEIROS.txt" "$HERE/dist/fontes/appimage.txt"
chmod -R a+rX "$APPDIR_PRONTO"
APPIMAGETOOL="$PA_HOME/.cache/python-appimage/bin/.appimagetool-${APPIMAGETOOL_VERSAO}.appdir.x86_64/AppRun"
ARCH=x86_64 "$APPIMAGETOOL" \
    --no-appstream --runtime-file "$FONTES_DIR/runtime-${RUNTIME_VERSAO}-x86_64" "$APPDIR_PRONTO" "$OUT_FILE"
rm -rf "$APPDIR_PRONTO"

if [[ -f "$OUT_FILE" ]]; then
    chmod +x "$OUT_FILE"

    _prod_dir="usr/share/hefesto-dualsense4unix/scripts"
    _prod_tmp="$(mktemp -d)"
    if ( cd "$_prod_tmp" && "$OUT_FILE" --appimage-extract "$_prod_dir/*" ) \
            >/dev/null 2>&1; then
        _prod_faltam=()
        for _prod in doctor.sh bluez_config.sh disable_steam_input.sh \
                     fix_wireplumber_default_source.sh install_snd_quirk.sh; do
            [[ -f "$_prod_tmp/squashfs-root/$_prod_dir/$_prod" ]] \
                || _prod_faltam+=("$_prod")
        done
        if [[ "${#_prod_faltam[@]}" -gt 0 ]]; then
            echo "erro: o AppImage NÃO leva ${#_prod_faltam[@]} script(s) do produto:" >&2
            printf '       %s\n' "${_prod_faltam[@]}" >&2
            echo "       Eles foram postos em $WORK_DIR/$_prod_dir e não" >&2
            echo "       chegaram ao bundle — o python-appimage descartou a pasta." >&2
            echo "       Sem eles, 'doctor --fix' responde 'não encontrado — pulado'" >&2
            echo "       nas três curas que ele delega a script." >&2
            rm -rf "$_prod_tmp"
            exit 5
        fi
        echo "[ok] os cinco scripts do produto viajam em $_prod_dir"
    else
        echo "aviso: não consegui abrir o AppImage para conferir os cinco scripts" >&2
        echo "       do produto (--appimage-extract falhou). NÃO é prova de que" >&2
        echo "       faltam — é prova de que não medi." >&2
    fi
    rm -rf "$_prod_tmp"

    echo "[4/4] AppImage pronto:"
    ls -lh "$OUT_FILE"
    echo ""
    echo "Teste: $OUT_FILE version"
else
    echo "aviso: arquivo final não encontrado; veja logs do python-appimage."
    exit 4
fi
