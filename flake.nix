{
  description = "Hefesto - DualSense4Unix: Linux adaptive trigger daemon for the PS5 DualSense controller";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs = { self, nixpkgs, flake-utils }:
    flake-utils.lib.eachDefaultSystem (system:
      let
        pkgs = nixpkgs.legacyPackages.${system};
        package = pkgs.callPackage ./packaging/nix/package.nix { };
      in {
        packages = {
          default = package;
          hefesto-dualsense4unix = package;
        };

        apps = {
          default = {
            type = "app";
            program = "${package}/bin/hefesto-dualsense4unix";
          };
          gui = {
            type = "app";
            program = "${package}/bin/hefesto-dualsense4unix-gui";
          };
        };

        devShells.default = pkgs.mkShell {
          inputsFrom = [ package ];
          packages = with pkgs; [
            python3
            python3Packages.pip
            python3Packages.build
            python3Packages.hatchling
            gettext
            ruff
            mypy
          ];
          shellHook = ''
            echo "Hefesto - DualSense4Unix dev shell"
            echo "Python: $(python3 --version)"
            echo "Compile catalogos i18n: bash scripts/i18n_compile.sh"
            echo "Run baseline: pytest tests/unit -q"
          '';
        };
      })
    // {
      nixosModules.default = import ./packaging/nix/module.nix;
    };
}
