{ config, lib, pkgs, ... }:

let
  cfg = config.services.hefesto-dualsense4unix;
in
{
  options.services.hefesto-dualsense4unix = {
    enable = lib.mkEnableOption ''
      as regras udev do Hefesto - DualSense4Unix, os alvos das regras no host e o
      snapshot dos bonds do Bluetooth
    '';

    package = lib.mkOption {
      type = lib.types.package;
      default = pkgs.callPackage ./package.nix { };
      defaultText = lib.literalExpression "pkgs.callPackage ./package.nix { }";
      description = ''
        O pacote que leva as regras udev, os alvos das regras e a unidade do snapshot.
      '';
    };
  };

  config = lib.mkIf cfg.enable {
    environment.systemPackages = [ cfg.package ];

    services.udev.packages = [ cfg.package ];

    systemd.packages = [ cfg.package ];
    systemd.timers.hefesto-bt-bonds-snapshot.wantedBy = [ "timers.target" ];

    systemd.sockets.hefesto-hidraw-broker.wantedBy = [ "sockets.target" ];
    systemd.services.hefesto-hidraw-broker.wantedBy = [ "multi-user.target" ];

    systemd.tmpfiles.rules = [
      "d /var/lib/hefesto-dualsense4unix 0755 root root -"
    ];

    boot.kernelModules = [ "uinput" "uhid" ];
  };
}
