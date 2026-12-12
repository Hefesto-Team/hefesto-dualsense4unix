from __future__ import annotations

from pathlib import Path



_FORA = ("9906335", "9942223", "9967153")
_NA_LISTA = "9949958"
_SEM_CONFIG = "9984708"
_CONTA = "10"
_CONFIGSET_DE_APARELHO = "configset_aparelho-de-mentira.vdf"


def _vdf(viva: dict[str, str | None], canonica: tuple[str, ...] = ()) -> str:
    linhas = ['"UserLocalConfigStore"', "{"]
    linhas += ['\t"Software"', "\t{", '\t\t"Valve"', "\t\t{", '\t\t\t"Steam"', "\t\t\t{"]
    linhas += ['\t\t\t\t"apps"', "\t\t\t\t{"]
    for appid in canonica:
        linhas += [f'\t\t\t\t\t"{appid}"', "\t\t\t\t\t{",
                   '\t\t\t\t\t\t"LaunchOptions"\t\t"%command%"', "\t\t\t\t\t}"]
    linhas += ["\t\t\t\t}", "\t\t\t}", "\t\t}", "\t}"]
    linhas += ['\t"apps"', "\t{"]
    for appid, valor in viva.items():
        linhas += [f'\t\t"{appid}"', "\t\t{"]
        if valor is not None:
            linhas.append(f'\t\t\t"UseSteamControllerConfig"\t\t"{valor}"')
        linhas.append('\t\t\t"SteamControllerRumble"\t\t"-1"')
        linhas.append("\t\t}")
    linhas += ["\t}", '\t"SteamController_PSSupport"\t\t"0"', "}", ""]
    return "\n".join(linhas)


def _configset(entradas: dict[str, dict[str, str]]) -> str:
    linhas = ['"controller_config"', "{"]
    for chave, pares in entradas.items():
        linhas += [f'\t"{chave}"', "\t{"]
        linhas += [f'\t\t"{k}"\t\t"{v}"' for k, v in pares.items()]
        linhas.append("\t}")
    linhas += ["}", ""]
    return "\n".join(linhas)


def _montar_lar(raiz: Path) -> dict[str, Path]:
    home = raiz / "home"
    vdf = home / f".steam/steam/userdata/{_CONTA}/config/localconfig.vdf"
    vdf.parent.mkdir(parents=True)
    vdf.write_text(
        _vdf(
            {_FORA[0]: None, _FORA[1]: "2", _NA_LISTA: "0", _SEM_CONFIG: None},
            canonica=(_FORA[2],),
        ),
        encoding="utf-8",
    )
    configs = home / (
        f".steam/steam/steamapps/common/Steam Controller Configs/{_CONTA}/config"
    )
    configs.mkdir(parents=True)
    (configs / "configset_controller_ps5.vdf").write_text(
        _configset({appid: {"autosave": "1"} for appid in (*_FORA, _NA_LISTA)}),
        encoding="utf-8",
    )
    (configs / _CONFIGSET_DE_APARELHO).write_text(_configset({}), encoding="utf-8")
    for appid in (*_FORA, _NA_LISTA):
        (configs / appid).mkdir()
        (configs / appid / "controller_ps5.vdf").write_text('"controller_mappings"\n{\n}\n')
    lista = home / ".config/hefesto-dualsense4unix/steam_input_apps.txt"
    lista.parent.mkdir(parents=True)
    lista.write_text(f"# ensaio\n{_NA_LISTA}\n", encoding="utf-8")
    perfil = home / ".config/hefesto-dualsense4unix/profiles/jogo_de_mentira.json"
    perfil.parent.mkdir(parents=True)
    perfil.write_text(
        '{"name": "jogo_de_mentira", "match": {"window_class": ["steam_app_9906335"]},'
        ' "priority": 80, "mode": {"kind": "gamepad", "gamepad_flavor": "xbox"}}\n',
        encoding="utf-8",
    )
    return {"home": home, "vdf": vdf, "configs": configs, "lista": lista, "perfil": perfil}


