from __future__ import annotations

import os
import pwd
from pathlib import Path

from hefesto_dualsense4unix.core import system_check
from hefesto_dualsense4unix.utils import i18n


def test_home_isolado_nao_e_o_home_do_dono_do_processo() -> None:
    home_real_do_processo = pwd.getpwuid(os.getuid()).pw_dir
    assert os.environ.get("HOME") != home_real_do_processo, (
        "a suíte está rodando com o $HOME REAL do dev — a fixture "
        "`_hefesto_fake_env` parou de isolar o HOME."
    )


def test_home_isolado_vive_dentro_do_tmp_da_sessao(tmp_path: Path) -> None:
    assert Path.home() == tmp_path / ".xdg" / "home"
    assert Path.home().is_dir()


def test_system_check_nunca_alcanca_o_wireplumber_real(tmp_path: Path) -> None:
    alvo = Path.home() / ".local/state/wireplumber/default-nodes"
    assert str(alvo).startswith(str(tmp_path)), (
        f"`_wireplumber_hijacks_mic()` leria {alvo}, fora do HOME isolado — "
        "isto é a máquina real do dev, não o teste."
    )
    assert system_check._wireplumber_hijacks_mic() is False


def test_i18n_fallback_de_home_fica_dentro_do_isolamento(tmp_path: Path) -> None:
    candidatos = i18n._candidate_locale_dirs()
    fallback_de_home = candidatos[1]
    assert fallback_de_home == Path.home() / ".local" / "share" / "locale"
    assert str(fallback_de_home).startswith(str(tmp_path)), (
        f"o candidato de fallback de i18n é {fallback_de_home}, fora do HOME "
        "isolado — um source-install real do dev vazaria o catálogo de quem usa "
        "para dentro da suíte."
    )
