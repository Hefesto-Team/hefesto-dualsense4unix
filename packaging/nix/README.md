# Nix flake — hefesto-dualsense4unix

Pacote Nix oficial para usuários NixOS / nix-darwin / nix em qualquer
distro Linux (comunitario, mantido junto ao source do projeto).

## Uso rapido

```bash
# Direto do GitHub, sem clonar:
nix run github:Hefesto-Team/hefesto-dualsense4unix -- version

# Ou GUI:
nix run github:Hefesto-Team/hefesto-dualsense4unix#gui

# Instalar no perfil do usuario:
nix profile install github:Hefesto-Team/hefesto-dualsense4unix
```

## Build local

```bash
git clone https://github.com/Hefesto-Team/hefesto-dualsense4unix
cd hefesto-dualsense4unix

# Build do pacote:
nix build .#default

# Smoke test:
./result/bin/hefesto-dualsense4unix version
./result/bin/hefesto-dualsense4unix-gui
```

## Dev shell (com Python + pytest + ruff + mypy)

```bash
nix develop
# Dentro do shell:
python3 -m venv .venv
.venv/bin/pip install -e .[dev]
.venv/bin/pytest tests/unit -q
```

## NixOS — configuração do sistema

Adicionar ao `configuration.nix` ou `flake.nix` da maquina:

```nix
{
  inputs.hefesto.url = "github:Hefesto-Team/hefesto-dualsense4unix";

  outputs = { self, nixpkgs, hefesto, ... }: {
    nixosConfigurations.minha-maquina = nixpkgs.lib.nixosSystem {
      system = "x86_64-linux";
      modules = [
        ({ pkgs, ... }: {
          environment.systemPackages = [
            hefesto.packages.${pkgs.system}.default
          ];

          # Habilita udev rules + carrega uinput.
          services.udev.packages = [
            hefesto.packages.${pkgs.system}.default
          ];
          boot.kernelModules = [ "uinput" ];
          # (o módulo da seção seguinte faz isto e mais: leva os alvos das regras
          # 82 e 83 e o snapshot dos bonds do Bluetooth)

          # Habilita o servico systemd user.
          systemd.user.services.hefesto-dualsense4unix = {
            description = "Hefesto - DualSense4Unix daemon";
            wantedBy = [ "default.target" ];
            serviceConfig = {
              ExecStart = "${hefesto.packages.${pkgs.system}.default}/bin/hefesto-dualsense4unix daemon start --foreground";
              Restart = "on-failure";
            };
          };
        })
      ];
    };
  };
}
```

## NixOS — o módulo (regras udev, alvos das regras e snapshot dos bonds)

As regras udev 82 e 83 chamam alvos no host (`/usr/local/lib/hefesto-dualsense4unix/…`
e `/usr/bin/systemctl`) que o Nix não tem. O pacote leva os alvos dentro do
store e reescreve o caminho das regras para eles; o módulo liga o que o NixOS
precisa para valer na máquina:

```nix
{
  inputs.hefesto.url = "github:Hefesto-Team/hefesto-dualsense4unix";

  outputs = { self, nixpkgs, hefesto, ... }: {
    nixosConfigurations.minha-maquina = nixpkgs.lib.nixosSystem {
      system = "x86_64-linux";
      modules = [
        hefesto.nixosModules.default
        { services.hefesto-dualsense4unix.enable = true; }
      ];
    };
  };
}
```

O módulo registra as regras (`services.udev.packages`), a unidade do snapshot dos
bonds e o timer da unidade (`systemd.packages`), os módulos `uinput` e `uhid` e o
diretório `/var/lib/hefesto-dualsense4unix`. O daemon e a interface seguem sendo
do perfil de quem usa.

**Os módulos de kernel patchados não entram no NixOS.** O NixOS não tem DKMS, e
o módulo Nix não os constrói: os pacotes `assets/dkms/hid-playstation`,
`hid-nintendo`, `rtw88-usb` e `usb-f-hid` ficam de fora. O que isso custa no
`usb-f-hid` (14/10/2026): o `usb_f_hid` de fábrica responde o GET_REPORT dos
pads USB virtuais com 64 bytes e sem o pacote vazio, e o jogo no Proton espera
5 s por pedido de feature. O `doctor` diz `[FAIL]` sem a marca
`/sys/module/usb_f_hid/parameters/get_report_sized`. A cura no Nix seria um
`boot.extraModulePackages` com o fonte de `assets/dkms/usb-f-hid/`, ainda não
escrito.

## home-manager — configuração do usuário

```nix
{ pkgs, ... }: {
  home.packages = [
    inputs.hefesto.packages.${pkgs.system}.default
  ];

  systemd.user.services.hefesto-dualsense4unix = {
    Unit.Description = "Hefesto - DualSense4Unix daemon";
    Install.WantedBy = [ "default.target" ];
    Service = {
      ExecStart = "${inputs.hefesto.packages.${pkgs.system}.default}/bin/hefesto-dualsense4unix daemon start --foreground";
      Restart = "on-failure";
    };
  };
}
```

## Dependências nixpkgs

Resolvidas automaticamente pela deriv (`packaging/nix/package.nix`):

| nixpkgs attr | Para que serve |
|---|---|
| `python3` | Runtime Python |
| `python3Packages.pygobject3` | GUI bindings |
| `gtk3` | Toolkit GUI |
| `libayatana-appindicator` | Tray icon |
| `hidapi` | I/O hidraw |
| `libnotify` | D-Bus notifications |
| `gettext` | Compila .mo no preBuild |
| `wrapGAppsHook3` + `gobject-introspection` | wrap binário com GI_TYPELIB_PATH |

`pydualsense` (sem pacote em nixpkgs) eh declarado inline na deriv
via `python3Packages.buildPythonPackage` + `fetchPypi`.

## Atualização de versão

1. Bump `version = "3.4.0"` em `packaging/nix/package.nix`.
2. Se mudou a versão do `pydualsense` no PyPI, atualizar o `hash` (o PyPI publica o
   sha256 em hexa de cada arquivo; `nix hash convert --hash-algo sha256 --to sri <hexa>`
   o põe na forma que o `package.nix` usa).
3. Commit + push.

## Limitações conhecidas

- Sem submissao a nixpkgs oficial ainda; aguarda saida de Alpha (v4.0).
- Wayland backend `wlrctl` não bundlado; usuário instala via
  `environment.systemPackages = [ pkgs.wlrctl ];`.
- Os roteiros do rádio que a regra 82 roda como root (`bt_active_mode.sh`,
  `bt_nosniff_now.sh`) refazem o `PATH` para `/usr/sbin:/usr/bin:/sbin:/bin`
  e se reabrem por `/bin/bash`; no NixOS isso anula o `wrapProgram`, e a
  regra acha o roteiro, mas ele pode não achar as ferramentas.

Reportar bugs em <https://github.com/Hefesto-Team/hefesto-dualsense4unix/issues>.
