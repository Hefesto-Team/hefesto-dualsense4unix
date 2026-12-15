{ lib
, python3Packages
, fetchFromGitHub
, fetchurl
, gtk3
, webkitgtk_4_1
, libayatana-appindicator
, hidapi
, libnotify
, librsvg
, gettext
, gobject-introspection
, wrapGAppsHook3
, glib
, makeWrapper
, coreutils
, findutils
, gawk
, util-linux
, systemd
, bluez ? null
, wvkbd ? null
, bubblewrap
, passt
, xdg-dbus-proxy
}:

python3Packages.buildPythonApplication rec {
  pname = "hefesto-dualsense4unix";
  version = "0.9.5.7";
  pyproject = true;

  src = ../..;

  build-system = with python3Packages; [
    hatchling
    pydantic
    structlog
    rich
    platformdirs
    filelock
    numpy
  ];

  nativeBuildInputs = [
    wrapGAppsHook3
    gobject-introspection
    gettext
    makeWrapper
  ];

  buildInputs = [
    gtk3
    webkitgtk_4_1
    libayatana-appindicator
    hidapi
    libnotify
    librsvg
    glib
  ];

  preBuild = ''
    bash scripts/i18n_compile.sh
  '';

  dependencies =
    let
    hidapiUsb = python3Packages.buildPythonPackage {
      pname = "hidapi-usb";
      version = "0.3.3";
      pyproject = true;
      src = fetchurl {
        url = "https://files.pythonhosted.org/packages/46/42/1843cd065cf021727f3815030584dc78323119571d4947d6884d3d6e7a46/hidapi_usb-0.3.3.tar.gz";
        hash = "sha256-F7XYg8KRyrKsXMLdDnA6n853QGjaV1iEI3uWXgW4CnI=";
      };
      build-system = with python3Packages; [ setuptools wheel ];
      dependencies = with python3Packages; [ cffi ];
      postPatch = ''
        substituteInPlace hidapi.py \
          --replace-fail "library_paths = (" \
          "library_paths = ('${lib.getLib hidapi}/lib/libhidapi-hidraw.so.0',"
      '';
      pythonImportsCheck = [ "hidapi" ];
      doCheck = false;
    };
    pythonUinput = python3Packages.buildPythonPackage {
      pname = "python-uinput";
      version = "1.0.1";
      pyproject = true;
      src = python3Packages.fetchPypi {
        pname = "python-uinput";
        version = "1.0.1";
        hash = "sha256-hTaXNEtk31U31K4yum+88FFdUakBCRD11QGZWQOLbro=";
      };
      build-system = with python3Packages; [ setuptools wheel ];
      buildInputs = [ systemd ];
      env.NIX_LDFLAGS = "-rpath ${lib.getLib systemd}/lib";
      pythonImportsCheck = [ "uinput" ];
      doCheck = false;
    };
    in
    with python3Packages; [
    pygobject3
    pydantic
    typer
    textual
    rich
    evdev
    python-xlib
    structlog
    platformdirs
    filelock
    jeepney
    pyyaml
    numpy
    pythonUinput
    (python3Packages.buildPythonPackage rec {
      pname = "pydualsense";
      version = "0.7.5";
      pyproject = true;
      src = python3Packages.fetchPypi {
        inherit pname version;
        hash = "sha256-YgX8AJE4f8p7geKT3xlCD0Mlh1GcyHpBz4rEIqdwKgs=";
      };
      build-system = with python3Packages; [ poetry-core ];
      dependencies = [ hidapiUsb ];
      pythonImportsCheck = [ "pydualsense" ];
      doCheck = false;
    })
  ];

  postInstall = ''
    install -Dm644 assets/73-hefesto-ps5-controller.rules \
        $out/lib/udev/rules.d/73-hefesto-ps5-controller.rules
    install -Dm644 assets/71-uinput.rules \
        $out/lib/udev/rules.d/71-uinput.rules
    install -Dm644 assets/71-uhid.rules \
        $out/lib/udev/rules.d/71-uhid.rules
    install -Dm644 assets/72-ps5-controller-autosuspend.rules \
        $out/lib/udev/rules.d/72-ps5-controller-autosuspend.rules
    install -Dm644 assets/72-hefesto-touchpad-motion-uaccess.rules \
        $out/lib/udev/rules.d/72-hefesto-touchpad-motion-uaccess.rules
    install -Dm644 assets/76-dualsense-touchpad-libinput-ignore.rules \
        $out/lib/udev/rules.d/76-dualsense-touchpad-libinput-ignore.rules
    install -Dm644 assets/77-dualsense-leds.rules \
        $out/lib/udev/rules.d/77-dualsense-leds.rules
    install -Dm644 assets/78-dualsense-motion-not-joystick.rules \
        $out/lib/udev/rules.d/78-dualsense-motion-not-joystick.rules
    install -Dm644 assets/79-external-controller-leds.rules \
        $out/lib/udev/rules.d/79-external-controller-leds.rules
    install -Dm644 assets/80-motion-joydev-hide.rules \
        $out/lib/udev/rules.d/80-motion-joydev-hide.rules
    install -Dm644 assets/81-hefesto-usb-power.rules \
        $out/lib/udev/rules.d/81-hefesto-usb-power.rules
    install -Dm644 assets/81-hefesto-usb-host-power.rules \
        $out/lib/udev/rules.d/81-hefesto-usb-host-power.rules
    bash scripts/regra_do_pacote.sh assets/82-nintendo-pro-nosniff.rules \
        $out/lib/udev/rules.d $out/libexec/hefesto-dualsense4unix
    install -Dm644 assets/83-hefesto-bond-snapshot.rules \
        $out/lib/udev/rules.d/83-hefesto-bond-snapshot.rules
    install -Dm644 assets/84-nintendo-pro-variant.rules \
        $out/lib/udev/rules.d/84-nintendo-pro-variant.rules
    install -Dm644 assets/85-hefesto-o-cabo-assume.rules \
        $out/lib/udev/rules.d/85-hefesto-o-cabo-assume.rules
    install -Dm644 assets/hefesto-dualsense4unix.conf \
        $out/lib/modules-load.d/hefesto-dualsense4unix.conf

    install -Dm755 scripts/bt_nosniff_now.sh \
        $out/libexec/hefesto-dualsense4unix/bt_nosniff_now.sh
    install -Dm755 scripts/bt_active_mode.sh \
        $out/libexec/hefesto-dualsense4unix/bt_active_mode.sh
    install -Dm755 scripts/bt_bonds_snapshot.sh \
        $out/libexec/hefesto-dualsense4unix/bt_bonds_snapshot.sh
    install -Dm644 assets/systemd/hefesto-bt-bonds-snapshot.service \
        $out/lib/systemd/system/hefesto-bt-bonds-snapshot.service
    install -Dm644 assets/systemd/hefesto-bt-bonds-snapshot.timer \
        $out/lib/systemd/system/hefesto-bt-bonds-snapshot.timer
    substituteInPlace $out/lib/udev/rules.d/83-hefesto-bond-snapshot.rules \
        --replace-fail /usr/local/lib/hefesto-dualsense4unix \
                       $out/libexec/hefesto-dualsense4unix \
        --replace-fail /usr/bin/systemctl ${systemd}/bin/systemctl
    substituteInPlace $out/lib/systemd/system/hefesto-bt-bonds-snapshot.service \
        --replace-fail /usr/local/lib/hefesto-dualsense4unix \
                       $out/libexec/hefesto-dualsense4unix
    install -Dm755 src/hefesto_dualsense4unix/broker/hidraw_broker.py \
        $out/libexec/hefesto-dualsense4unix/hefesto-hidraw-broker
    substituteInPlace $out/libexec/hefesto-dualsense4unix/hefesto-hidraw-broker \
        --replace-fail "#!/usr/bin/python3" "#!${python3Packages.python.interpreter}"
    bash scripts/broker_do_pacote.sh $out/lib/systemd/system \
        $out/libexec/hefesto-dualsense4unix/hefesto-hidraw-broker
    sed -i "/^Environment=HEFESTO_BROKER_NO_NASCE_FECHADO=1/a Environment=HEFESTO_BROKER_LOGINCTL=${systemd}/bin/loginctl" \
        $out/lib/systemd/system/hefesto-hidraw-broker.service
    grep -q "^Environment=HEFESTO_BROKER_LOGINCTL=" $out/lib/systemd/system/hefesto-hidraw-broker.service
    wrapProgram $out/libexec/hefesto-dualsense4unix/bt_nosniff_now.sh \
        --prefix PATH : ${lib.makeBinPath ([ coreutils util-linux ] ++ lib.optional (bluez != null) bluez)}
    wrapProgram $out/libexec/hefesto-dualsense4unix/bt_active_mode.sh \
        --prefix PATH : ${lib.makeBinPath ([ coreutils findutils gawk util-linux systemd ] ++ lib.optional (bluez != null) bluez)}
    wrapProgram $out/libexec/hefesto-dualsense4unix/bt_bonds_snapshot.sh \
        --prefix PATH : ${lib.makeBinPath [ coreutils findutils gawk util-linux ]}

    python3 src/hefesto_dualsense4unix/utils/units_de_usuario.py \
        --assets assets --out $out/lib/systemd/user \
        --bin-dir $out/bin --python ${python3Packages.python.interpreter} > /dev/null
    sed -i "/^\[Service\]/a Environment=PYTHONPATH=$out/${python3Packages.python.sitePackages}:${python3Packages.makePythonPath dependencies}" \
        $out/lib/systemd/user/hefesto-dualsense4unix-presenca.service
    grep -q "^Environment=PYTHONPATH=" $out/lib/systemd/user/hefesto-dualsense4unix-presenca.service

    bash scripts/atalho_do_pacote.sh packaging/hefesto-dualsense4unix.desktop \
        $out/share/applications/hefesto-dualsense4unix.desktop \
        $out/bin/hefesto-dualsense4unix-gui > /dev/null
    install -Dm644 assets/appimage/Hefesto-Dualsense4Unix.png \
        $out/share/icons/hicolor/256x256/apps/hefesto.png
    install -Dm644 assets/appimage/Hefesto-Dualsense4Unix.png \
        $out/share/icons/hicolor/256x256/apps/hefesto-dualsense4unix.png
    install -Dm644 assets/simbolico/hefesto-dualsense4unix-symbolic.svg \
        $out/share/icons/hicolor/symbolic/apps/hefesto-dualsense4unix-symbolic.svg

    install -Dm755 scripts/doctor.sh \
        $out/share/hefesto-dualsense4unix/scripts/doctor.sh
    install -Dm755 scripts/bluez_config.sh \
        $out/share/hefesto-dualsense4unix/scripts/bluez_config.sh
    install -Dm755 scripts/disable_steam_input.sh \
        $out/share/hefesto-dualsense4unix/scripts/disable_steam_input.sh
    install -Dm755 scripts/fix_wireplumber_default_source.sh \
        $out/share/hefesto-dualsense4unix/scripts/fix_wireplumber_default_source.sh
    install -Dm755 scripts/install_snd_quirk.sh \
        $out/share/hefesto-dualsense4unix/scripts/install_snd_quirk.sh
    install -Dm755 scripts/install_ucm_dualsense.sh \
        $out/share/hefesto-dualsense4unix/scripts/install_ucm_dualsense.sh
    install -Dm644 -t $out/share/hefesto-dualsense4unix/ucm/ \
        assets/ucm/DualSense-gancho.conf \
        assets/ucm/DualSense-HiFi.conf

    if [ -d locale ]; then
      for lang_dir in locale/*/; do
        [ -d "$lang_dir" ] || continue
        lang="$(basename "$lang_dir")"
        mo="''${lang_dir}LC_MESSAGES/hefesto-dualsense4unix.mo"
        [ -f "$mo" ] && install -Dm644 "$mo" \
          "$out/share/locale/''${lang}/LC_MESSAGES/hefesto-dualsense4unix.mo"
      done
    fi
  '';

  preFixup = ''
    gappsWrapperArgs+=(
      --prefix LD_LIBRARY_PATH : "${lib.makeLibraryPath [ libayatana-appindicator hidapi ]}"
      ${lib.optionalString (wvkbd != null)
        ''--suffix PATH : "${lib.makeBinPath [ wvkbd ]}"''}
      --suffix PATH : "${lib.makeBinPath [ bubblewrap passt xdg-dbus-proxy ]}"
    )
  '';

  doCheck = false;

  meta = with lib; {
    description = "Linux adaptive trigger daemon for the PS5 DualSense controller (GTK3 GUI + CLI + TUI)";
    homepage = "https://github.com/Hefesto-Team/hefesto-dualsense4unix";
    license = licenses.gpl3Plus;
    platforms = platforms.linux;
    maintainers = [];
  };
}
