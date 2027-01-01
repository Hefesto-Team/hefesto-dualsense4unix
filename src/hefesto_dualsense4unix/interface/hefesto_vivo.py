#!/usr/bin/env python3
"""O PILOTO ÚNICO: uma janela, as nove abas, tudo pintado pelo despachante."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from typing import Any, cast

import argparse
import contextlib
import dataclasses
import json
import os
import pathlib
import sys
import threading
import time

AQUI = pathlib.Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
for _p in (str(AQUI), str(RAIZ / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _pede_a_tela_de_mentira(argv: list[str], ambiente: Any) -> bool:
    conta = any(a == "--conta-tamanho" or a.startswith("--conta-tamanho=") for a in argv)
    return conta and "--oculta" not in argv and ambiente.get("HEFESTO_NA_TELA") != "1"


if __name__ == "__main__" and _pede_a_tela_de_mentira(sys.argv[1:], os.environ):
    from hefesto_dualsense4unix.utils.tela_de_mentira import garantir_tela_de_mentira

    garantir_tela_de_mentira()

import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import GLib, Gtk  # noqa: E402

from hefesto_dualsense4unix.interface import (  # noqa: E402
    gerar,
    monta,
    navegacao_interna,
    onde,
    regua_do_mockup,
)

if __name__ != "__main__":
    from hefesto_dualsense4unix.interface import mesa_viva, pacotes
    from hefesto_dualsense4unix.interface.pacotes import ponte

from hefesto_dualsense4unix.core.o_dono_do_evento import RAIZ_DAS_ENTRADAS  # noqa: E402
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac  # noqa: E402
from hefesto_dualsense4unix.interface.folha_da_casa import escala_na_tela  # noqa: E402
from hefesto_dualsense4unix.interface.janela import (  # noqa: E402
    TETO_DO_RELATO,
    JanelaDaAba,
    ListaComTeto,
)
from hefesto_dualsense4unix.profiles.loader import gesto_de_agora  # noqa: E402

PRIMEIRA = "01-jogar.html"

TIQUE_MS = 100

ABAS_COM_O_APARELHO_VIVO: frozenset[str] = frozenset({
    "01-jogar.html", "03-gatilhos.html", "08-conexoes.html", "calibrar-sensores.html",
    "mapa-do-controle.html",
})

ABAS_COM_AS_ENTRADAS: frozenset[str] = ABAS_COM_O_APARELHO_VIVO | {"02-controles.html"}

ABAS_COM_A_SAUDE: frozenset[str] = frozenset({"05-vibracao.html", "08-conexoes.html"})

ABAS_COM_OS_EXTERNOS: frozenset[str] = frozenset({"01-jogar.html", "08-conexoes.html"})

ESPERA_DO_HOTPLUG_MS = 300

TIQUES_DO_TIQUE_LENTO = 10


def _segundos_do_tique_lento() -> float:
    return TIQUE_MS * TIQUES_DO_TIQUE_LENTO / 1000.0


MS_DA_PISCADA = 1500


CHAVE_DO_CLIQUE_QUE_SO_ARMOU = "armou"
CHAVE_DO_NADA_A_GRAVAR = "nada_a_gravar"

def _a_pagina_pedida(pedido: str) -> str:
    pedido = (pedido or "").strip()
    if not pedido:
        return pedido
    nomes = [caminho.name for caminho in onde.paginas(publicado=True)
             if caminho.name not in monta.PAGINAS_QUE_SAIRAM]
    nomes += list(monta.PAGINAS_QUE_SAIRAM)
    achado = next((nome for nome in nomes if pedido in (nome, nome.removesuffix(".html"))
                   or nome.split("-", 1)[0] == pedido), pedido)
    return monta.PAGINAS_QUE_SAIRAM.get(achado, achado)


SELETOR_DO_DONO: str

CHAVES_QUE_O_VIVO_RECUSA = ("blocos", "fita", "recado", "recados")


def _o_duplo_clique_do_sistema() -> str:
    ajustes = Gtk.Settings.get_default()
    ms = int(ajustes.get_property("gtk-double-click-time")) if ajustes is not None else 0
    return f"(window.__hef = window.__hef || {{}}).duploCliqueMs = {ms};"

BOOTSTRAP = r"""
(function(){
  window.__hef = window.__hef || {};
  const GESTO_DA_ABA = 'escolher-na-fita';
  function ligado(t){
    const b = String(t).trim().toLowerCase();
    return !(b === '' || b === '—' || b === '0' || b === 'false'
             || b === 'nao' || b === 'não' || b === 'off'
             || b === 'none' || b === 'null');
  }
  const ATRIBUTO_DE_ENDERECO = ['data-campo', 'data-papel', 'data-controle',
                                'data-uniq', 'data-gesto'];
  const ATRIBUTO_A_MAIS = ['title'];
  function atributo_escrevivel(n){
    if(ATRIBUTO_A_MAIS.indexOf(n) >= 0) return true;
    return /^(data|aria)-[a-z0-9]+(-[a-z0-9]+)*$/.test(n)
           && n.indexOf('data-hef') !== 0
           && ATRIBUTO_DE_ENDERECO.indexOf(n) < 0;
  }
  window.__hef.atributoEscrevivel = atributo_escrevivel;
  const CAMPO_DE_TEXTO = 'textarea,[contenteditable]:not([contenteditable="false"]),'
    + 'input:not([type="checkbox"]):not([type="radio"]):not([type="button"])'
    + ':not([type="submit"]):not([type="reset"]):not([type="range"]):not([type="color"])'
    + ':not([type="file"]):not([type="image"])';
  function campo_em_edicao(bloco){
    const f = document.activeElement;
    return !!(f && f !== bloco && !f.dataset.hefReposto && bloco.contains(f) && f.matches(CAMPO_DE_TEXTO));
  }
  function chave_da_volta(a){
    const e = a.effect, alvo = e && e.target;
    if(!alvo || !a.animationName) return '';
    return a.animationName + '|' + (e.pseudoElement || '') + '|' + alvo.tagName + '.'
      + Array.prototype.slice.call(alvo.classList).sort().join('.');
  }
  function voltas_de(el){
    if(!el.getAnimations) return [];
    return el.getAnimations({subtree: true}).filter(function(a){
      const e = a.effect;
      return e && e.getComputedTiming().iterations === Infinity && chave_da_volta(a) !== '';
    });
  }
  function relogios_das_voltas(el){
    const r = {};
    for(const a of voltas_de(el)){
      if(a.currentTime === null) continue;
      (r[chave_da_volta(a)] = r[chave_da_volta(a)] || []).push(a.currentTime);
    }
    return r;
  }
  function devolver_os_relogios(el, r){
    const vez = {};
    for(const a of voltas_de(el)){
      const k = chave_da_volta(a), lista = r[k];
      if(!lista) continue;
      const i = vez[k] || 0;
      vez[k] = i + 1;
      if(i < lista.length) a.currentTime = lista[i];
    }
  }
  const BARRA_DA_CAIXA = ':scope > input[type="range"],:scope > .trilho > input[type="range"]';
  function numero_da_barra(r){
    const pai = r.parentElement;
    const caixa = pai && pai.classList.contains('trilho') ? pai.parentElement : pai;
    if(!caixa || caixa.querySelectorAll(BARRA_DA_CAIXA).length !== 1) return null;
    return caixa.querySelector(':scope > .num,:scope > .n[data-campo],:scope > .n > [data-campo]');
  }
  function barra_do_numero(el){
    const pai = el.parentElement;
    if(!pai) return null;
    const em_n = pai.classList.contains('n') && !el.classList.contains('n');
    if(!em_n && !el.classList.contains('num') && !el.classList.contains('n')) return null;
    const caixa = em_n ? pai.parentElement : pai;
    const r = caixa ? caixa.querySelector(BARRA_DA_CAIXA) : null;
    return r && numero_da_barra(r) === el ? r : null;
  }
  function cheio_da_barra(r){
    const pai = r.parentElement;
    return pai && pai.classList.contains('trilho')
      ? pai.querySelector(':scope > .cheio[data-hef-alvo="largura"]') : null;
  }
  function numero_no_polegar(antes, valor){
    const m = /^(-?\d+(?:[.,]\d+)?)(\s*%)?$/.exec(String(antes).trim());
    if(!m) return null;
    return (m[1].indexOf(',') >= 0 ? String(valor).replace('.', ',') : String(valor)) + (m[2] || '');
  }
  function escrever(el, v){
    if(!el) return 0;
    const vazio = (v === null || v === undefined || v === '');
    const tipo = String(el.type || '').toLowerCase();
    const digitavel = !!(el.dataset && el.dataset.hefVivo !== undefined
                         && String(el.dataset.hefVivo).trim() !== '')
      || el.tagName === 'TEXTAREA'
      || (el.tagName === 'INPUT' && (tipo === 'text' || tipo === 'search'));
    const t = vazio ? (digitavel ? '' : '—') : String(v);
    const alvo = el.dataset.hefAlvo || 'texto';
    if(el.dataset.hefVisto !== '1'){ el.dataset.hefVisto = '1'; }
    if(alvo === 'largura'){
      const r = el.classList.contains('cheio') && el.parentElement
        ? el.parentElement.querySelector(':scope > input[type="range"]') : null;
      if(r && r.offsetWidth > 0 && sob_o_dedo(r)) return 0;
      const antes = el.style.width;
      el.style.width = t + '%';
      return el.style.width === antes ? 0 : 1;
    }
    function sob_o_dedo(el){
      try{
        if(el === document.activeElement) return !el.dataset.hefReposto;
        return !!(el.matches && el.matches(':active'));
      }catch(e){ return false; }
    }
    if(alvo === 'altura'){
      const antes = el.style.height;
      el.style.height = t + '%';
      return el.style.height === antes ? 0 : 1;
    }
    if(alvo === 'fundo'){
      if(el.style.background !== t){ el.style.background = t; return 1; }
      return 0;
    }
    if(alvo === 'valor'){
      if(sob_o_dedo(el) || (el.classList.contains('hef-em-voo') && !window.__hef.daResposta)) return 0;
      if(el.tagName === 'SELECT'){
        const op = Array.prototype.find.call(el.options,
                                             function(o){ return o.value === t; })
          || Array.prototype.find.call(el.options, function(o){ return o.text === t; });
        if(!op) return 0;
        if(el.selectedIndex !== op.index){ el.selectedIndex = op.index; return 1; }
        return 0;
      }
      if(el.tagName === 'INPUT' && String(el.type).toLowerCase() === 'range'
         && !isFinite(Number(t))) return 0;
      if(el.value !== t){ el.value = t; return 1; }
      return 0;
    }
    if(alvo === 'marcado'){
      const querido = (t === 'sim');
      if(sob_o_dedo(el)) return 0;
      if(el.checked === querido) return 0;
      el.checked = querido;
      return 1;
    }
    if(alvo === 'html'){
      if(campo_em_edicao(el)) return 0;
      const h = (v === null || v === undefined || v === '') ? '' : t;
      if(el.__hefHtml === h) return 0;
      if(el.innerHTML !== h){
        const relogios = el.querySelector && el.querySelector('[data-hef-volta]') ? relogios_das_voltas(el) : null;
        el.innerHTML = h; el.__hefHtml = h;
        if(relogios) devolver_os_relogios(el, relogios);
        return 1;
      }
      el.__hefHtml = h;
      return 0;
    }
    if(alvo === 'classe'){
      const c = el.dataset.hefClasse || 'on';
      const quando = el.dataset.hefQuando;
      const aceso = (quando === undefined || quando === '') ? ligado(t) : (t === quando);
      let n = 0;
      const junto = (el.dataset.hefAtributo || '').trim().toLowerCase();
      if(junto && atributo_escrevivel(junto)){
        const querido = aceso ? 'true' : 'false';
        if(el.getAttribute(junto) !== querido){
          el.setAttribute(junto, querido);
          n += 1;
        }
      }
      if(el.hasAttribute('data-hef-razao')){
        const razao = aceso && !vazio ? t : '';
        if(razao){
          if(el.getAttribute('data-dica') !== razao){ el.setAttribute('data-dica', razao); n += 1; }
        } else if(el.hasAttribute('data-dica')){
          el.removeAttribute('data-dica'); n += 1;
        }
      }
      if(el.classList.contains(c) === aceso) return n;
      el.classList.toggle(c, aceso);
      return n + 1;
    }
    if(alvo === 'cor'){
      const antes = el.style.color;
      el.style.color = vazio ? '' : t;
      return el.style.color === antes ? 0 : 1;
    }
    if(alvo === 'plastico'){
      const antes = el.style.getPropertyValue('--plastico');
      if(vazio || t === '—'){ el.style.removeProperty('--plastico'); }
      else { el.style.setProperty('--plastico', t); }
      return el.style.getPropertyValue('--plastico') === antes ? 0 : 1;
    }
    if(alvo === 'posicao'){
      const ax = el.style.getPropertyValue('--hef-x').trim();
      const ay = el.style.getPropertyValue('--hef-y').trim();
      const xy = (vazio || t === '—') ? [] : t.split(',');
      if(xy.length !== 2){
        if(!ax && !ay) return 0;
        el.style.removeProperty('--hef-x');
        el.style.removeProperty('--hef-y');
        return 1;
      }
      const x = xy[0].trim() + '%';
      const y = xy[1].trim() + '%';
      let mudou = 0;
      if(ax !== x){ el.style.setProperty('--hef-x', x); mudou = 1; }
      if(ay !== y){ el.style.setProperty('--hef-y', y); mudou = 1; }
      return mudou;
    }
    if(alvo === 'atributo'){
      const nome = (el.dataset.hefAtributo || '').trim().toLowerCase();
      if(!atributo_escrevivel(nome)) return 0;
      if(nome === 'title' && el.hasAttribute('data-hef-dica')){
        const dica = (vazio || t === '—') ? '' : t;
        if(el.getAttribute('data-hef-dica') === dica) return 0;
        if(dica === ''){ el.removeAttribute('data-hef-dica'); }
        else { el.setAttribute('data-hef-dica', dica); }
        if(window.__hefDica) window.__hefDica.trocar(el, dica);
        return 1;
      }
      const antes = el.getAttribute(nome);
      if(vazio || t === '—'){
        if(antes === null) return 0;
        el.removeAttribute(nome);
        if(nome === 'data-dica' && window.__hefDica) window.__hefDica.trocar(el, '');
        return 1;
      }
      if(antes === t) return 0;
      el.setAttribute(nome, t);
      if(nome === 'data-dica' && window.__hefDica) window.__hefDica.trocar(el, t);
      return el.getAttribute(nome) === antes ? 0 : 1;
    }
    const trilho_do_numero = barra_do_numero(el);
    if(trilho_do_numero && trilho_do_numero.offsetWidth > 0 && sob_o_dedo(trilho_do_numero)) return 0;
    const so_o_ponto = !!el.firstElementChild
      && Array.prototype.every.call(el.children, function(f){
           return f.classList.contains('pt') && !f.firstElementChild; });
    if(el.textContent !== t || so_o_ponto){
      if(campo_em_edicao(el)) return 0;
      el.textContent = t;
      if(el.dataset.hefRolar === 'fim'){ el.scrollTop = el.scrollHeight; }
      return 1;
    }
    return 0;
  }
  function achar(raiz, chave){
    const esc = chave.replace(/"/g, '\\"');
    return raiz.querySelectorAll(
      '[data-campo="' + esc + '"],[data-papel="' + esc + '"],[data-hef="' + esc + '"]');
  }
  window.__hef.voo = 0;
  window.__hef.rotulos = {};
  function em_voo(el){
    const n = String(++window.__hef.voo);
    el.setAttribute('data-hef-voo', n);
    el.classList.add('hef-em-voo');
    const dito = el.dataset.hefEmVoo;
    if(dito){
      window.__hef.rotulos[n] = el.innerHTML;
      el.textContent = dito;
    }
    return n;
  }
  window.__hef.focoNoCampo = function(linha){
    const el = document.querySelector('[data-linha="' + linha + '"]');
    if(!el) return 0;
    const limpar = function(){
      el.removeAttribute('aria-invalid');
      el.removeEventListener('input', limpar);
    };
    el.setAttribute('aria-invalid', 'true');
    el.addEventListener('input', limpar);
    el.focus();
    return 1;
  };
  window.__hef.voltouDoVoo = function(n, certo){
    const chave = String(n);
    const acende = certo === true ? 'hef-deu-certo'
      : (certo === false ? 'hef-recusou' : '');
    const apaga = acende === 'hef-deu-certo' ? 'hef-recusou' : 'hef-deu-certo';
    let k = 0;
    const piscando = [];
    for(const el of document.querySelectorAll('[data-hef-voo="' + chave + '"]')){
      el.classList.remove('hef-em-voo');
      if(window.__hef.rotulos[chave] !== undefined){
        el.innerHTML = window.__hef.rotulos[chave];
      }
      el.removeAttribute('data-hef-voo');
      if(acende){ el.classList.remove(apaga); el.classList.add(acende); piscando.push(el); }
      k += 1;
    }
    delete window.__hef.rotulos[chave];
    if(piscando.length){
      setTimeout(function(){
        for(const el of piscando){ el.classList.remove(acende); }
      }, 1500);
    }
    return k;
  };
  document.addEventListener('change', function(e){
    const r = e.target;
    if(r && r.classList && r.classList.contains('radio-mesa') && r.checked){
      window.__hef.abaEscolhida = r.id.replace(/^c-/, '');
      window.__hef.abaSincronizada = true;
    }
  }, true);
  window.__hef.abaQueVale = function(){
    if(!document.querySelector('.abas-ctl')) return 0;
    const aceso = function(pref){
      if(!pref) return false;
      const card = document.querySelector('.ctl[data-controle="' + pref + '"]');
      if(card) return !card.classList.contains('off');
      const radio = document.getElementById('c-' + pref);
      return !!(radio && radio.closest('.ext-cartao'));
    };
    const marcado = document.querySelector('.radio-mesa:checked');
    const agora = marcado ? marcado.id.replace(/^c-/, '') : '';
    const querido = window.__hef.alvoPadrao || '';
    const lembrada = window.__hef.abaEscolhida || '';
    const doAssento = function(id){
      const r = document.getElementById('c-' + id);
      return !(r && r.closest('.ext-cartao'));
    };
    if(aceso(agora) && (window.__hef.abaSincronizada || !aceso(querido) || agora === querido)){
      if(doAssento(agora)) window.__hef.abaSincronizada = true;
      window.__hef.abaEscolhida = agora;
      return 0;
    }
    let vez = '';
    if(!agora && window.__hef.abaSincronizada && aceso(lembrada)) vez = lembrada;
    if(!vez && aceso(querido)) vez = querido;
    if(!vez){
      const primeiro = document.querySelector('.ctl[data-controle]:not(.off)')
        || document.querySelector('.ext-cartao > .radio-mesa');
      vez = !primeiro ? 'p1' : (primeiro.dataset.controle || primeiro.id.replace(/^c-/, ''));
    }
    const radio = document.getElementById('c-' + vez);
    if(!radio || radio.checked) return 0;
    radio.checked = true;
    if(doAssento(vez)) window.__hef.abaSincronizada = true;
    window.__hef.abaEscolhida = vez;
    return 1;
  };
  function aba_do_lugar(el, pref, cheio){
    if(!el.classList.contains('aba-ctl')) return 0;
    if(cheio === el.hasAttribute('for')) return 0;
    if(cheio){
      el.setAttribute('for', 'c-' + pref);
      el.setAttribute('data-gesto', GESTO_DA_ABA);
      el.removeAttribute('aria-disabled');
    } else {
      el.removeAttribute('for');
      el.removeAttribute('data-gesto');
      el.setAttribute('aria-disabled', 'true');
    }
    return 1;
  }
  window.__hef.pintar = function(p){
    let n = 0; window.__hef.daResposta = arguments[1] === true;
    if(window.__hefDica) window.__hefDica.varrer();
    if('alvo' in p){ window.__hef.alvoPadrao = p.alvo || ''; }
    if(Object.keys(p.blocos || {}).length
       && !document.documentElement.classList.contains('hef-dados-na-tela')){
      document.documentElement.classList.add('hef-dados-na-tela');
    }
    for(const [seletor, html] of Object.entries(p.blocos || {})){
      const alvo = document.querySelector(seletor);
      if(!alvo) continue;
      if(alvo.__hefBloco === html) continue;
      if(alvo.innerHTML === html){ alvo.__hefBloco = html; continue; }
      if(alvo.querySelector('.hef-em-voo') || alvo.closest('.hef-em-voo') || [].some.call(
           alvo.querySelectorAll('input[type="range"]'), r => r.matches(':active'))
         || campo_em_edicao(alvo)){
        window.__hef.blocosAdiados = (window.__hef.blocosAdiados || 0) + 1; continue;
      }
      alvo.innerHTML = html;
      alvo.__hefBloco = html;
      if(alvo.dataset.hefReal !== '1') alvo.dataset.hefReal = '1';
      n += 1;
    }
    for(const caixa of document.querySelectorAll('[data-hef-molde]')){
      const seletor = caixa.dataset.hefMolde;
      const chave = caixa.dataset.hefMoldeConta;
      const lista = (p.mesa || {})[chave];
      if(!seletor || !chave || !Array.isArray(lista)) continue;
      const todos = Array.from(caixa.querySelectorAll(seletor));
      const originais = todos.filter(function(el){ return !el.hasAttribute('data-hef-clone'); });
      if(!originais.length) continue;
      const clones = todos.filter(function(el){ return el.hasAttribute('data-hef-clone'); });
      const querido = lista.length;
      const molde = originais[originais.length - 1];
      while(originais.length + clones.length > Math.max(querido, originais.length)){
        const fora = clones.pop();
        if(fora && fora.parentNode) fora.parentNode.removeChild(fora);
        n += 1;
      }
      let cauda = clones.length ? clones[clones.length - 1] : molde;
      while(originais.length + clones.length < querido){
        const copia = molde.cloneNode(true);
        copia.setAttribute('data-hef-clone', '1');
        if(cauda.parentNode) cauda.parentNode.insertBefore(copia, cauda.nextSibling);
        clones.push(copia);
        cauda = copia;
        n += 1;
      }
      Array.from(caixa.querySelectorAll(seletor)).forEach(function(el, i){
        const sobra = i >= querido;
        if(el.classList.contains('hef-sem-item') !== sobra){
          el.classList.toggle('hef-sem-item', sobra);
          n += 1;
        }
      });
    }
    for(const [k, v] of Object.entries(p.mesa || {})){
      const alvos = achar(document, k);
      if(Array.isArray(v)){
        alvos.forEach(function(el, i){ n += escrever(el, i < v.length ? v[i] : ''); });
        continue;
      }
      if(v !== null && typeof v === 'object') continue;
      for(const el of alvos) n += escrever(el, v);
    }
    for(const pref of (p.vazios || [])){
      for(const el of document.querySelectorAll('[data-controle="' + pref + '"]')){
        if(el.dataset.conectado !== 'nao'){
          el.dataset.conectado = 'nao'; n += 1;
        }
        if(!el.classList.contains('off')){ el.classList.add('off'); }
        if(el.classList.contains('alvo')){ el.classList.remove('alvo'); }
        n += aba_do_lugar(el, pref, false);
      }
    }
    for(const pref of (p.ocupados || [])){
      for(const el of document.querySelectorAll('[data-controle="' + pref + '"]')){
        if(el.dataset.conectado !== 'sim'){
          el.dataset.conectado = 'sim'; n += 1;
        }
        if(el.classList.contains('off')){ el.classList.remove('off'); }
        n += aba_do_lugar(el, pref, true);
      }
    }
    for(const [classe, com] of Object.entries(p.marcas || {})){
      for(const pref of ['p1', 'p2', 'p3', 'p4']){
        const quer = (com || []).indexOf(pref) >= 0;
        for(const el of document.querySelectorAll('[data-controle="' + pref + '"]')){
          if(el.classList.contains(classe) !== quer){
            el.classList.toggle(classe, quer); n += 1;
          }
        }
      }
    }
    for(const [pref, campos] of Object.entries(p.colunas || {})){
      for(const raiz of document.querySelectorAll('[data-controle="' + pref + '"]')){
        for(const [k, v] of Object.entries(campos)){
          if(v !== null && typeof v === 'object') continue;
          for(const el of achar(raiz, k)) n += escrever(el, v);
        }
      }
    }
    n += window.__hef.abaQueVale();
    if(document.documentElement.classList.contains('hef-esperando'))
      document.documentElement.classList.remove('hef-esperando', 'hef-sem-resposta');
    if(document.documentElement.classList.contains('hef-carregando'))
      document.documentElement.classList.remove('hef-carregando');
    return n;
  };
  if(!window.__hef.ouvindo){
    window.__hef.ouvindo = true;
    document.addEventListener('change', function(ev){ manda_do_alvo(ev); }, true);
    document.addEventListener('click', function(ev){
      manda_do_alvo(ev);
    }, true);
    document.addEventListener('blur', function(ev){
      if(ev.target && ev.target.isContentEditable) manda_do_alvo(ev);
    }, true);
    document.addEventListener('input', function(ev){
      const r = ev.target;
      if(r && r.tagName === 'INPUT' && r.type === 'range'){
        const num = numero_da_barra(r);
        const dito = num ? numero_no_polegar(num.textContent, r.value) : null;
        if(dito !== null && num.textContent !== dito) num.textContent = dito;
        const cheio = cheio_da_barra(r);
        const de = Number(r.min || 0), ate = Number(r.max || 100);
        if(cheio && ate > de) cheio.style.width = ((Number(r.value) - de) / (ate - de) * 100) + '%';
      }
      manda_do_vivo(ev);
    }, true);
    window.addEventListener('pagehide', function(){ window.__hefSaindo = true; });
    window.addEventListener('pageshow', function(){
      window.__hefSaindo = false;
      dizer_a_vista();
    });
    document.addEventListener('visibilitychange', function(){
      if(!window.__hefSaindo) dizer_a_vista();
    });
  }
  function dizer_a_vista(){
    const canal = window.webkit && window.webkit.messageHandlers
                  && window.webkit.messageHandlers.hefesto;
    if(!canal) return;
    canal.postMessage(JSON.stringify({
      visibilidade: document.hidden ? 'escondida' : 'vista',
      pagina: location.pathname.split('/').pop()}));
  }
  window.__hef.vivoN = window.__hef.vivoN || 0;
  function manda_do_alvo(ev){
      const alvo = ev.target.closest(
        '[data-gesto],[data-modo],[data-hef-gesto],[data-papel],[data-forca],' +
        '[data-player],[data-sensor],[data-rota],[data-mudo],[data-mic-modo],[data-v],' +
        '.r-aplicar,.r-salvar,.r-importar,.r-exportar');
      if(!alvo) return;
      if(alvo.getAttribute('aria-haspopup') === 'menu') return;
      if(ev.type === 'click'){
        const barra = function(e){ return !!e && e.tagName === 'INPUT' && e.type === 'range'; };
        const lista = function(e){ return !!e && e.tagName === 'SELECT'; };
        if(alvo.matches(CAMPO_DE_TEXTO)) return;
        if(lista(alvo) || barra(alvo) || lista(ev.target) || barra(ev.target)) return;
      }
      const d = alvo.dataset;
      const doRodape = ((alvo.getAttribute('class') || '').match(/\br-([a-z]+)\b/) || [])[1];
      manda(carga_do_alvo(
        alvo, ev, d.gesto || d.hefGesto || d.papel || doRodape || 'clique',
        em_voo(alvo)));
  }
  function manda_do_vivo(ev){
      const alvo = ev.target.closest('[data-hef-vivo]');
      if(!alvo) return;
      const g = String(alvo.dataset.hefVivo || '').trim();
      if(!g) return;
      const o = carga_do_alvo(alvo, ev, g, '');
      o.vivoChave = g + '|'
        + (alvo.dataset.campo || alvo.dataset.hef || alvo.dataset.papel || '')
        + '|' + String(o.controle || '');
      o.vivo = String(++window.__hef.vivoN);
      manda(o);
  }
  function carga_do_alvo(alvo, ev, gesto, voo){
      const d = alvo.dataset;
      const dono = alvo.closest(
        '[data-uniq],[data-controle=""],[data-controle="p1"],[data-controle="p2"],[data-controle="p3"],[data-controle="p4"]');
      const tudo = Object.assign({}, d);
      return Object.assign(tudo, {
        voo: voo,
        gesto: gesto,
        vivo: '', vivoChave: '',
        modo: d.modo || '', forca: d.forca || '', player: d.player || '',
        lado: d.lado || '', campo: d.campo || '', hef: d.hef || '',
        hex: d.hex || '', sensor: d.sensor || '', rota: d.rota || '',
        mudo: d.mudo || '', micModo: d.micModo || '', v: d.v || '',
        controle: dono ? (dono.dataset.controle || dono.dataset.uniq || '')
                       : (window.__hef.alvoPadrao || ''),
        pelo: window.__hef.peloControle || '',
        valor: (('value' in alvo) ? String(alvo.value ?? '') : ''),
        rotulo: (alvo.selectedOptions && alvo.selectedOptions[0]
                 ? alvo.selectedOptions[0].textContent.trim() : ''),
        tipo: (alvo.tagName || '').toLowerCase(),
        tipoDoCampo: (alvo.type || '').toLowerCase(),
        evento: ev.type,
        carimbo: (performance.timeOrigin || 0) + ev.timeStamp,
        forma: (function(){
          const pedido = alvo.dataset.hefForma;
          if(!pedido) return null;
          const cx = pedido === '@controle'
            ? alvo.closest(
                '[data-uniq],[data-controle=""],[data-controle="p1"],[data-controle="p2"],[data-controle="p3"],[data-controle="p4"]')
            : document.getElementById(pedido);
          if(!cx) return null;
          const fora = {};
          for(const el of cx.querySelectorAll('[data-linha],[data-campo]')){
            if(el.type === 'radio' && !el.checked) continue;
            const chave = el.dataset.linha || el.dataset.campo;
            fora[chave] = ('value' in el)
              ? String(el.value ?? '') : (el.textContent || '').trim();
          }
          return fora;
        })(),
        texto: (alvo.textContent || '').trim().slice(0, 60),
      });
  }
  function manda(o){
    o.pagina = location.pathname.split('/').pop();
    window.webkit.messageHandlers.hefesto.postMessage(JSON.stringify(o));
  }
  dizer_a_vista();
  if(!window.__hef.avisou){
    window.__hef.avisou = true;
    window.dispatchEvent(new Event('hef-ouvindo'));
  }
  return 'ok';
})();
"""


MEMORIA_DA_ABA = r"""
(function(guardado){
  if(window.__hefMemoria) return 'ja';
  window.__hefMemoria = true;
  function caminho(el){
    if(!el || el === document.documentElement) return 'html';
    if(el === document.body) return 'body';
    if(el.id) return '#' + el.id;
    var pai = el.parentElement;
    if(!pai) return '';
    return caminho(pai) + '>' + Array.prototype.indexOf.call(pai.children, el);
  }
  function achar(c){
    if(!c) return null;
    if(c === 'html') return document.documentElement;
    if(c === 'body') return document.body;
    if(c.charAt(0) === '#' && c.indexOf('>') < 0) return document.getElementById(c.slice(1));
    var corte = c.lastIndexOf('>');
    var pai = achar(c.slice(0, corte));
    return pai ? pai.children[Number(c.slice(corte + 1))] || null : null;
  }
  var estado = {secoes: {}, rolagem: {}, foco: ''};
  var repondo = !!(guardado && Object.keys(guardado.rolagem || {}).length);
  if(repondo) setTimeout(function(){ repondo = false; }, 1900);
  function secoes(){
    var fora = {};
    Array.prototype.forEach.call(document.querySelectorAll('.quadro > input.abre[id]'), function(i){
      fora[i.id] = !!i.checked;
    });
    return fora;
  }
  function repor(g){
    if(!g) return;
    Object.keys(g.secoes || {}).forEach(function(id){
      var i = document.getElementById(id);
      if(!i || !i.matches('.quadro > input.abre') || i.checked === g.secoes[id]) return;
      i.checked = g.secoes[id];
      i.dispatchEvent(new Event('change', {bubbles: true}));
    });
    function rolar(){
      Object.keys(g.rolagem || {}).forEach(function(c){
        var el = achar(c);
        if(el && Math.abs(el.scrollTop - g.rolagem[c]) > 1) el.scrollTop = g.rolagem[c];
      });
    }
    var mexeu = false;
    var alvo = achar(g.foco);
    ['wheel', 'pointerdown', 'keydown'].forEach(function(t){
      document.addEventListener(t, function(){ mexeu = true; repondo = false; },
                                {capture: true, once: true});
    });
    ['pointerdown', 'keydown', 'beforeinput', 'focusout'].forEach(function(t){
      document.addEventListener(t, function(){ if(alvo) delete alvo.dataset.hefReposto; },
                                {capture: true, once: true});
    });
    rolar();
    [60, 200, 500, 1000, 1800].forEach(function(ms){
      setTimeout(function(){ if(!mexeu) rolar(); }, ms);
    });
    if(alvo && alvo.focus && alvo !== document.body){
      alvo.dataset.hefReposto = '1';
      if(window.__hefFocarSemDica) window.__hefFocarSemDica(alvo);
      else alvo.focus({preventScroll: true});
    }
    estado.rolagem = g.rolagem || {};
    estado.foco = g.foco || '';
  }
  var prazo = null;
  function dizer(){
    prazo = null;
    estado.secoes = secoes();
    var canal = window.webkit && window.webkit.messageHandlers
                && window.webkit.messageHandlers.hefesto;
    if(!canal || window.__hefSaindo) return;
    canal.postMessage(JSON.stringify({lembrar: estado,
                                      pagina: location.pathname.split('/').pop()}));
  }
  function marcar(){ if(prazo === null) prazo = setTimeout(dizer, 120); }
  repor(guardado);
  document.addEventListener('change', function(ev){
    if(ev.target && ev.target.matches && ev.target.matches('.quadro > input.abre')) marcar();
  }, true);
  document.addEventListener('scroll', function(ev){
    var el = ev.target === document ? document.documentElement : ev.target;
    var c = caminho(el);
    if(!c) return;
    if(repondo) return;
    if(el.scrollTop) estado.rolagem[c] = el.scrollTop; else delete estado.rolagem[c];
    marcar();
  }, true);
  document.addEventListener('focusin', function(ev){
    estado.foco = caminho(ev.target);
    marcar();
  }, true);
  return 'ok';
})(%s);
"""

DICA_DA_CASA = r"""
(function(){
  if(window.__hefDica && window.__hefDica.instalada) return 'ja';
  if(!document.body) return 'sem body';
  var SVG = 'http://www.w3.org/2000/svg';
  var ATRASO = 500;
  var caixa = document.createElement('div');
  caixa.id = 'hef-dica';
  caixa.setAttribute('role', 'tooltip');
  caixa.style.cssText =
    'position:fixed;left:0;top:0;z-index:2147483000;display:none;'
    + 'max-width:340px;pointer-events:none;white-space:pre-line;'
    + 'background:var(--elevated,#2b2d3a);border:1px solid var(--linha,#44475a);'
    + 'border-radius:7px;padding:9px 11px;font-size:var(--letra-1);line-height:1.5;'
    + "font-family:'Space Grotesk',system-ui,sans-serif;"
    + 'color:var(--texto-suave,#d8dae6);text-align:left;font-weight:400;'
    + 'box-shadow:0 8px 24px rgba(0,0,0,.5);';
  document.body.appendChild(caixa);

  var E = {alvo: null, texto: '', tempo: 0, x: 0, y: 0, aberta: false, abriu: 0,
           peloFoco: false, descrito: null};

  var PAPEL_SEM_NOME = {presentation: 1, none: 1, generic: 1};
  var TAG_QUE_ACEITA_NOME = {a: 1, button: 1, input: 1, select: 1, textarea: 1,
    summary: 1, img: 1, area: 1, iframe: 1, meter: 1, progress: 1, output: 1,
    details: 1, dialog: 1, fieldset: 1, optgroup: 1, option: 1, audio: 1,
    video: 1, th: 1, table: 1, svg: 1};
  var TAG_NOME_DO_CONTEUDO = {a: 1, button: 1, summary: 1, th: 1, td: 1,
    option: 1, optgroup: 1, legend: 1};
  var PAPEL_NOME_DO_CONTEUDO = {button: 1, link: 1, tab: 1, menuitem: 1,
    menuitemcheckbox: 1, menuitemradio: 1, option: 1, checkbox: 1, radio: 1,
    switch: 1, heading: 1, treeitem: 1, gridcell: 1, cell: 1, columnheader: 1,
    rowheader: 1, tooltip: 1};
  var NOSSOS = (typeof WeakMap === 'function') ? new WeakMap() : null;

  function texto_que_nomeia(no, fundo){
    if(!no || fundo > 12) return '';
    if(no.nodeType === 3) return no.nodeValue || '';
    if(no.nodeType !== 1) return '';
    if(no.namespaceURI === SVG
       && (no.localName === 'title' || no.localName === 'desc')) return '';
    if(no.getAttribute && no.getAttribute('aria-hidden') === 'true') return '';
    var s = '', f = no.firstChild;
    while(f){ s += texto_que_nomeia(f, fundo + 1); f = f.nextSibling; }
    return s;
  }
  function rotulo_de_formulario(el){
    if(el.id){
      var id = (window.CSS && CSS.escape) ? CSS.escape(el.id) : el.id;
      var l = document.querySelector('label[for="' + id + '"]');
      if(l && texto_que_nomeia(l, 0).trim()) return true;
    }
    var p = el.parentElement, n = 0;
    while(p && n < 8){
      if(p.localName === 'label' && texto_que_nomeia(p, 0).trim()) return true;
      p = p.parentElement; n += 1;
    }
    return false;
  }
  function tem_nome(el){
    if(String(el.getAttribute('aria-label') || '').trim()) return true;
    var lb = String(el.getAttribute('aria-labelledby') || '').trim();
    if(lb){
      var ids = lb.split(/\s+/);
      for(var i = 0; i < ids.length; i++){
        var o = document.getElementById(ids[i]);
        if(o && texto_que_nomeia(o, 0).trim()) return true;
      }
    }
    var tag = el.localName;
    var papel = String(el.getAttribute('role') || '').trim().toLowerCase();
    if(tag === 'img' || tag === 'area') return el.hasAttribute('alt');
    if(tag === 'input'){
      var t = String(el.getAttribute('type') || 'text').toLowerCase();
      if(t === 'button' || t === 'submit' || t === 'reset'){
        return !!String(el.getAttribute('value') || '').trim();
      }
      if(t === 'image') return !!String(el.getAttribute('alt') || '').trim();
      return rotulo_de_formulario(el);
    }
    if(tag === 'select' || tag === 'textarea' || tag === 'meter'
       || tag === 'progress') return rotulo_de_formulario(el);
    if(tag === 'option' && String(el.getAttribute('label') || '').trim()){
      return true;
    }
    if(papel ? PAPEL_NOME_DO_CONTEUDO[papel] : TAG_NOME_DO_CONTEUDO[tag]){
      return !!texto_que_nomeia(el, 0).trim();
    }
    return false;
  }
  function aceita_nome(el){
    var papel = String(el.getAttribute('role') || '').trim().toLowerCase();
    if(papel) return !PAPEL_SEM_NOME[papel];
    return !!TAG_QUE_ACEITA_NOME[el.localName];
  }
  function e_nosso(el){
    if(!NOSSOS || !NOSSOS.has(el)) return false;
    return el.getAttribute('aria-label') === NOSSOS.get(el);
  }
  function vestir_nome(el, t){
    if(!el || !t || !el.getAttribute) return;
    if(!aceita_nome(el) || tem_nome(el)) return;
    el.setAttribute('aria-label', t);
    if(NOSSOS) NOSSOS.set(el, t);
  }
  function trocar_nome(el, t){
    if(!el || !e_nosso(el)) return;
    if(t){ el.setAttribute('aria-label', t); NOSSOS.set(el, t); }
    else { el.removeAttribute('aria-label'); NOSSOS.delete(el); }
  }
  function eco_no_vizinho(svg, t){
    var pai = svg.parentElement;
    if(!pai) return false;
    var fora = texto_que_nomeia(pai, 0).trim().toLowerCase();
    if(!fora) return false;
    return fora.indexOf(String(t).trim().toLowerCase()) >= 0;
  }
  function vestir_nome_do_desenho(dono, t){
    if(!dono || !t || !dono.getAttribute) return;
    if(String(dono.getAttribute('aria-label') || '').trim()) return;
    if(String(dono.getAttribute('aria-labelledby') || '').trim()) return;
    if(dono.getAttribute('aria-hidden') === 'true') return;
    if(dono.localName === 'svg'){
      if(eco_no_vizinho(dono, t)){
        dono.setAttribute('aria-hidden', 'true');
        return;
      }
      if(!dono.getAttribute('role')
         && dono.querySelectorAll('title').length <= 1){
        dono.setAttribute('role', 'img');
      }
    }
    dono.setAttribute('aria-label', t);
    if(NOSSOS) NOSSOS.set(dono, t);
  }

  function colher(raiz){
    var n = 0;
    var lista = raiz.querySelectorAll('[title]');
    for(var i = 0; i < lista.length; i++){
      var el = lista[i];
      if(el === caixa) continue;
      var d = String(el.getAttribute('title') || '').trim();
      el.setAttribute('data-hef-dica', d);
      el.removeAttribute('title');
      vestir_nome(el, d);
      n += 1;
    }
    var tt = raiz.querySelectorAll('svg title:not([data-hef-dica])');
    for(var j = 0; j < tt.length; j++){
      var t = tt[j];
      if(t.namespaceURI !== SVG) continue;
      var st = String(t.textContent || '').trim();
      t.setAttribute('data-hef-dica', st);
      t.textContent = '';
      vestir_nome_do_desenho(t.parentElement, st);
      n += 1;
    }
    return n;
  }

  function textoDe(el){
    if(!el || !el.getAttribute) return null;
    if(el.hasAttribute('data-dica-aceso') && el.hasAttribute('data-dica-apagado')){
      var apagado = el.getAttribute('aria-disabled') === 'true';
      return String(el.getAttribute(apagado ? 'data-dica-apagado' : 'data-dica-aceso')).trim();
    }
    if(el.hasAttribute('data-dica')){
      var dd = String(el.getAttribute('data-dica') || '').trim();
      if(dd) return dd;
    }
    if(el.hasAttribute('data-hef-dica')){
      var g = String(el.getAttribute('data-hef-dica') || '').trim();
      return g ? g : '';
    }
    if(el.hasAttribute('title')){
      var t = String(el.getAttribute('title') || '').trim();
      el.setAttribute('data-hef-dica', t);
      el.removeAttribute('title');
      vestir_nome(el, t);
      return t ? t : '';
    }
    return null;
  }
  function svgTituloDe(el){
    if(!el || el.namespaceURI !== SVG) return null;
    var f = el.firstChild;
    while(f){
      if(f.nodeType === 1 && f.localName === 'title' && f.namespaceURI === SVG){
        if(!f.hasAttribute('data-hef-dica')){
          var ft = String(f.textContent || '').trim();
          f.setAttribute('data-hef-dica', ft);
          f.textContent = '';
          vestir_nome_do_desenho(el, ft);
        }
        var s = String(f.getAttribute('data-hef-dica') || '').trim();
        if(s) return {no: f, texto: s};
        return null;
      }
      f = f.nextSibling;
    }
    return null;
  }
  function achar(no){
    var e = (no && no.nodeType === 1) ? no : (no ? no.parentElement : null);
    while(e){
      var s = svgTituloDe(e);
      if(s) return {el: e, texto: s.texto, svg: s.no};
      var t = textoDe(e);
      if(t) return {el: e, texto: t, svg: null};
      if(t === '') return null;
      e = e.parentElement;
    }
    return null;
  }
  function descrever(el, liga){
    if(!el || !el.getAttribute) return;
    var lista = String(el.getAttribute('aria-describedby') || '').split(/\s+/)
      .filter(function(t){ return t && t !== 'hef-dica'; });
    if(liga) lista.push('hef-dica');
    if(lista.length) el.setAttribute('aria-describedby', lista.join(' '));
    else el.removeAttribute('aria-describedby');
  }
  function esconder(){
    if(E.tempo){ clearTimeout(E.tempo); E.tempo = 0; }
    caixa.style.display = 'none';
    E.aberta = false;
    if(E.descrito){ descrever(E.descrito, false); E.descrito = null; }
  }
  function limpar(){
    esconder();
    E.alvo = null; E.texto = ''; E.peloFoco = false;
  }
  function mostrar(){
    E.tempo = 0;
    if(!E.alvo || !document.contains(E.alvo.el)){ limpar(); return; }
    caixa.textContent = E.texto;
    caixa.style.display = 'block';
    E.aberta = true;
    E.abriu += 1;
    if(E.descrito && E.descrito !== E.alvo.el) descrever(E.descrito, false);
    E.descrito = E.alvo.el;
    descrever(E.descrito, true);
    var r = caixa.getBoundingClientRect();
    var x = E.x + 14, y = E.y + 20;
    if(x + r.width + 6 > window.innerWidth){
      x = Math.max(6, window.innerWidth - r.width - 6);
    }
    if(y + r.height + 6 > window.innerHeight){
      y = Math.max(6, E.y - r.height - 12);
    }
    caixa.style.left = Math.round(x) + 'px';
    caixa.style.top = Math.round(y) + 'px';
  }
  document.addEventListener('mousemove', function(ev){
    E.x = ev.clientX; E.y = ev.clientY;
    var a = achar(ev.target);
    if(!a){ if(E.alvo) limpar(); return; }
    if(!E.alvo || a.el !== E.alvo.el || a.svg !== E.alvo.svg){
      limpar();
      E.alvo = a; E.texto = a.texto;
      E.tempo = setTimeout(mostrar, ATRASO);
      return;
    }
    if(a.texto !== E.texto){ E.texto = a.texto; if(E.aberta) mostrar(); }
    if(!E.aberta && !E.tempo){ E.tempo = setTimeout(mostrar, ATRASO); }
  }, true);
  document.addEventListener('mouseout', function(ev){
    if(!ev.relatedTarget) limpar();
  }, true);
  function mostrar_no_foco(el, onde){
    var a = achar(el);
    if(!a) return;
    var r = onde.getBoundingClientRect();
    limpar();
    E.alvo = a; E.texto = a.texto; E.peloFoco = true;
    E.x = r.left - 14; E.y = r.bottom - 16;
    mostrar();
  }
  document.addEventListener('focusin', function(ev){
    var el = ev.target, visivel = false;
    try { visivel = !!(el && el.matches && el.matches(':focus-visible')); } catch(_){ visivel = false; }
    if(visivel && window.__hefFocoDoCodigo !== el) mostrar_no_foco(el, el);
  }, true);
  document.addEventListener('focusout', function(){
    if(E.peloFoco){ E.peloFoco = false; limpar(); }
  }, true);
  document.addEventListener('mousedown', function(){ esconder(); }, true);
  document.addEventListener('wheel', function(){ esconder(); }, true);
  document.addEventListener('scroll', function(){ esconder(); }, true);
  document.addEventListener('keydown', function(){ esconder(); }, true);
  window.addEventListener('blur', function(){ limpar(); });

  var colhidas = colher(document);

  window.__hefDica = {
    instalada: true,
    colhidas: colhidas,
    aberta: function(){ return E.aberta; },
    texto: function(){ return E.aberta ? E.texto : ''; },
    quantas: function(){ return E.abriu; },
    focar: mostrar_no_foco,
    varrer: function(){
      if(E.alvo && !document.contains(E.alvo.el)){
        esconder(); E.alvo = null; E.texto = '';
      }
      if(document.querySelector('[title]')
         || document.querySelector('svg title:not([data-hef-dica])')){
        window.__hefDica.colhidas += colher(document);
      }
    },
    trocar: function(el, t){
      trocar_nome(el, String(t || ''));
      if(E.alvo && E.alvo.el === el){
        E.texto = String(t);
        if(E.aberta) caixa.textContent = E.texto;
      }
    },
  };
  return 'ok';
})();
"""


def _com_dono(ctx: pacotes.Contexto) -> list[str]:
    prefs: list[str] = []
    por_uniq = {str(c.get("uniq") or ""): c.get("pref") for c in ctx.mesa}
    for c in ctx.conectados:
        pref = por_uniq.get(str(c.get("uniq") or ""))
        if pref:
            prefs.append(str(pref))
    return prefs


class _EscolhaDaFita:
    def __init__(self) -> None:
        self.uniq = ""


ESCOLHA_DA_FITA = _EscolhaDaFita()


def _escolher_na_fita(ctx: pacotes.Contexto, o: dict[str, Any],
                      ipc: Any) -> dict[str, Any]:
    pref = str(o.get("pref") or "").strip()
    for c in ctx.mesa:
        if str(c.get("pref") or "") == pref:
            ESCOLHA_DA_FITA.uniq = norm_mac(str(c.get("uniq") or "")) or ""
            return {"recado": f"Esta aba passa a mirar o {pref.upper()}."}
    raise ValueError(
        f"o chip {pref!r} não está na mesa de agora — o controle saiu entre o "
        f"desenho da fita e o clique.")


def _registrar_a_fita() -> None:
    if ("*", monta.GESTO_DA_FITA) not in pacotes.GESTOS:
        pacotes.gesto("*", monta.GESTO_DA_FITA)(_escolher_na_fita)


_FECHAR_A_JANELA: list[Callable[[], None]] = []

ITENS_DO_MENU_NA_SISTEMA = {
    "menu-atualizar": "atualizar",
    "menu-desligar": "parar-ou-retomar",
    "menu-reiniciar": "reiniciar",
}

ITENS_DO_MENU_NA_JOGAR = {
    "menu-reconectar": "reconectar",
}

O_QUE_O_MENU_MEXE = {
    "menu-desligar": "para ou liga o serviço do Hefesto pela aba Sistema",
    "menu-reiniciar": "reinicia o serviço do Hefesto pela aba Sistema",
    "menu-fechar": "fecha a janela do Hefesto",
}


def o_pedido_de_um_por_vez(pagina: str, nome: str, alvo: str) -> tuple[str, str, str] | None:
    if nome in ITENS_DO_MENU_NA_SISTEMA:
        pagina, nome = "09-sistema.html", ITENS_DO_MENU_NA_SISTEMA[nome]
    elif nome in ITENS_DO_MENU_NA_JOGAR:
        pagina, nome = "01-jogar.html", ITENS_DO_MENU_NA_JOGAR[nome]
    if (pagina, nome) not in pacotes.UM_POR_VEZ:
        return None
    return (pagina, nome, alvo)


def a_recusa_volta(piloto: Any, pagina: str, nome: str, alvo: str,
                   erro: BaseException) -> bool:
    piloto._recusou_dizendo(pagina, nome, alvo, erro)
    campo = str(getattr(erro, "campo", "") or "")
    if campo:
        _esquecer_a_pintura(piloto)
        piloto._js(f"window.__hef && window.__hef.focoNoCampo({_json(campo, pagina=pagina)})")
    return False


def pousar_o_pedido(piloto: Any, pedido: tuple[str, str, str] | None, voo: str,
                    certo: bool | None) -> bool:
    juntos: list[str] = []
    if pedido is not None:
        juntos = vars(piloto).get("_pedidos_no_ar", {}).pop(pedido, [])
    piloto._pousou(voo, certo)
    for outro in juntos:
        piloto._pousou(outro, certo)
    return False


def _gesto_do_menu(nome_na_aba: str, aba: str = "09-sistema.html",
                   ) -> Callable[[Any, dict[str, Any], Any], Any]:
    def agir(ctx: Any, o: dict[str, Any], ipc: Any) -> Any:
        return pacotes.GESTOS[(aba, nome_na_aba)](ctx, o, ipc)
    return agir


def _fechar_pelo_menu(ctx: Any, o: dict[str, Any], ipc: Any) -> None:
    if _FECHAR_A_JANELA:
        GLib.idle_add(_FECHAR_A_JANELA[0])


def _registrar_o_menu() -> None:
    for gesto_do_menu, na_sistema in ITENS_DO_MENU_NA_SISTEMA.items():
        if ("*", gesto_do_menu) not in pacotes.GESTOS:
            pacotes.gesto("*", gesto_do_menu, grava=O_QUE_O_MENU_MEXE.get(gesto_do_menu, ""))(
                _gesto_do_menu(na_sistema))
    for gesto_do_menu, na_jogar in ITENS_DO_MENU_NA_JOGAR.items():
        if ("*", gesto_do_menu) not in pacotes.GESTOS:
            pacotes.gesto("*", gesto_do_menu)(_gesto_do_menu(na_jogar, "01-jogar.html"))
    if ("*", "menu-fechar") not in pacotes.GESTOS:
        pacotes.gesto("*", "menu-fechar", grava=O_QUE_O_MENU_MEXE["menu-fechar"])(
            _fechar_pelo_menu)


def _a_fita_desta_pagina_escolhe(pagina: str) -> bool:
    try:
        return monta.a_fita_escolhe(pagina)
    except SystemExit:
        return False


def _pref_escolhido(mesa: list[dict[str, Any]]) -> str:
    if not mesa:
        return "todos"
    se = ESCOLHA_DA_FITA.uniq
    if se:
        for c in mesa:
            if norm_mac(str(c.get("uniq") or "")) == se:
                return str(c["pref"])
    return str(mesa[0]["pref"])


NAO_ACHEI = "NAO ACHEI NA PAGINA"
ACHEI_ESCONDIDO = "ACHEI ESCONDIDO NA PAGINA"

SELETOR = ("(function(p){const t=window.__hefTocar;const el=t.achar(document,p);"
           "if(!el) return 'NAO ACHEI NA PAGINA';"
           "const visto=el.getClientRects().length>0"
           "&&getComputedStyle(el).visibility!=='hidden';"
           "t.tocar(el,p);return visto?'achou':'ACHEI ESCONDIDO NA PAGINA';})(%s)")


@dataclasses.dataclass(frozen=True)
class AlvoSemElemento:
    nome: str
    pagina: str
    forma: str


def _forma_do_endereco(pedido: str) -> str:
    if "@" not in pedido:
        return "gesto"
    return "gesto@linha=valor" if "=" in pedido.split("@", 1)[1] else "gesto@linha"


def _registrar_o_alvo_sem_elemento(
    alvos: list[AlvoSemElemento], pagina: str, nome: str, resposta: Any
) -> bool:
    if str(resposta).strip() != NAO_ACHEI:
        return False
    if not any(a.nome == nome and a.pagina == pagina for a in alvos):
        alvos.append(AlvoSemElemento(nome, pagina, _forma_do_endereco(nome)))
    return True


def _a_resposta_do_clique(
    alvos: list[AlvoSemElemento], pendentes: list[str], pagina: str, nome: str,
    resposta: Any, erro: Any,
) -> None:
    if erro is not None:
        print(f"[prova] o clique em «{nome}» falhou: {erro}", file=sys.stderr)
        return
    if nome in pendentes:
        pendentes.remove(nome)
    if str(resposta).strip() == ACHEI_ESCONDIDO:
        print(f"[prova] o alvo «{nome}» está escondido em {pagina}: o clique foi sem ninguém o ver")
    _registrar_o_alvo_sem_elemento(alvos, pagina, nome, resposta)


def _reprovas_dos_alvos(alvos: list[AlvoSemElemento], pendentes: list[str]) -> list[str]:
    linhas = [f"REPROVA: o alvo «{a.nome}» não existe em {a.pagina}" for a in alvos]
    linhas += [f"REPROVA: a prova fechou antes de a página responder o clique em «{n}»"
               for n in pendentes]
    return linhas

CLIQUE_COM_ALVO = r"""
(function(g, prefs){
  const t = window.__hefTocar;
  if(!t) return 'SEM O TOCAR';
  for(const p of prefs){
    for(const bloco of document.querySelectorAll('[data-controle="' + p + '"]')){
      const dentro = t.achar(bloco, g);
      if(dentro){ window.__hef.alvoPadrao = p; t.tocar(dentro, g); return 'no bloco de ' + p; }
    }
  }
  const el = t.achar(document, g);
  if(!el) return 'NAO ACHEI NA PAGINA';
  const dono = el.closest(
    '[data-uniq],[data-controle=""],[data-controle="p1"],[data-controle="p2"],[data-controle="p3"],[data-controle="p4"]');
  if(dono){
    const q = dono.dataset.controle || dono.dataset.uniq || '';
    window.__hef.alvoPadrao = q;
    t.tocar(el, g);
    return 'no bloco de ' + q;
  }
  window.__hef.alvoPadrao = prefs[0] || '';
  t.tocar(el, g);
  return 'ALVO FORCADO ' + (prefs[0] || '(mesa vazia)');
})(%s, %s)
"""

GESTO_DO_START = "salvar-e-aplicar"

NAV_INSTALAR = r"""
(function(){
  if(window.__hefNav) return;
  const SEL = '[data-gesto],[data-modo],[data-hef-gesto],[data-papel],[data-forca],' +
    '[data-player],[data-sensor],[data-rota],[data-mudo],[data-mic-modo],[data-v],' +
    '.r-aplicar,.r-salvar,.r-importar,.r-exportar,a[href],button';
  const MAIS = 'summary,label[for]';
  const NATIVOS = 'select,input[type="radio"],input[type="checkbox"],label:not([for])';
  const ORDEM = 'li[draggable="true"],[draggable="true"][data-hef-ordem]';
  const TECLA = '[draggable="true"][tabindex]:not(li,a,button,input,select)';
  const TUDO = SEL + ',' + MAIS + ',' + NATIVOS + ',' + ORDEM + ',' + TECLA;
  function item_da_ordem(el){
    return el.matches('li') ? el : (el.closest(el.dataset.hefOrdem || '*') || el);
  }
  const DADOS = SEL.split(',').filter(function(q){ return /^\[data-|^\.r-/.test(q); }).join(',');
  function aberta(){
    for(const d of document.querySelectorAll('[role="dialog"],.tela-nova')){
      if(d.getAttribute('aria-hidden') !== 'true' && !d.hasAttribute('inert') && presente(d)) return d;
    }
    return null;
  }
  function presente(el){
    return el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
  }
  function visivel(el){
    if(el.closest('[aria-hidden="true"],[inert],[hidden]')) return false;
    if(el.disabled) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden';
  }
  function alvo_do_rotulo(el){
    const alvo = el.getAttribute('for') !== null ? document.getElementById(el.getAttribute('for'))
      : el.querySelector('input[type="checkbox"],input[type="radio"]');
    return alvo || null;
  }
  function marca_de_verdade(el){
    if(el.tagName !== 'INPUT' || (el.type !== 'checkbox' && el.type !== 'radio')) return true;
    const e = getComputedStyle(el), r = el.getBoundingClientRect();
    return e.opacity !== '0' && e.pointerEvents !== 'none' && r.width >= 4 && r.height >= 4;
  }
  function rotulo_de_caixa(el){
    if(!marca_de_verdade(el)) return false;
    if(el.tagName !== 'LABEL' || el.matches(DADOS)) return true;
    const alvo = alvo_do_rotulo(el);
    if(!alvo || alvo.tagName !== 'INPUT' || (alvo.type !== 'checkbox' && alvo.type !== 'radio')) return false;
    if(!(el.textContent || '').trim() && !el.getAttribute('aria-label')) return false;
    if(/^(help|default)$/.test(getComputedStyle(el).cursor)) return false;
    return !(alvo.matches(TUDO) && visivel(alvo) && marca_de_verdade(alvo));
  }
  function dono(el){
    let b = el.closest('[data-controle]');
    while(b && !/^p[1-4]$/.test(b.dataset.controle || '')){
      b = b.parentElement ? b.parentElement.closest('[data-controle]') : null;
    }
    return b ? b.dataset.controle : '';
  }
  function nome(el){
    const d = el.dataset;
    const r = Array.from(el.classList).find(function(k){ return k.indexOf('r-') === 0; }) || '';
    const sem = el.getAttribute('href') || el.id || el.getAttribute('for') ||
      (el.textContent || '').trim().slice(0, 24);
    const item = el.matches(ORDEM) ? item_da_ordem(el).dataset : {};
    const ordem = item.hefPerfil || item.id || '';
    return [dono(el), d.gesto || d.hefGesto || d.papel || d.modo || d.forca || d.player ||
            d.sensor || d.rota || d.mudo || d.micModo || r || sem, d.campo || '', d.v || ordem].join('|');
  }
  function lista(){
    const raiz = aberta() || document;
    const vistos = {};
    const fora = [];
    for(const el of raiz.querySelectorAll(TUDO)){
      if(el.dataset.campo === 'fita-chip' || el.closest('.fita') || !visivel(el) ||
          !rotulo_de_caixa(el)) continue;
      const base = nome(el);
      vistos[base] = (vistos[base] || 0) + 1;
      fora.push({el: el, endereco: base + '#' + vistos[base]});
    }
    return fora;
  }
  function achar(endereco){
    for(const c of lista()) if(c.endereco === endereco) return c.el;
    return null;
  }
  let estilos = new Map();
  let rolos_vistos = 0;
  function estilo(el){
    let e = estilos.get(el);
    if(!e){ e = getComputedStyle(el); estilos.set(el, e); }
    return e;
  }
  function rolos(el){
    const fora = [];
    if(estilo(el).position === 'fixed') return fora;
    for(let a = el.parentElement; a && a !== document.body && a !== document.documentElement;
        a = a.parentElement){
      const e = estilo(a);
      if(/auto|scroll/.test(e.overflowY + ' ' + e.overflowX) &&
          (a.scrollHeight > a.clientHeight + 1 || a.scrollWidth > a.clientWidth + 1)) fora.push(a);
      if(e.position === 'fixed') break;
    }
    return fora;
  }
  function vao(a){
    const r = a.getBoundingClientRect();
    const l = r.left + a.clientLeft, t = r.top + a.clientTop;
    return {l: l, t: t, r: l + a.clientWidth, b: t + a.clientHeight};
  }
  function a_parte_vista(el){
    const r = el.getBoundingClientRect();
    let l = Math.max(r.left, 0), t = Math.max(r.top, 0);
    let d = Math.min(r.right, innerWidth), b = Math.min(r.bottom, innerHeight);
    for(const a of rolos(el)){
      const v = vao(a);
      l = Math.max(l, v.l); t = Math.max(t, v.t); d = Math.min(d, v.r); b = Math.min(b, v.b);
    }
    return {x: l, y: t, w: Math.max(0, d - l), h: Math.max(0, b - t)};
  }
  function rolo_de(el){
    const a = rolos(el)[0];
    if(!a) return '';
    if(!a.__hefRolo) a.__hefRolo = 'r' + (++rolos_vistos);
    return a.__hefRolo;
  }
  function rolar_ate(el){
    for(const a of rolos(el)){
      const r = el.getBoundingClientRect(), v = vao(a);
      if(r.bottom > v.b) a.scrollTop += Math.min(r.bottom - v.b, r.top - v.t);
      else if(r.top < v.t) a.scrollTop -= v.t - r.top;
      if(r.right > v.r) a.scrollLeft += Math.min(r.right - v.r, r.left - v.l);
      else if(r.left < v.l) a.scrollLeft -= v.l - r.left;
    }
  }
  window.__hefNav = {
    ler: function(){
      estilos = new Map();
      return JSON.stringify({
        popup: !!aberta(), largura: innerWidth, altura: innerHeight,
        caixas: lista().map(function(c){
          const r = c.el.getBoundingClientRect();
          const v = a_parte_vista(c.el);
          const tag = c.el.tagName.toLowerCase();
          const convite = tag === 'select' && !!c.el.options[0] && c.el.options[0].value === '';
          const marcavel = tag === 'label' ? alvo_do_rotulo(c.el) : c.el;
          const radio = !!marcavel && marcavel.tagName === 'INPUT' && marcavel.type === 'radio';
          const tipo = radio ? 'uma-de' : tag === 'select' ? (convite ? 'lista-de-gesto' : 'lista')
            : (tag === 'input' && c.el.type === 'range') ? 'trilho'
            : c.el.matches(ORDEM) ? 'ordem' : '';
          return {endereco: c.endereco, x: r.left, y: r.top, w: r.width, h: r.height,
                  vx: v.x, vy: v.y, vw: v.w, vh: v.h, rolo: rolo_de(c.el),
                  tipo: tipo, dono: dono(c.el), grupo: radio ? (marcavel.name || '') : ''};
        })
      });
    },
    aplicar: function(ops, molduras){
      for(const op of ops){
        if(op.op === 'fechar'){
          const d = aberta();
          const f = d && d.querySelector('.fechar');
          if(f) f.click();
          else document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
        } else {
          const el = achar(op.endereco);
          if(!el) continue;
          if(op.op === 'clicar'){
            if(window.__hef && op.pref) window.__hef.alvoPadrao = op.pref;
            if(window.__hef) window.__hef.peloControle = op.pref || '';
            try{
              if(el.matches(TECLA))
                el.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}));
              else el.click();
            } finally { if(window.__hef) window.__hef.peloControle = ''; }
          } else if(op.op === 'desmarcar'){
            if(el.__hefAntes !== undefined) el.selectedIndex = el.__hefAntes;
            delete el.__hefAntes;
          } else if(op.op === 'entregar'){
            const antes = el.__hefAntes;
            delete el.__hefAntes;
            if(antes !== undefined && el.selectedIndex !== antes)
              el.dispatchEvent(new Event('change', {bubbles: true}));
          } else if(op.op === 'escolha' || op.op === 'marcar'){
            if(op.op === 'marcar' && el.__hefAntes === undefined) el.__hefAntes = el.selectedIndex;
            const n = el.options.length;
            const escolhivel = function(o){
              return !o.disabled && !o.hidden &&
                !(o.parentElement && o.parentElement.tagName === 'OPTGROUP' && o.parentElement.disabled);
            };
            let i = el.selectedIndex;
            for(let k = 0; k < n; k++){
              i = ((i + op.passo) % n + n) % n;
              if(escolhivel(el.options[i])) break;
            }
            if(n && !escolhivel(el.options[i])) i = el.selectedIndex;
            if(i !== el.selectedIndex){
              el.selectedIndex = i;
              if(op.op === 'escolha') el.dispatchEvent(new Event('change', {bubbles: true}));
            }
          } else if(op.op === 'trilho'){
            if(op.passo > 0) el.stepUp(); else el.stepDown();
            el.dispatchEvent(new Event('input', {bubbles: true}));
            el.dispatchEvent(new Event('change', {bubbles: true}));
          } else if(op.op === 'pegar'){
            const it = item_da_ordem(el);
            el.__hefOrdemAntes = Array.prototype.indexOf.call(it.parentNode.children, it);
          } else if(op.op === 'mover' || op.op === 'devolver' || op.op === 'soltar'){
            const it = item_da_ordem(el);
            const pai = it.parentNode;
            const pares = Array.prototype.slice.call(pai.children);
            const i = pares.indexOf(it);
            let j = i;
            if(op.op === 'mover') j = i + op.passo;
            else if(el.__hefOrdemAntes !== undefined && op.op === 'devolver') j = el.__hefOrdemAntes;
            if(j >= 0 && j < pares.length && j !== i){
              pai.insertBefore(it, j > i ? pares[j].nextSibling : pares[j]);
            }
            const itens = Array.prototype.slice.call(pai.children);
            itens.forEach(function(x, k){
              const pos = x.querySelector('.pos');
              if(pos) pos.textContent = String(k + 1);
            });
            if(op.op !== 'mover'){
              const antes = el.__hefOrdemAntes;
              delete el.__hefOrdemAntes;
              const entrega = document.getElementById(el.dataset.hefOrdemEntrega || '');
              if(op.op === 'soltar' && antes !== undefined && itens.indexOf(it) !== antes){
                if(entrega){
                  entrega.value = itens.map(function(x){ return x.dataset.id; }).join(' ');
                  entrega.click();
                } else {
                  el.dataset.posNova = String(itens.indexOf(it) + 1);
                  el.click();
                }
              }
            }
          }
        }
      }
      this.molduras(molduras || []);
      return ops.length;
    },
    molduras: function(molduras){
      const oposta = function(cor){
        const k = document.createElement('i');
        k.style.color = cor || ''; document.body.appendChild(k);
        const v = (getComputedStyle(k).color.match(/\d+(\.\d+)?/g) || []).map(Number);
        k.remove();
        if(!cor || v.length < 3) return '#fff';
        return 'rgb(' + (255 - v[0]) + ',' + (255 - v[1]) + ',' + (255 - v[2]) + ')';
      };
      for(const m of document.querySelectorAll('.hef-nav-moldura')) m.remove();
      estilos = new Map();
      for(const m of molduras){
        const el = m.rolar ? achar(m.endereco) : null;
        if(el) rolar_ate(el);
      }
      const por = {};
      for(const m of molduras){
        const el = achar(m.endereco);
        if(!el) continue;
        const r = a_parte_vista(el);
        if(r.w <= 0 || r.h <= 0) continue;
        const n = por[m.endereco] = (por[m.endereco] || 0) + 1;
        const folga = 2 + (n - 1) * 4;
        const q = document.createElement('div');
        q.className = 'hef-nav-moldura';
        q.style.cssText = 'position:fixed;pointer-events:none;z-index:2147483000;' +
          'border-radius:8px;box-sizing:border-box;' +
          'left:' + (r.x - folga) + 'px;top:' + (r.y - folga) + 'px;' +
          'width:' + (r.w + 2 * folga) + 'px;height:' + (r.h + 2 * folga) + 'px;' +
          'border:' + (m.dentro ? 3 : 2) + 'px solid ' + (m.cor || 'var(--acento, #6aa0ff)') +
          (m.dentro ? ';box-shadow:0 0 0 3px ' + oposta(m.cor) : '');
        const p = document.createElement('span');
        p.textContent = (m.pref || '').toUpperCase();
        p.style.cssText = 'position:absolute;top:-10px;right:-6px;font:600 var(--letra-1)/14px sans-serif;' +
          'padding:0 4px;border-radius:6px;color:#fff;background:' + (m.cor || 'var(--acento, #6aa0ff)');
        q.appendChild(p);
        document.body.appendChild(q);
      }
    }
  };
})();
"""

NAV_LER = "window.__hefNav.ler()"

CLASSE_DO_CARREGANDO = "hef-carregando"

MARCAR_O_CARREGANDO = (
    "(function(){var h=document.documentElement;"
    f"if(h&&h.classList.contains('hef-esperando'))h.classList.add('{CLASSE_DO_CARREGANDO}');}})()"
)

PEDIR_A_PINTURA = r"""
(window.__hef && window.__hef.pintar) ? window.__hef.pintar(CARGA) : -1
"""

LER_CAMPOS = r"""
(function(){
  const fora = [];
  for(const el of document.querySelectorAll('[data-campo],[data-papel],[data-hef]')){
    const chave = el.dataset.campo || el.dataset.papel || el.dataset.hef || '';
    const bloco = el.closest(
      '[data-uniq],[data-controle=""],[data-controle="p1"],[data-controle="p2"],[data-controle="p3"],[data-controle="p4"]');
    const dono = bloco ? (bloco.dataset.controle || bloco.dataset.uniq || '') : '';
    const alvo = el.dataset.hefAlvo || 'texto';
    let v;
    if(alvo === 'largura'){ v = el.style.width; }
    else if(alvo === 'altura'){ v = el.style.height; }
    else if(alvo === 'valor'){ v = ('value' in el) ? String(el.value ?? '') : ''; }
    else if(alvo === 'posicao'){
      const px = el.style.getPropertyValue('--hef-x').trim().replace(/%$/, '');
      const py = el.style.getPropertyValue('--hef-y').trim().replace(/%$/, '');
      v = (px || py) ? (px + ',' + py) : '';
    }
    else if(alvo === 'cor'){ v = el.style.color; }
    else if(alvo === 'atributo'){
      const qual = (el.dataset.hefAtributo || '').trim().toLowerCase();
      v = el.getAttribute(qual) || '';
      if(!v && qual === 'title') v = el.getAttribute('data-hef-dica') || '';
    }
    else if(alvo === 'marcado'){
      v = el.checked ? 'sim' : '';
    }
    else if(alvo === 'classe'){
      const c = el.dataset.hefClasse || 'on';
      v = el.classList.contains(c) ? (el.dataset.hefQuando || 'sim') : '';
    }
    else { v = (el.textContent || '').replace(/\s+/g, ' ').trim(); }
    fora.push([chave, dono, alvo, v, el.dataset.hefVisto === '1']);
  }
  return JSON.stringify(fora);
})()
"""

VOLTAS_ATE_ASSENTAR = 20

RAJADA_DE_ESTADOS = 20

OBSERVAR_MUTACOES = r"""
(function(){
  window.__hef = window.__hef || {};
  if(window.__hef.observador){ window.__hef.observador.disconnect(); }
  const linhas = {};
  window.__hef.mutacoes = linhas;
  window.__hef.mutacoesTotal = 0;
  function endereco(no){
    let el = (no && no.nodeType === 1) ? no : (no ? no.parentElement : null);
    while(el && el.getAttribute){
      const c = el.getAttribute('data-campo') || el.getAttribute('data-papel')
                || el.getAttribute('data-hef');
      if(c) return c;
      if(el.classList && el.classList.contains('fita')) return '(a fita)';
      el = el.parentElement;
    }
    return '(sem endereco)';
  }
  function somar(campo, tipo, detalhe, nos){
    const k = campo + '|' + tipo + '|' + detalhe;
    let l = linhas[k];
    if(!l){ l = linhas[k] = {campo: campo, tipo: tipo, detalhe: detalhe,
                             n: 0, nos: 0}; }
    l.n += 1;
    l.nos += (nos || 0);
    window.__hef.mutacoesTotal += 1;
  }
  const obs = new MutationObserver(function(regs){
    for(const r of regs){
      const onde = endereco(r.target);
      if(r.type === 'attributes'){
        somar(onde, 'attributes', r.attributeName || '?', 0);
      } else if(r.type === 'childList'){
        somar(onde, 'childList', '(filhos)',
              r.addedNodes.length + r.removedNodes.length);
      } else {
        somar(onde, 'characterData', '(texto)', 0);
      }
    }
  });
  obs.observe(document.documentElement, {
    attributes: true, childList: true, characterData: true, subtree: true});
  window.__hef.observador = obs;
  window.__hef.mutacoesDesde = Date.now();
  return 'observando';
})()
"""

LER_MUTACOES = r"""
(function(){
  const h = window.__hef || {};
  const linhas = [];
  for(const k of Object.keys(h.mutacoes || {})) linhas.push(h.mutacoes[k]);
  linhas.sort(function(a, b){ return b.n - a.n; });
  return JSON.stringify({
    total: h.mutacoesTotal || 0,
    ms: Date.now() - (h.mutacoesDesde || Date.now()),
    blocos_adiados: h.blocosAdiados || 0,
    linhas: linhas
  });
})()
"""

ALVOS_DO_TAMANHO = (".janela", ".miolo", ".registro")

OBSERVAR_TAMANHO = r"""
(function(){
  window.__hef = window.__hef || {};
  if(window.__hef.observadorDeTamanho){ window.__hef.observadorDeTamanho.disconnect(); }
  const tabela = {};
  window.__hef.tamanhos = tabela;
  window.__hef.tamanhoDesde = Date.now();
  const ausentes = [];
  function ficha(nome){
    if(!tabela[nome]){
      tabela[nome] = {alvo: nome, n: 0, alturas: {}, larguras: {}, partiu: '', anterior: ''};
    }
    return tabela[nome];
  }
  function ver(nome, w, h, primeira){
    const f = ficha(nome);
    const caixa = w.toFixed(1) + 'x' + h.toFixed(1);
    if(primeira){ f.partiu = caixa; f.anterior = caixa;
      f.alturas[h.toFixed(1)] = 1; f.larguras[w.toFixed(1)] = 1; return; }
    if(caixa === f.anterior){ return; }
    f.anterior = caixa;
    f.n += 1;
    f.alturas[h.toFixed(1)] = (f.alturas[h.toFixed(1)] || 0) + 1;
    f.larguras[w.toFixed(1)] = (f.larguras[w.toFixed(1)] || 0) + 1;
  }
  const vistos = new Set();
  const obs = new ResizeObserver(function(regs){
    for(const r of regs){
      const nome = r.target.__hefNome;
      const primeira = !vistos.has(nome);
      vistos.add(nome);
      ver(nome, r.contentRect.width, r.contentRect.height, primeira);
    }
  });
  for(const sel of ALVOS){
    const el = document.querySelector(sel);
    if(!el){ ausentes.push(sel); continue; }
    el.__hefNome = sel;
    obs.observe(el);
  }
  ficha('(vista)');
  let primeiraVista = true;
  const aoVista = function(){
    ver('(vista)', window.innerWidth, window.innerHeight, primeiraVista);
    primeiraVista = false;
  };
  window.__hef.aoVista = aoVista;
  window.addEventListener('resize', aoVista);
  aoVista();
  window.__hef.observadorDeTamanho = obs;
  window.__hef.tamanhoAusentes = ausentes;
  return 'observando';
})()
""".replace("ALVOS", str(list(ALVOS_DO_TAMANHO)))

LER_TAMANHO = r"""
(function(){
  const h = window.__hef || {};
  const fichas = [];
  for(const k of Object.keys(h.tamanhos || {})) fichas.push(h.tamanhos[k]);
  return JSON.stringify({
    ms: Date.now() - (h.tamanhoDesde || Date.now()),
    ausentes: h.tamanhoAusentes || [],
    fichas: fichas
  });
})()
"""

_METODO_DO_GESTO = {
    "atualizar": "daemon.reload", "modo-dualsense": "gamepad.emulation.set",
    "modo-xbox": "gamepad.emulation.set", "modo-navegacao": "mouse.emulation.set",
    "hefesto": "native.mode.set", "ativar": "profile.switch",
    "aplicar": "profile.reaplicar", "reconectar": "coop.sync",
}

PERIGOSOS: set[tuple[str, str]]


def _achatar(o: Any, prefixo: str = "") -> dict[str, Any]:
    fora = {}
    if isinstance(o, dict):
        for k, v in o.items():
            fora.update(_achatar(v, f"{prefixo}.{k}" if prefixo else str(k)))
    elif isinstance(o, list):
        for i, v in enumerate(o[:4]):
            fora.update(_achatar(v, f"{prefixo}.{i}"))
    else:
        fora[prefixo] = o
    return fora


RUIDO = ("visto_ha_s", "ha_s", "_count", "nascimento", "age_sec", "uptime",
         "inputs.", "motion_", "forwards", "counters.", "_ultimos_",
         "lx", "ly", "rx", "ry", "l2_raw", "r2_raw", "buttons",
         "battery_pct", "bt_mic")


def _pagina_da_uri(uri: str | None) -> str:
    if not uri:
        return ""
    return uri.rstrip("/").split("/")[-1].split("?")[0].split("#")[0]


def _anotar_a_aba(pagina: str) -> None:
    from hefesto_dualsense4unix.app.actions.recarga_do_install import arquivo_da_aba

    with contextlib.suppress(OSError):
        alvo = arquivo_da_aba(os.getpid())
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text(pagina + "\n", encoding="utf-8")


MUDOS_SEGUIDOS_QUE_VOLTARAM = 3

DESFECHO_DA_DEMORA = "demorou"


def _o_servico_so_demorou(erro: BaseException) -> bool:
    from hefesto_dualsense4unix.app.ipc_bridge import PRAZO_VENCIDO

    return (isinstance(erro, PRAZO_VENCIDO)
            or isinstance(erro.__cause__, PRAZO_VENCIDO))


class UmaLinhaPorMudanca:
    def __init__(self, prefixo: str, anotar: Callable[[str], None] | None = None) -> None:
        self.prefixo = prefixo
        self._anotar = anotar or FolgaDoServicoMudo._ao_diario
        self._texto = ""
        self.falhas = 0
        self._desde = ""

    def falhou(self, erro: BaseException) -> None:
        texto = f"{self.prefixo} {erro}"
        if not self.falhas:
            self._desde = time.strftime("%H:%M:%S")
        self.falhas += 1
        if texto != self._texto:
            self._texto = texto
            self._anotar(texto)

    def voltou(self) -> None:
        if not self.falhas:
            return
        quantas = "1 leitura falhou" if self.falhas == 1 else f"{self.falhas} leituras falharam"
        self._anotar(f"{self.prefixo} voltou: {quantas} desde {self._desde}")
        self.falhas, self._texto = 0, ""


class FolgaDoServicoMudo:
    def __init__(
        self,
        folga: int = MUDOS_SEGUIDOS_QUE_VOLTARAM,
        anotar: Callable[[str], None] | None = None,
    ) -> None:
        self.folga = folga
        self.seguidos = 0
        self._ultimo_bom: dict[str, Any] | None = None
        self._anotar = anotar or self._ao_diario
        self._mostrando: str | None = None

    @staticmethod
    def _ao_diario(linha: str) -> None:
        print(linha, file=sys.stderr)

    def _passar_a(self, estado: str, linha: str) -> None:
        if self._mostrando != estado:
            if estado != "novo" or self._mostrando is not None:
                self._anotar(linha)
            self._mostrando = estado

    def respondeu(self, estado: dict[str, Any]) -> None:
        self.seguidos = 0
        self._ultimo_bom = estado
        self._passar_a("novo", "[tela] novo")

    def mudo(self, erro: BaseException) -> dict[str, Any]:
        self.seguidos += 1
        if (self._ultimo_bom is not None and self.seguidos <= self.folga
                and _o_servico_so_demorou(erro)):
            self._passar_a("velho", f"[tela] estado velho desde {time.strftime('%H:%M:%S')}")
            return self._ultimo_bom
        self._ultimo_bom = None
        self._passar_a("vazio", "[tela] vazio")
        return {}


RENOVAR_O_FOCO_S = 0.4
SO_ENVELHECEM = ("visto_ha_s",)
OS_HZ = ("hz", "hz_movimento", "hz_voz", "hz_por_controle")
SO_ANDAM = frozenset({
    "ha_s", "window_detect_useful_age_sec", "motion_hz", "motion_amostras", "reports_perdidos",
    "reports_estragados", "filas_do_gadget", "plays", "nao_nulos", "paradas"})
SO_SOMAM = ("_count", "_forwards", "_replicas")
IDADE_DO_MOTOR = "rumble_no_fisico_ha_s"
FAIXA_DO_TREMOR = {"gyro": 2.0, "accel": 0.02, **dict.fromkeys(("lx", "ly", "rx", "ry"), 2)}
NADA_MUDOU, TREMEU, MUDOU = range(3)
SEGUNDOS_DA_MESA_SEM_FOCO = 5.0


def a_mesa_do_estado(st: Any) -> tuple[tuple[Any, ...], ...]:
    controles = st.get("controllers") if isinstance(st, dict) else None
    if not isinstance(controles, list):
        return ()
    return tuple(sorted(
        ((str(c.get("uniq") or ""), bool(c.get("connected")), c.get("player_slot"),
          str(c.get("transport") or ""), c.get("battery_pct"), str(c.get("battery_state") or ""))
         for c in controles if isinstance(c, dict)), key=repr))


def as_pontes_do_estado(st: Any) -> tuple[tuple[Any, ...], ...]:
    governador = st.get("radio_governador") if isinstance(st, dict) else None
    if not isinstance(governador, dict):
        return ()
    return tuple(sorted(
        ((str(p.get("uniq") or ""), str(p.get("tipo") or ""), p.get("hz") is not None,
          bool(p.get("cedendo")), bool(p.get("pausada_pelo_sinal")))
         for publicado in governador.values() if isinstance(publicado, dict)
         for p in publicado.get("pontes") or () if isinstance(p, dict)), key=repr))


def o_que_a_janela_parada_repinta(st: Any) -> tuple[Any, ...]:
    return (a_mesa_do_estado(st), as_pontes_do_estado(st))


def _quanto_mudou(antes: Any, agora: Any, chave: str = "") -> int:
    if antes == agora or chave in SO_ENVELHECEM:
        return NADA_MUDOU
    if chave in SO_ANDAM or chave.endswith(SO_SOMAM):
        return TREMEU
    if chave == IDADE_DO_MOTOR and None not in (antes, agora):
        return TREMEU if agora > antes else MUDOU
    if chave in OS_HZ:
        return MUDOU if bool(antes) != bool(agora) or None in (antes, agora) else TREMEU
    if isinstance(antes, dict) and isinstance(agora, dict) and antes.keys() == agora.keys():
        return max(_quanto_mudou(antes[k], v, chave if chave in FAIXA_DO_TREMOR else str(k))
                   for k, v in agora.items())
    if isinstance(antes, list) and isinstance(agora, list) and len(antes) == len(agora):
        return max(_quanto_mudou(a, b, chave) for a, b in zip(antes, agora, strict=True))
    faixa = FAIXA_DO_TREMOR.get(chave)
    if faixa is None or not all(type(v) in (int, float) for v in (antes, agora)):
        return MUDOU
    return TREMEU if abs(agora - antes) <= faixa else MUDOU


class LeitorDoEstado:
    def __init__(
        self,
        ler: Callable[[], dict[str, Any]] | None = None,
        *,
        intervalo: float = TIQUE_MS / 1000.0,
        declarar_foco: Callable[[bool], Any] | None = None,
        avisar: Callable[[], Any] | None = None,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._canal = mesa_viva.CanalDoEstado()
        self._ler = ler if ler is not None else self._ler_o_pedido
        self._pedido: dict[str, bool] = {}
        self._esquecer_a_resposta = False
        self._avisar = avisar
        self._declarar_foco = (declarar_foco if declarar_foco is not None
                               else self._o_foco_pelo_canal)
        self._relogio = relogio
        self._foco_declarado: bool | None = None
        self._foco_em = float("-inf")
        self._renovar = False
        self._proxima_leitura = float("-inf")
        self._ativa = False
        self._toques: dict[str, dict[str, int]] = {}
        self._pulso = threading.Event()
        self._intervalo = intervalo
        self._trava = threading.Lock()
        self._estado: dict[str, Any] | None = None
        self._erro: BaseException | None = None
        self._geracao = 0
        self._o_que_a_tela_viu: Any = None
        self._a_tela_viu_em = float("-inf")
        self._ultima_viagem_ms = 0.0
        self._parar = threading.Event()
        self._a_vista = threading.Event()
        self._a_vista.set()
        self._acordar = threading.Event()
        self._fio: threading.Thread | None = None

    def ultimo(self) -> tuple[dict[str, Any] | None, BaseException | None, int]:
        with self._trava:
            return self._estado, self._erro, self._geracao

    def ultima_viagem_ms(self) -> float:
        with self._trava:
            return self._ultima_viagem_ms

    def definir_ativa(self, ativa: bool) -> None:
        with self._trava:
            mudou, self._ativa = self._ativa != bool(ativa), bool(ativa)
        if mudou:
            self._pulso.set()

    def ativa(self) -> bool:
        with self._trava:
            return self._ativa

    def definir_intervalo(self, intervalo: float) -> None:
        with self._trava:
            mais_curta, self._intervalo = intervalo < self._intervalo, float(intervalo)
        if mais_curta:
            self._pulso.set()

    def intervalo(self) -> float:
        with self._trava:
            return self._intervalo

    def definir_pedido(self, pedido: dict[str, bool]) -> None:
        with self._trava:
            mudou, self._pedido = pedido != self._pedido, dict(pedido)
            self._esquecer_a_resposta = self._esquecer_a_resposta or mudou
        if mudou:
            self._pulso.set()

    def pedido(self) -> dict[str, bool]:
        with self._trava:
            return dict(self._pedido)

    def _ler_o_pedido(self) -> dict[str, Any]:
        return mesa_viva.estado_do_daemon(params=self.pedido(), canal=self._canal)

    def _o_foco_pelo_canal(self, ativa: bool) -> Any:
        from hefesto_dualsense4unix.app.ipc_bridge import teto

        try:
            return self._canal.pedir("navegacao.foco", {"ativa": bool(ativa)},
                                     timeout=teto("navegacao.foco"))
        except mesa_viva.DaemonMudo as erro:
            return {"recusa": str(erro)}

    def ler_ja(self) -> None:
        self._pulso.set()

    def toques(self) -> dict[str, dict[str, int]]:
        with self._trava:
            return {u: dict(t) for u, t in self._toques.items()}

    def comecar(self) -> None:
        if self._fio is not None:
            return
        self._fio = pacotes.fios.soltar("hefesto-estado", self._laco)

    def parar(self, esperar_s: float = 0.0) -> None:
        self._parar.set()
        self._acordar.set()
        self._pulso.set()
        fio = self._fio
        if esperar_s > 0 and fio is not None and fio is not threading.current_thread():
            fio.join(esperar_s)

    def pausar(self) -> None:
        self._a_vista.clear()
        self._acordar.clear()

    def retomar(self) -> None:
        with self._trava:
            self._esquecer_a_resposta = True
        self._a_vista.set()
        self._acordar.set()

    def _uma_leitura(self) -> None:
        t0 = time.perf_counter()
        try:
            st = self._ler()
        except Exception as erro:
            with self._trava:
                self._estado, self._erro = None, erro
                self._geracao += 1
                self._ultima_viagem_ms = (time.perf_counter() - t0) * 1000
        else:
            self._declarar(st)
            with self._trava:
                novo = (self._esquecer_a_resposta or self._erro is not None
                        or self._estado is None or self._a_tela_precisa_ver(st))
                self._estado, self._erro, self._esquecer_a_resposta = st, None, False
                if novo:
                    self._mostrar_a_tela(st)
                self._ultima_viagem_ms = (time.perf_counter() - t0) * 1000

    def _a_tela_precisa_ver(self, st: Any) -> bool:
        quanto = _quanto_mudou(self._o_que_a_tela_viu, st)
        return quanto == MUDOU or (
            quanto == TREMEU
            and self._relogio() - self._a_tela_viu_em >= _segundos_do_tique_lento())

    def _mostrar_a_tela(self, st: Any) -> None:
        self._o_que_a_tela_viu, self._a_tela_viu_em = st, self._relogio()
        self._geracao += 1

    def _declarar(self, st: Any) -> None:
        nav = st.get("navegacao") if isinstance(st, dict) else None
        if not isinstance(nav, dict) or not isinstance(nav.get("interna_ligada"), bool):
            self._renovar = False
            return
        with self._trava:
            ativa = self._ativa
        agindo = nav.get("interna_ligada") is True and nav.get("interna") is True
        self._renovar = ativa and not agindo
        if not (ativa != self._foco_declarado or (ativa and agindo)
                or (ativa and self._relogio() - self._foco_em >= RENOVAR_O_FOCO_S)):
            return
        self._mandar_o_foco(ativa)

    def _mandar_o_foco(self, ativa: bool) -> None:
        self._foco_declarado, self._foco_em = ativa, self._relogio()
        resposta = self._declarar_foco(ativa)
        toques = resposta.get("toques") if isinstance(resposta, dict) else None
        if isinstance(toques, dict):
            with self._trava:
                self._toques = {str(u): {str(k): int(v or 0) for k, v in t.items()}
                                for u, t in toques.items() if isinstance(t, dict)}

    def _ler_e_avisar(self) -> None:
        antes = self.ultimo()[2]
        self._uma_leitura()
        if self._avisar is None or self.ultimo()[2] == antes:
            return
        try:
            self._avisar()
        except Exception as erro:
            print(f"[estado] o aviso da geração nova falhou: {erro}", file=sys.stderr)

    def _ler_a_mesa_e_avisar(self) -> None:
        if self._parar.is_set() or self._a_vista.is_set():
            return
        try:
            st = self._ler()
        except Exception:
            return
        with self._trava:
            if (self._erro is None and o_que_a_janela_parada_repinta(st)
                    == o_que_a_janela_parada_repinta(self._estado)):
                return
            self._estado, self._erro = st, None
            self._mostrar_a_tela(st)
        if self._avisar is not None:
            try:
                self._avisar()
            except Exception as erro:
                print(f"[estado] o aviso da mesa nova falhou: {erro}", file=sys.stderr)

    def _laco(self) -> None:
        self._ler_e_avisar()
        while not self._parar.is_set():
            if self._a_vista.is_set():
                if self._esperar_a_leitura():
                    continue
            else:
                self._canal.fechar()
                if not self._acordar.wait(SEGUNDOS_DA_MESA_SEM_FOCO):
                    self._ler_a_mesa_e_avisar()
                    continue
                self._acordar.clear()
            if self._parar.is_set():
                break
            self._ler_e_avisar()
            self._proxima_leitura = self._relogio() + self.intervalo()
        self._canal.fechar()

    def _esperar_a_leitura(self) -> bool:
        agora = self._relogio()
        if self._proxima_leitura == float("-inf"):
            self._proxima_leitura = agora + self.intervalo()
        espera = self._proxima_leitura - agora
        renova = self._foco_em + RENOVAR_O_FOCO_S - agora if self._renovar else espera
        if self._pulso.wait(max(0.0, min(espera, renova))):
            self._pulso.clear()
            return False
        if renova >= espera:
            return False
        if self._renovar and self.ativa():
            self._mandar_o_foco(True)
        return True


def _pintar_a_atualizacao(piloto: Any, ctx: Any) -> None:
    try:
        pacotes.atualizacoes.pintar(piloto.ponte, piloto.pagina, ctx)
    except (AttributeError, RuntimeError) as erro:
        print(f"[atualizações] a caixa não pintou: {erro}", file=sys.stderr)


def _pintar_os_primeiros_passos(piloto: Any, ctx: Any) -> None:
    try:
        pacotes.primeiros_passos.pintar(piloto.ponte, piloto.pagina, ctx)
    except (AttributeError, RuntimeError) as erro:
        print(f"[primeiros passos] a caixa não pintou: {erro}", file=sys.stderr)


MARCOS_DA_ABERTURA = ("committed", "abas", "carga", "bootstrap", "estado", "pintura")

PERGUNTA_DE_DENTRO = (
    "(function(){var t=performance.timing,n=t.navigationStart;"
    "function d(v){return v>0?Math.round(v-n):-1}"
    "var p=performance.getEntriesByType('paint').filter(function(e){"
    "return e.name==='first-contentful-paint'})[0];"
    "return JSON.stringify({resposta:d(t.responseEnd),interativo:d(t.domInteractive),"
    "dom:d(t.domContentLoadedEventEnd),carga:d(t.loadEventEnd),"
    "cor:p?Math.round(p.startTime):-1})})()"
)

ESPERA_DA_MEDIDA_DE_DENTRO_MS = 2000

PARCELAS_DE_DENTRO = (
    ("arquivo", None, "resposta"),
    ("parse", "resposta", "interativo"),
    ("roteiros", "interativo", "dom"),
    ("recursos", "dom", "carga"),
)


def _dentro_do_webkit(resposta: str | None) -> str:
    try:
        lido = json.loads(resposta or "")
    except ValueError:
        return ""
    if not isinstance(lido, dict):
        return ""
    partes = []
    for nome, de, ate in PARCELAS_DE_DENTRO:
        fim = lido.get(ate)
        inicio = 0 if de is None else lido.get(de)
        if (isinstance(fim, int) and isinstance(inicio, int) and fim >= 0 and inicio >= 0):
            partes.append(f"{nome} {fim - inicio}")
        else:
            partes.append(f"{nome} -")
    cor = lido.get("cor")
    partes.append(f"cor {cor}" if isinstance(cor, int) and cor >= 0 else "cor -")
    return " · ".join(partes)


def _marcar_a_abertura(piloto: Any, marco: str) -> None:
    abertura = vars(piloto).get("_abertura")
    if marco and abertura is not None and marco not in abertura:
        abertura[marco] = _agora(piloto)


def _a_carga_na_hora(pagina: str, ctx: Any, para_pref: dict[str, str]) -> dict[str, Any] | None:
    try:
        pacote = pacotes.pacote_da_pagina(pagina, ctx := pacotes.contexto_da_aba(pagina, ctx))
    except Exception as e:
        print(f"[{pagina}] o pacote levantou: {e}", file=sys.stderr)
        return None
    carga = pacotes.normalizar(pacote or {}, para_pref)
    for chave, valor in pacotes.topo(ctx).items():
        carga["mesa"].setdefault(chave, valor)
    alvo = _pref_escolhido(ctx.mesa) if _a_fita_desta_pagina_escolhe(pagina) else ""
    carga["alvo"] = "" if alvo == "todos" else alvo
    pacotes.apagar_os_lugares_sem_dono(carga, _com_dono(ctx), pagina=pagina)
    return carga


def a_aba_mostra_o_aparelho_vivo(piloto: Any, st: dict[str, Any]) -> bool:
    if piloto.pagina in ABAS_COM_O_APARELHO_VIVO:
        return True
    nav = st.get("navegacao") if isinstance(st, dict) else None
    leitor = getattr(piloto, "_estado_vivo", None)
    return bool(isinstance(nav, dict) and nav.get("interna_ligada")
                and leitor is not None and leitor.ativa())


def _contar_os_instrumentos(piloto: Any) -> None:
    for nome in ("_contar_mutacoes", "_contar_tamanho"):
        contar = getattr(piloto, nome, None)
        if contar is not None:
            contar()


def _marcar_o_carregando(piloto: Any) -> None:
    montagem = vars(piloto).get("_montagem")
    if (montagem is None or vars(piloto).get("_carregando_marcado")
            or getattr(piloto, "_pintada", None) is not None
            or not montagem.no_ar(piloto.pagina)):
        return
    piloto._carregando_marcado = True
    piloto.ponte.rodar(MARCAR_O_CARREGANDO)


def a_carga_e_devida(piloto: Any, estado_novo: bool) -> bool:
    if estado_novo or getattr(piloto, "_pintada", None) is None:
        return True
    pedida_em = getattr(piloto, "_carga_pedida_em", 0.0)
    return _agora(piloto) - pedida_em >= _segundos_do_tique_lento()


def _a_carga_montada_no_fundo(piloto: Any, ctx: Any, para_pref: dict[str, str],
                              pedir: bool = True) -> dict[str, Any] | None:
    from hefesto_dualsense4unix.interface.pacotes import em_fundo

    montagem = vars(piloto).get("_montagem")
    if montagem is None:
        montagem = piloto._montagem = em_fundo.Montagem()
    pagina = piloto.pagina

    def montar() -> dict[str, Any] | None:
        t0 = time.perf_counter()
        with em_fundo.cronometro() as etapas:
            carga = _a_carga_na_hora(pagina, ctx, para_pref)
        ms = (time.perf_counter() - t0) * 1000
        if ms > TIQUE_MS:
            partes = "".join(f" · {nome} {gasto:.0f}" for nome, gasto in etapas.items())
            print(f"[pacote lento] {pagina}: {ms:.0f} ms no fio do pacote{partes}, a janela "
                  f"seguiu", file=sys.stderr)
        return carga

    pronta = montagem.pegar(pagina)
    if pedir:
        piloto._montagem_devida = not montagem.pedir(pagina, montar)
    return pronta  # type: ignore[no-any-return]


TIQUES_ATE_O_REPOUSO = 30

ENTRADAS_EM_REPOUSO: dict[str, Any] = {
    "lx": 128, "ly": 128, "rx": 128, "ry": 128, "l2_raw": 0, "r2_raw": 0, "buttons": []}


def _em_repouso(st: dict[str, Any]) -> dict[str, Any]:
    solto = {**st, **{k: v for k, v in ENTRADAS_EM_REPOUSO.items() if k in st}}
    if isinstance(st.get("controllers"), list):
        controles = []
        for c in st["controllers"]:
            if isinstance(c, dict) and isinstance(c.get("inputs"), dict):
                entradas = {k: v for k, v in c["inputs"].items() if k not in ("gyro", "touchpad")}
                c = {**c, "inputs": {**entradas, **ENTRADAS_EM_REPOUSO}}
            controles.append(c)
        solto["controllers"] = controles
    return solto


def a_janela_para_sem_foco(args: Any, tela: Any) -> bool:
    janela = getattr(tela, "janela", None)
    return bool(not getattr(args, "na_frente", False)
                and not getattr(tela, "oculta", getattr(args, "oculta", False))
                and not getattr(args, "conta_tamanho", 0)
                and not getattr(args, "conta_mutacoes", 0)
                and not _em_modo_de_prova(args)
                and janela is not None and hasattr(janela, "is_active"))


class AVistaDaJanela:
    def __init__(self, *, mudou: Callable[[], Any], com_foco: bool = True) -> None:
        self._mudou = mudou
        self.com_foco = com_foco
        self.foco = not com_foco
        self.pagina_escondida = False
        self.parada = self._decidir()

    def focou(self, foco: bool) -> None:
        if self.com_foco:
            self.foco = bool(foco)
        self._reavaliar()

    def pagina(self, escondida: bool) -> None:
        self.pagina_escondida = bool(escondida)
        self._reavaliar()

    def _decidir(self) -> bool:
        return self.pagina_escondida or not self.foco

    def _reavaliar(self) -> None:
        parada = self._decidir()
        if parada != self.parada:
            self.parada = parada
            self._mudou()


class Piloto:
    SEGUNDOS_DE_ESPERA_DOS_EXTERNOS = 3.0
    _externos_sujos = False
    _steam_vista: tuple[Any, Any] | None = None
    _vigia_das_entradas: Any = None
    _hotplug_agendado = False

    TIQUES_ENTRE_CARGAS_INTEIRAS = 10
    CUSTOS_GUARDADOS = 6000

    def __init__(
        self,
        args: argparse.Namespace,
        *,
        relogio: Callable[[], float] = time.monotonic,
        agendar: Callable[[int, Callable[[], bool]], Any] = GLib.timeout_add,
    ) -> None:
        from collections import deque

        self._relogio = relogio
        self._agendar_o_tique = agendar
        self._abertura: dict[str, float] = {"piloto": relogio()}
        self.args = args
        self.pronto = False
        self._trocando = False
        self.agendado = False
        self.relatou = False
        self.pagina = PRIMEIRA
        self.voltas = 0
        self.pinturas: dict[str, ListaComTeto] = {}
        self.tiques: dict[str, int] = {}
        self.trocas: dict[str, int] = {}
        self.visitadas: list[str] = []
        self.custos: deque[float] = deque(maxlen=self.CUSTOS_GUARDADOS)
        self._abrir_o_relato(em_prova=_em_modo_de_prova(args))
        self.provas: list[dict[str, Any]] = []
        self.desfechos: dict[str, tuple[str, str]] = {}
        self._onde_clicou: dict[str, str] = {}
        self.alvos_sem_elemento: list[AlvoSemElemento] = []
        self._cliques_pendentes: list[str] = [
            g.strip() for g in (getattr(args, "prova_clique", "") or "").split(",") if g.strip()]
        self._vivos: dict[str, str] = {}
        self.vivos_descartados = 0
        self._fila: list[str] = []
        self.cravados: dict[str, list[regua_do_mockup._Campo]] = {}
        self.pristino: dict[str, list[list[str]]] = {}
        self.vereditos: dict[str, list[regua_do_mockup._Veredito]] = {}
        self.cegueiras: list[str] = []
        self._fila_de_abas: list[str] = []
        self._voltas_da_aba = 0
        self._medindo = False
        self._carga_de_agora: dict[str, Any] = {}
        self._mesa_de_agora: list[dict[str, Any]] = []
        self._voltas_do_contador = 0
        self._mutacoes_lidas = False
        self.mutacoes: dict[str, Any] = {}
        self._voltas_do_tamanho = 0
        self._tamanho_lido = False
        self.tamanhos: dict[str, Any] = {}
        self._tamanho_da_janela_ao_partir = 0
        self._mudo_de_proposito = False
        self.estados_simulados = 0
        self._pulados_por_voo = 0
        self._pulados_por_custo = 0
        self._pintura_no_ar = False
        self._pular = 0
        self._folga = FolgaDoServicoMudo()
        self._mudo_no_diario = UmaLinhaPorMudanca("[daemon mudo]")
        self._externos_no_diario = UmaLinhaPorMudanca("[externos] não li o inventário:")
        self._geracao_vista = 0
        self._st_de_agora: dict[str, Any] = {}
        self.custo_do_ipc: deque[float] = deque(maxlen=self.CUSTOS_GUARDADOS)
        self._escondida = False
        self._escondida_desde = 0.0
        self._repouso_pintado = True
        self._tiques_em_repouso = 0
        self._tique_armado = False
        self._tique_pedido = False
        self._tique_depois_do_voo = False
        self._montagem_devida = False
        self._geracao_na_volta: int | None = 0
        self._pintada: dict[tuple[str, ...], tuple[Any, Any]] | None = None
        self._ate_a_inteira = 0
        self._moldes: dict[str, frozenset[str]] = {}
        self._externos: list[dict[str, Any]] = []
        self._externos_no_ar = False
        self._carga_pedida_em = 0.0
        self._para_pref_de_agora: dict[str, str] | None = None

        self.tela = JanelaDaAba(
            arquivo=onde.pagina(PRIMEIRA, publicado=True),
            titulo_esperado=None,
            ao_carregar=self._instalar,
            ao_receber=self._gesto,
            ao_sair_da_aba=self._navegou,
            ao_morrer_a_pagina=self._a_pagina_morreu,
            oculta=args.oculta,
            esperar_a_pintura=True,
        )
        self.view = self.tela.view
        self.ponte = self.tela.ponte
        _FECHAR_A_JANELA[:] = [self.tela.fechar]
        self.view.connect("load-changed", self._carregou)
        self._abertura["janela"] = self._relogio()
        _importar_as_abas(self.tela)
        self._abertura["abas"] = self._relogio()
        from hefesto_dualsense4unix.interface.pacotes import em_fundo

        self._montagem = em_fundo.Montagem(avisar=self._a_carga_ficou_pronta)
        pacotes.fios.quem_espera(lambda: _pedir_o_tique(self, montar=True))
        self._ctx_de_agora = pacotes.Contexto(state={})
        self._estado_vivo = LeitorDoEstado(avisar=self._o_estado_mudou)
        self.tela.janela.connect("destroy", self._a_janela_saiu)
        if getattr(args, "cenario", "parado") == "mudo":
            self._tornar_o_servico_mudavel()
        self.leitor = mesa_viva.LeitorDeCor(ligado=not args.sem_cor)
        self._navegador = navegacao_interna.Navegador()
        self._selecoes = navegacao_interna.Selecoes()
        self._leiaute_no_ar = False
        self._atos_pendentes: list[navegacao_interna.Ato] = []
        self._com_molduras = False
        self._ligar_o_foco(args, getattr(self.tela, "janela", None))

        ponte.escolher_arquivo = self._escolher_arquivo
        ponte.salvar_arquivo = self._salvar_arquivo
        self._estado_vivo.comecar()

    def _dialogo(self, titulo: str, acao: Any, rotulo: str, *,
                 sugestao: str = "", padrao: str = "*") -> str | None:
        if self.args.oculta:
            print(f"[seletor] {titulo}: a janela está oculta, não abro diálogo",
                  file=sys.stderr)
            return None
        if threading.current_thread() is threading.main_thread():
            return self._dialogo_no_fio_da_janela(titulo, acao, rotulo,
                                                  sugestao=sugestao, padrao=padrao)
        pronto = threading.Event()
        volta: list[Any] = [None, None]

        def no_fio_da_janela() -> bool:
            try:
                volta[0] = self._dialogo_no_fio_da_janela(titulo, acao, rotulo,
                                                          sugestao=sugestao, padrao=padrao)
            except BaseException as erro:
                volta[1] = erro
            finally:
                pronto.set()
            return False

        GLib.idle_add(no_fio_da_janela)
        pronto.wait()
        if volta[1] is not None:
            raise volta[1]
        escolhido: str | None = volta[0]
        return escolhido

    def _dialogo_no_fio_da_janela(self, titulo: str, acao: Any, rotulo: str, *,
                                  sugestao: str, padrao: str) -> str | None:
        dlg = Gtk.FileChooserDialog(title=titulo, transient_for=self.tela.janela,
                                    action=acao)
        dlg.add_buttons("Cancelar", Gtk.ResponseType.CANCEL,
                        rotulo, Gtk.ResponseType.ACCEPT)
        if sugestao:
            dlg.set_current_name(pathlib.Path(sugestao).name)
            with contextlib.suppress(Exception):
                dlg.set_current_folder(str(pathlib.Path(sugestao).parent))
        if padrao != "*":
            f = Gtk.FileFilter()
            f.set_name(padrao)
            f.add_pattern(padrao)
            dlg.add_filter(f)
        try:
            escolhido = dlg.get_filename() if dlg.run() == Gtk.ResponseType.ACCEPT else None
        finally:
            dlg.destroy()
        return escolhido

    def _escolher_arquivo(self, titulo: str, padrao: str = "*", **_: Any) -> str | None:
        return self._dialogo(titulo, Gtk.FileChooserAction.OPEN, "Abrir", padrao=padrao)

    def _salvar_arquivo(self, titulo: str, sugestao: str = "", **_: Any) -> str | None:
        return self._dialogo(titulo, Gtk.FileChooserAction.SAVE, "Guardar",
                             sugestao=sugestao)

    def _com_uniq(self, o: dict[str, Any]) -> dict[str, Any]:
        pref = str(o.get("controle") or "")
        for c in self._mesa_de_agora:
            if c.get("pref") == pref or str(c.get("uniq") or "") == pref:
                return {**o, "uniq": str(c.get("uniq") or "")}
        return o

    def _gesto_vivo(self, o: dict[str, Any], pagina: str, nome: str) -> None:
        serial = str(o.get("vivo") or "")
        chave = str(o.get("vivoChave") or f"{pagina}:{nome}")
        acao = pacotes.gesto_da_pagina(pagina, nome)
        if acao is None:
            self.vivos_recusados.append(f"{pagina}:{nome} (sem dono)")
            print(f"[vivo sem dono] {pagina} · {nome} — o `data-hef-vivo` "
                  f"aponta para um gesto que ninguém registrou", file=sys.stderr)
            return
        grava = (pacotes.GESTOS_QUE_MEXEM.get((pagina, nome))
                 or pacotes.GESTOS_QUE_MEXEM.get(("*", nome)) or "")
        if grava:
            self.vivos_recusados.append(f"{pagina}:{nome} (grava: {grava})")
            print(f"[vivo recusado] {pagina} · {nome} declara gravação "
                  f"({grava}) — a quarta porta é de LEITURA, e o gesto dispararia a "
                  f"cada tecla", file=sys.stderr)
            return
        self._vivos[chave] = serial
        o = self._com_uniq(o)

        def trabalhar() -> None:
            try:
                resposta = acao(self._ctx_de_agora, o, ponte)
            except Exception as erro:
                self.vivos_recusados.append(
                    f"{pagina}:{nome} ({type(erro).__name__}: {erro})")
                print(f"[vivo falhou] {pagina} · {nome}: {erro}", file=sys.stderr)
            else:
                GLib.idle_add(
                    lambda r=resposta: self._vivo_voltou(pagina, nome, chave,
                                                         serial, r))

        pacotes.fios.soltar(f"hefesto-vivo-{nome}", trabalhar)

    def _vivo_voltou(self, pagina: str, nome: str, chave: str, serial: str,
                     resposta: object) -> bool:
        if self._vivos.get(chave) != serial:
            self.vivos_descartados += 1
            return False
        if not isinstance(resposta, dict) or not resposta:
            self.vivos_atendidos.append(f"{pagina}:{nome}")
            return False
        proibidas = [k for k in CHAVES_QUE_O_VIVO_RECUSA if k in resposta]
        if proibidas:
            self.vivos_recusados.append(
                f"{pagina}:{nome} (devolveu {', '.join(proibidas)})")
            print(f"[vivo recusado] {pagina} · {nome} devolveu "
                  f"{', '.join(proibidas)} — a quarta porta dispara a cada "
                  f"tecla, e essas chaves trocam HTML inteiro ou mandam "
                  f"frase", file=sys.stderr)
            return False
        self.vivos_atendidos.append(f"{pagina}:{nome}")
        _esquecer_a_pintura(self)
        self._js(f"window.__hef && window.__hef.pintar({_json(resposta, pagina=pagina)})")
        return False

    def _gesto(self, o: dict[str, Any]) -> None:
        if "gesto" not in o and o.get("visibilidade") in ("escondida", "vista"):
            self._vista.pagina(o.get("visibilidade") == "escondida")
            return
        if "gesto" not in o and isinstance(o.get("lembrar"), dict):
            self._lembrar_a_aba(str(o.get("pagina") or ""), o["lembrar"])
            return
        if _so_abre_a_lista(o):
            return
        _esquecer_a_pintura(self)
        self.gestos.append(o)
        nome = str(o.get("gesto") or "")
        pagina = str(o.get("pagina") or self.pagina)
        if str(o.get("vivo") or ""):
            self._gesto_vivo(o, pagina, nome)
            return
        voo = str(o.get("voo") or "")
        acao = pacotes.gesto_da_pagina(pagina, nome)
        if acao is None:
            self.recusados.append(f"{pagina}:{nome}")
            self.desfechos[f"{pagina}:{nome}"] = ("sem dono", "")
            print(f"[gesto sem dono] {pagina} · {nome} · {o.get('texto', '')!r}")
            self._pousou(voo, False)
            return
        from hefesto_dualsense4unix.app.ipc_bridge import ServicoDemorouError

        o = self._com_uniq(o)
        alvo = norm_mac(str(o.get("uniq") or "")) or ""
        pedido = o_pedido_de_um_por_vez(pagina, nome, alvo)
        no_ar: dict[tuple[str, str, str], list[str]] = vars(self).setdefault("_pedidos_no_ar", {})
        if pedido is not None and pedido in no_ar:
            no_ar[pedido].append(voo)
            print(f"[gesto repetido] {pagina} · {nome}: o mesmo pedido ainda não respondeu; "
                  f"este clique pousa com ele", file=sys.stderr)
            return
        if pedido is not None:
            no_ar[pedido] = []

        def trabalhar() -> None:
            desta_vez: tuple[str, str] = ("", "")
            so_armou = False
            demorou = False
            marca_do_gesto = gesto_de_agora.set(f"{pagina} · {nome}")
            try:
                resposta = acao(self._ctx_de_agora, o, ponte)
            except ServicoDemorouError as erro:
                demorou = True
                desta_vez = (DESFECHO_DA_DEMORA, str(erro))
                self.desfechos[f"{pagina}:{nome}"] = desta_vez
                print(f"[gesto demorou] {pagina} · {nome}: {erro}", file=sys.stderr)
            except Exception as erro:
                desta_vez = ("recusou dizendo", f"{type(erro).__name__}: {erro}")
                self.desfechos[f"{pagina}:{nome}"] = desta_vez
                GLib.idle_add(
                    lambda x=erro: a_recusa_volta(self, pagina, nome, alvo, x))
            else:
                desta_vez = ("aplicou", "")
                self.desfechos[f"{pagina}:{nome}"] = desta_vez
                so_armou = (isinstance(resposta, dict)
                            and bool(resposta.get(CHAVE_DO_CLIQUE_QUE_SO_ARMOU)
                                     or resposta.get(CHAVE_DO_NADA_A_GRAVAR)))
                GLib.idle_add(lambda r=resposta: self._deu_certo_dizendo(
                    pagina, nome, alvo, self._o_arranjo_relido(pagina, r)))
            finally:
                gesto_de_agora.reset(marca_do_gesto)
                leitor = getattr(self, "_estado_vivo", None)
                if leitor is not None:
                    leitor.ler_ja()
                if pagina in ABAS_COM_OS_EXTERNOS:
                    GLib.idle_add(self._pedir_os_externos_no_laco, "gesto")
                _pedir_o_tique(self, montar=True)
                certo: bool | None = (None if so_armou or demorou
                                      else desta_vez[0] == "aplicou")
                GLib.idle_add(lambda v=voo, c=certo: pousar_o_pedido(self, pedido, v, c))

        try:
            pacotes.despachar(pagina, nome, o, trabalhar)
        except BaseException:
            if pedido is not None:
                no_ar.pop(pedido, None)
            raise

    def _ligar_o_foco(self, args: Any, janela: Any) -> None:
        self._vista = AVistaDaJanela(mudou=self._a_vista_mudou,
                                     com_foco=a_janela_para_sem_foco(args, self.tela))
        if getattr(args, "na_frente", False):
            self._estado_vivo.definir_ativa(True)
        elif janela is not None and hasattr(janela, "is_active"):
            janela.connect("notify::is-active", self._o_foco_mudou)
            self._o_foco_mudou(janela, None)
        if self._vista.parada:
            self._a_vista_mudou()

    def _o_foco_mudou(self, janela: Any, _prop: Any) -> None:
        ativa = bool(janela.is_active())
        self._estado_vivo.definir_ativa(ativa)
        self._vista.focou(ativa)

    def _a_vista_mudou(self) -> None:
        self._a_janela_mudou(self._vista.parada)

    def _a_janela_mudou(self, escondida: bool) -> None:
        if escondida == self._escondida:
            return
        self._escondida = escondida
        _esquecer_a_pintura(self)
        if escondida:
            self._geracao_na_volta = None
            self._escondida_desde = _agora(self)
            self._repouso_pintado = False
            self._tiques_em_repouso = 0
            self._estado_vivo.pausar()
            _soltar_as_ondas()
            pacotes.largar_o_que_as_abas_seguram(ponte, mesa=self._mesa_de_agora)
            _pedir_o_tique(self)
            print("[janela] escondida: o tique parou", file=sys.stderr)
            return
        self._geracao_na_volta = self._estado_vivo.ultimo()[2]
        self._estado_vivo.retomar()
        _armar_o_tique(self)
        if getattr(self, "_externos_sujos", False):
            self._pedir_os_externos("volta")
        desde = getattr(self, "_escondida_desde", 0.0)
        ficou = _agora(self) - desde if desde else 0.0
        self._escondida_desde = 0.0
        print(f"[janela] à vista: o tique voltou · escondida por {ficou:.0f} s", file=sys.stderr)

    def _moldes_da_pagina(self) -> frozenset[str]:
        import re

        if self.pagina not in self._moldes:
            try:
                texto = onde.pagina(self.pagina, publicado=True).read_text(encoding="utf-8")
            except OSError:
                texto = ""
            self._moldes[self.pagina] = frozenset(
                re.findall(r'data-hef-molde-conta="([^"]+)"', texto))
        return self._moldes[self.pagina]

    def _pousou(self, voo: str, certo: bool | None = None) -> bool:
        if not voo:
            return False
        _esquecer_a_pintura(self)
        self._js(
            f"window.__hef && window.__hef.voltouDoVoo("
            f"{_json(voo, pagina=self.pagina)}, {_json(certo, pagina=self.pagina)})"
        )
        return False

    def _deu_certo(self, pagina: str, nome: str, resposta: object = None) -> bool:
        self.aplicados.append(f"{pagina}:{nome}")
        if isinstance(resposta, dict) and resposta:
            _esquecer_a_pintura(self)
            self._js(f"window.__hef && window.__hef.pintar({_json(resposta, pagina=pagina)}, true)")
            print(f"[gesto] {pagina} · {nome} → aplicado, e a resposta foi para a tela")
            return False
        print(f"[gesto] {pagina} · {nome} → aplicado")
        return False

    def _recusou_dizendo(self, pagina: str, nome: str, uniq: str,
                         erro: BaseException) -> bool:
        print(f"[gesto falhou] {pagina} · {nome}: {erro}", file=sys.stderr)
        return False

    def _deu_certo_dizendo(self, pagina: str, nome: str, uniq: str,
                           resposta: object = None) -> bool:
        frase = ""
        if isinstance(resposta, dict) and resposta.get(CHAVE_DO_NADA_A_GRAVAR):
            print(f"[gesto] {pagina} · {nome} → nada a gravar")
            return False
        if isinstance(resposta, dict):
            bruto = resposta.get("recado")
            if isinstance(bruto, str) and bruto.strip():
                frase = bruto.strip()
            fora_da_pintura = ("recado", CHAVE_DO_CLIQUE_QUE_SO_ARMOU)
            if any(k in resposta for k in fora_da_pintura):
                resposta = {k: v for k, v in resposta.items()
                            if k not in fora_da_pintura}
        if frase:
            print(f"[relato] {pagina} · {nome}: {frase}", file=sys.stderr)
        return self._deu_certo(pagina, nome, resposta)

    def _abrir_o_relato(self, em_prova: bool) -> None:
        teto = None if em_prova else TETO_DO_RELATO
        self._teto_do_relato = teto
        self.gestos: ListaComTeto = ListaComTeto(teto)
        self.aplicados: ListaComTeto = ListaComTeto(teto)
        self.recusados: ListaComTeto = ListaComTeto(teto)
        self.vivos_atendidos: ListaComTeto = ListaComTeto(teto)
        self.vivos_recusados: ListaComTeto = ListaComTeto(teto)

    def _contar_a_pintura(self, n: int) -> None:
        teto = getattr(self, "_teto_do_relato", TETO_DO_RELATO)
        self.pinturas.setdefault(self.pagina, ListaComTeto(teto)).append(n)

    def _a_pagina_morreu(self, motivo: str) -> None:
        print(f"[página morreu] {motivo} — a pintura pausou até a página voltar",
              file=sys.stderr)
        self.pronto = False


    def _navegou(self, titulo: str) -> None:
        print(f"[navegou] {titulo}")

    def _carregou(self, _view: Any, evento: Any) -> None:
        from gi.repository import WebKit2

        _marcar_a_abertura(self, {WebKit2.LoadEvent.COMMITTED: "committed",
                                  WebKit2.LoadEvent.FINISHED: "carga"}.get(evento, ""))
        if evento != WebKit2.LoadEvent.FINISHED:
            return
        self._instalada_nesta_carga = False
        nova = _pagina_da_uri(self.view.get_uri())
        if not nova or (nova == self.pagina and self.pronto):
            self._a_mesma_recarregou(nova)
            return
        if nova != self.pagina:
            pacotes.largar_o_que_as_abas_seguram(ponte, mesa=self._mesa_de_agora)
        self._trocando = False
        self.pagina = nova
        if not self.args.oculta:
            _anotar_a_aba(nova)
        if nova not in self.visitadas:
            self.visitadas.append(nova)
        self.pronto = False
        self._instalada_nesta_carga = True
        self._antes_de_instalar()

    def _a_mesma_recarregou(self, nova: str) -> None:
        from hefesto_dualsense4unix.interface import arranjo_desta_maquina

        if nova != arranjo_desta_maquina.PAGINA or nova != self.pagina or not self.pronto:
            return

        def respondeu(valor: Any, erro: Any) -> None:
            if erro is None and str(valor) == "false" and self.pagina == nova:
                self.pronto = False
                self._antes_de_instalar()

        self.ponte.perguntar("String(!!window.__hef)", respondeu)

    _ir_quando_confirmar = ""
    _instalada_nesta_carga = False

    def _instalar(self) -> None:
        pendente, self._ir_quando_confirmar = self._ir_quando_confirmar, ""
        if pendente and _a_pagina_pedida(pendente) != _pagina_da_uri(self.view.get_uri()):
            self._ir(pendente)
            return
        if not self._instalada_nesta_carga:
            self._antes_de_instalar()

    def _antes_de_instalar(self) -> None:
        self._voltas_do_contador = 0
        if self.args.prova_de_mockup and self.pagina not in self.pristino:
            pagina = self.pagina

            def retratou(valor: Any, erro: Any) -> None:
                self._leu_virgem(pagina, valor, erro)

            self.ponte.perguntar(LER_CAMPOS, retratou)
        self.ponte.rodar(_o_duplo_clique_do_sistema())
        self.ponte.perguntar(BOOTSTRAP, self._instalado)

    def _lembrar_a_aba(self, pagina: str, visto: dict[str, Any]) -> None:
        if not pagina or self._trocando or pagina != self.pagina:
            return
        memoria: dict[str, dict[str, Any]] = vars(self).setdefault("_memoria_das_abas", {})
        memoria[pagina] = {
            "secoes": {str(k): bool(v) for k, v in dict(visto.get("secoes") or {}).items()},
            "rolagem": {str(k): float(v) for k, v in dict(visto.get("rolagem") or {}).items()
                        if isinstance(v, int | float) and not isinstance(v, bool)},
            "foco": str(visto.get("foco") or ""),
        }

    def _repor_a_aba(self) -> None:
        memoria: dict[str, dict[str, Any]] = vars(self).setdefault("_memoria_das_abas", {})
        self.ponte.rodar(MEMORIA_DA_ABA % json.dumps(memoria.get(self.pagina)))

    def _dica_instalada(self, valor: Any, erro: Any) -> None:
        if erro is not None:
            self.cegueiras.append(f"{self.pagina}: a camada da dica não instalou — {erro}")
            print(f"ERRO: a camada da dica não instalou em {self.pagina}: {erro}",
                  file=sys.stderr)
            return
        resposta = str(valor)
        if resposta not in ("ok", "ja"):
            self.cegueiras.append(
                f"{self.pagina}: a camada da dica respondeu {resposta!r}")

    _arranjo_sem_a_mesa = False
    _leva_do_arranjo = 0

    def _entregar_o_arranjo(self) -> None:
        from hefesto_dualsense4unix.interface import arranjo_desta_maquina
        from hefesto_dualsense4unix.interface.pacotes.nome_do_jogador import mesa_com_o_nome

        pagina = self.pagina
        mesa = mesa_com_o_nome(getattr(self, "_mesa_de_agora", ()))
        self._arranjo_sem_a_mesa = not mesa
        self._leva_do_arranjo += 1
        leva = self._leva_do_arranjo

        def ler() -> None:
            dado, porque = arranjo_desta_maquina.lido_ou_porque(
                lambda: arranjo_desta_maquina.para_a_pagina(os_controles=lambda: mesa))
            GLib.idle_add(lambda: leva == self._leva_do_arranjo
                          and self._entregar(pagina, dado, porque=porque))

        pacotes.fios.soltar("arranjo-desta-maquina", ler)

    def _a_mesa_chegou_ao_mapa(self) -> None:
        from hefesto_dualsense4unix.interface import arranjo_desta_maquina

        if (self._arranjo_sem_a_mesa and self._mesa_de_agora
                and self.pagina == arranjo_desta_maquina.PAGINA):
            self._entregar_o_arranjo()

    def _entregar(self, pagina: str, dado: Any, *, reexame: bool = False,
                  como: str = "", porque: str = "") -> bool:
        from hefesto_dualsense4unix.interface import arranjo_desta_maquina

        if self.pagina != pagina:
            return False
        js = arranjo_desta_maquina.js_da_entrega(dado, reexame=reexame, como=como, porque=porque)
        self.ponte.perguntar(js, self._arranjo_entregue)
        return False

    def _o_arranjo_relido(self, pagina: str, resposta: object) -> object:
        from hefesto_dualsense4unix.interface import arranjo_desta_maquina as arranjo

        if pagina != arranjo.PAGINA or not isinstance(resposta, dict):
            return resposta
        modos = ((arranjo.CHAVE_DA_ENTREGA, arranjo.COMO_REEXAME),
                 (arranjo.CHAVE_DEPOIS_DE_GRAVAR, arranjo.COMO_GRAVOU))
        if arranjo.CHAVE_SEM_LEITURA in resposta:
            self._entregar(pagina, None, porque=str(resposta[arranjo.CHAVE_SEM_LEITURA]))
            return {k: v for k, v in resposta.items() if k != arranjo.CHAVE_SEM_LEITURA}
        achadas = [(chave, como) for chave, como in modos if chave in resposta]
        if not achadas:
            return resposta
        for chave, como in achadas:
            self._entregar(pagina, resposta[chave], como=como)
        return {k: v for k, v in resposta.items() if k not in dict(achadas)}

    def _arranjo_entregue(self, valor: Any, erro: Any) -> None:
        if erro is not None:
            self.cegueiras.append(f"{self.pagina}: o arranjo desta máquina não "
                                  f"chegou à página — {erro}")
            return
        if str(valor) != "ok":
            self.cegueiras.append(f"{self.pagina}: a página recusou o arranjo "
                                  f"desta máquina — respondeu {valor!r}")

    def _leu_virgem(self, pagina: str, valor: Any, erro: Any) -> None:
        import json

        if erro is not None:
            self.cegueiras.append(f"{pagina}: não li o DOM virgem — {erro}")
            self.pristino[pagina] = []
            return
        try:
            self.pristino[pagina] = json.loads(str(valor))
        except ValueError as e:
            self.cegueiras.append(f"{pagina}: o DOM virgem não veio em JSON — {e}")
            self.pristino[pagina] = []

    def _instalado(self, _valor: Any, erro: Any) -> None:
        if erro is not None:
            print(f"ERRO: o bootstrap não instalou em {self.pagina}: {erro}", file=sys.stderr)
            return
        if self._trocando:
            return
        self.pronto = True
        self._carregando_marcado = False
        _marcar_a_abertura(self, "bootstrap")
        self.ponte.perguntar(DICA_DA_CASA, self._dica_instalada)
        self._repor_a_aba()
        from hefesto_dualsense4unix.interface import arranjo_desta_maquina

        if self.pagina == arranjo_desta_maquina.PAGINA:
            self._entregar_o_arranjo()
        self._estado_vivo.comecar()
        _esquecer_a_pintura(self)
        pacotes.a_aba_abriu(self.pagina)
        self._vigiar_as_entradas()
        if self.pagina != vars(self).get("_aba_instalada"):
            self._aba_instalada = self.pagina
            self._pedir_os_externos("aba")
        _soltar_as_ondas()
        self._tique()
        _armar_o_tique(self)
        if not self.agendado:
            self.agendado = True
            self._agendar()

    def _contexto(self, st: dict[str, Any], *,
                  perguntar: bool = True) -> tuple[pacotes.Contexto, dict[str, str]]:
        ctx_conectados = [c for c in (st.get("controllers") or [])
                          if c.get("connected", True)]
        self.leitor.esquecer_ausentes(
            {str(c.get("uniq") or "") for c in ctx_conectados})
        if perguntar:
            self.leitor.disparar(ctx_conectados)
        conectados = ctx_conectados
        mesa = mesa_viva.mesa_do_estado(st, self.leitor.conhecidos())
        para_pref = {str(c.get("uniq") or ""): c["pref"] for c in mesa}
        ctx = pacotes.Contexto(state=st, mesa=mesa, conectados=conectados, estados={},
                               externos=list(self._externos), escolhido=_pref_escolhido(mesa))
        return ctx, para_pref

    def _pedir_os_externos(self, motivo: str) -> None:
        if self.pagina not in ABAS_COM_OS_EXTERNOS:
            return
        with Piloto._TRAVA_DOS_EXTERNOS:
            if self._escondida or self._externos_no_ar:
                self._externos_sujos = True
                return
            self._externos_sujos = False
            self._externos_no_ar = True

        def perguntar() -> None:
            try:
                r = ponte.resultado(
                    "controller.list",
                    timeout=self.SEGUNDOS_DE_ESPERA_DOS_EXTERNOS,
                    external=True,
                )
            except Exception as e:
                self._externos_no_diario.falhou(e)
                return
            finally:
                with Piloto._TRAVA_DOS_EXTERNOS:
                    self._externos_no_ar, de_novo = False, self._externos_sujos
                if de_novo:
                    GLib.idle_add(self._pedir_os_externos_no_laco, "de novo")
            self._externos_no_diario.voltou()
            from hefesto_dualsense4unix.app.actions.home_actions import externos_na_mesa

            bruto = r.get("external") if isinstance(r, dict) else None
            self._externos = externos_na_mesa(
                None, bruto if isinstance(bruto, list) else ())

        pacotes.fios.soltar(f"hefesto-externos-{motivo}", perguntar)

    _TRAVA_DOS_EXTERNOS = threading.Lock()

    def _pedir_os_externos_no_laco(self, motivo: str) -> bool:
        self._pedir_os_externos(motivo)
        return False

    def _vigiar_as_entradas(self) -> None:
        if self._vigia_das_entradas is not None:
            return
        from gi.repository import Gio

        try:
            vigia = Gio.File.new_for_path(RAIZ_DAS_ENTRADAS).monitor_directory(
                Gio.FileMonitorFlags.WATCH_MOVES, None)
        except (GLib.Error, OSError) as erro:
            print(f"[externos] sem vigia de {RAIZ_DAS_ENTRADAS}: {erro}", file=sys.stderr)
            self._vigia_das_entradas = False
            return
        vigia.connect("changed", self._uma_entrada_mudou)
        self._vigia_das_entradas = vigia

    def _uma_entrada_mudou(self, _vigia: Any, arquivo: Any, outro: Any, _evento: Any) -> None:
        nomes = [a.get_basename() or "" for a in (arquivo, outro) if a is not None]
        if not any(n.startswith(("event", "js")) for n in nomes) or self._hotplug_agendado:
            return
        self._hotplug_agendado = True

        def pedir() -> bool:
            self._hotplug_agendado = False
            self._pedir_os_externos("hotplug")
            return False

        GLib.timeout_add(ESPERA_DO_HOTPLUG_MS, pedir)

    def _da_resposta(
        self, st: dict[str, Any] | None, erro: BaseException | None
    ) -> dict[str, Any]:
        if erro is not None:
            self._mudo_no_diario.falhou(erro)
            return self._folga.mudo(erro)
        self._mudo_no_diario.voltou()
        bom = st if isinstance(st, dict) else {}
        self._folga.respondeu(bom)
        return bom

    def _a_janela_saiu(self, _janela: Any) -> None:
        self._estado_vivo.parar(esperar_s=SEGUNDOS_DO_LEITOR_NA_SAIDA)

    def _o_estado_mudou(self) -> None:
        _marcar_a_abertura(self, "estado")
        _pedir_o_tique(self)

    def _a_carga_ficou_pronta(self) -> None:
        _pedir_o_tique(self)

    def _estado_do_tique(self) -> dict[str, Any]:
        st_lido, erro_lido, geracao = self._estado_vivo.ultimo()
        if geracao != self._geracao_vista:
            self._geracao_vista = geracao
            self._st_de_agora = self._da_resposta(st_lido, erro_lido)
        return self._st_de_agora

    def _esperando_o_estado_novo(self) -> bool:
        if self._geracao_na_volta is None:
            return False
        if self._estado_vivo.ultimo()[2] == self._geracao_na_volta:
            return True
        self._geracao_na_volta = None
        return False

    def _o_que_mandar(self, carga: dict[str, Any]) -> dict[str, Any]:
        agora = _achatar_a_carga(carga)
        antes, self._pintada = self._pintada, agora
        self._ate_a_inteira -= 1
        if antes is None or self._ate_a_inteira <= 0:
            self._ate_a_inteira = self.TIQUES_ENTRE_CARGAS_INTEIRAS
            return carga
        dif = _o_que_mudou(antes, agora)
        if _a_diferenca_muda_a_forma(dif, self._moldes_da_pagina()):
            self._ate_a_inteira = self.TIQUES_ENTRE_CARGAS_INTEIRAS
            return carga
        return dif

    def _tique_do_relogio(self) -> bool:
        seguir = bool(self._tique())
        if not seguir:
            self._tique_armado = False
        return seguir

    def _tique(self) -> bool:
        if not self.pronto:
            return True
        parada = bool(getattr(self, "_escondida", False))
        if parada:
            if self._estado_vivo.ultimo()[2] != self._geracao_vista:
                self._repouso_pintado = False
                self._tiques_em_repouso = 0
                _armar_o_tique(self)
            if (getattr(self, "_repouso_pintado", True)
                    or self._tiques_em_repouso >= TIQUES_ATE_O_REPOUSO):
                return False
            self._tiques_em_repouso += 1
        elif self._esperando_o_estado_novo():
            return True
        if self._pintura_no_ar:
            self._pulados_por_voo += 1
            self._tique_depois_do_voo = True
            return True
        if self._pular > 0:
            self._pular -= 1
            self._pulados_por_custo += 1
            _pedir_o_tique(self)
            return True
        if self.args.prova_de_mockup:
            if self.pagina not in self.pristino:
                return True
            self._voltas_da_aba += 1
            if self._voltas_da_aba >= self.args.voltas_por_aba and not self._medindo:
                self._medindo = True
                pagina = self.pagina

                def mediu(valor: Any, erro: Any, p: str = pagina) -> None:
                    self._fechou_a_aba(p, valor, erro)

                self.ponte.perguntar(LER_CAMPOS, mediu)
        t0 = time.perf_counter()
        geracao = getattr(self, "_geracao_vista", 0)
        st = self._estado_do_tique()
        if parada:
            st = _em_repouso(st)
        elif geracao != getattr(self, "_geracao_vista", 0):
            _a_steam_mudou(self, st)
        viva = a_aba_mostra_o_aparelho_vivo(self, st)
        leitor = getattr(self, "_estado_vivo", None)
        if leitor is not None:
            leitor.definir_intervalo(TIQUE_MS / 1000.0 if viva else _segundos_do_tique_lento())
            definir_pedido = getattr(leitor, "definir_pedido", None)
            if definir_pedido is not None:
                definir_pedido(o_pedido_da_aba(self.pagina, viva))
        devida = (a_carga_e_devida(self, geracao != getattr(self, "_geracao_vista", 0))
                  or bool(getattr(self, "_montagem_devida", False)))
        if devida or getattr(self, "_para_pref_de_agora", None) is None:
            try:
                ctx, para_pref = (self._contexto(st, perguntar=False) if parada
                                  else self._contexto(st))
            except Exception as e:
                print(f"[mesa] não montou: {e}", file=sys.stderr)
                return True
            self._para_pref_de_agora = para_pref
        else:
            ctx, para_pref = self._ctx_de_agora, cast("dict[str, str]", self._para_pref_de_agora)
        t_ipc = (time.perf_counter() - t0) * 1000
        self._mesa_de_agora, self._ctx_de_agora = ctx.mesa, ctx
        self._a_mesa_chegou_ao_mapa()
        pacotes.bater_os_coracoes(ctx, ponte)
        _pintar_a_atualizacao(self, ctx)
        _pintar_os_primeiros_passos(self, ctx)
        self._navegar(st, ctx)
        t_pacote0 = time.perf_counter()
        if devida:
            self._carga_pedida_em = _agora(self)
        if pacotes.fios.no_fio_da_janela():
            montada = _a_carga_montada_no_fundo(self, ctx, para_pref, pedir=devida)
        else:
            montada = _a_carga_na_hora(self.pagina, ctx, para_pref) if devida else None
            self._montagem_devida = False
        t_pacote = (time.perf_counter() - t_pacote0) * 1000
        if montada is None:
            _marcar_o_carregando(self)
            _contar_os_instrumentos(self)
            return True
        carga = montada

        def contou(valor: Any, erro: Any) -> None:
            self._pintura_no_ar = False
            if getattr(self, "_tique_depois_do_voo", False):
                self._tique_depois_do_voo = False
                _pedir_o_tique(self)
            if erro is not None:
                _esquecer_a_pintura(self)
                print(f"[{self.pagina}] a pintura falhou: {erro}", file=sys.stderr)
                return
            try:
                n = int(str(valor))
            except (TypeError, ValueError):
                n = -1
            if n < 0:
                _esquecer_a_pintura(self)
                self.trocas[self.pagina] = self.trocas.get(self.pagina, 0) + 1
                return
            self.tiques[self.pagina] = self.tiques.get(self.pagina, 0) + 1
            pintou = getattr(vars(self).get("tela"), "pintou", None)
            if callable(pintou):
                pintou()
            if n > 0:
                self._contar_a_pintura(n)
                abertura = getattr(self, "_abertura", None)
                if abertura is not None and "pintura" not in abertura:
                    Piloto._contar_a_abertura(self)

        enviar = self._o_que_mandar(carga)
        if parada:
            self._repouso_pintado = True
            _soltar_as_ondas()
        if enviar:
            pedido = PEDIR_A_PINTURA.replace("CARGA", _json(enviar, pagina=self.pagina))
            self._pintura_no_ar = True
            self.ponte.perguntar(pedido, contou)
        else:
            self.tiques[self.pagina] = self.tiques.get(self.pagina, 0) + 1
        self._carga_de_agora = carga
        self.voltas += 1
        custo = (time.perf_counter() - t0) * 1000
        self.custos.append(custo)
        self.custo_do_ipc.append(t_ipc)
        if custo > TIQUE_MS:
            self._pular += 1
            viagem = getattr(getattr(self, "_estado_vivo", None), "ultima_viagem_ms", None)
            daemon_ms = viagem() if callable(viagem) else 0.0
            montagem = getattr(self, "_montagem", None)
            no_fundo = f" · no fundo {montagem.ultima_ms:.0f}" if montagem is not None else ""
            print(f"[tique lento] {self.pagina}: {custo:.0f} ms "
                  f"(pacote {t_pacote:.0f}{no_fundo} · contexto {t_ipc:.0f} · daemon "
                  f"{daemon_ms:.0f}) — teto {TIQUE_MS} ms, pulando o próximo · janela: "
                  f"{getattr(getattr(self, 'tela', None), 'mudancas_de_tamanho', 0)} "
                  f"mudança(s) de tamanho",
                  file=sys.stderr)
        _contar_os_instrumentos(self)
        return True

    def _contar_a_abertura(self) -> None:
        agora = _agora(self)
        self._abertura["pintura"] = agora
        pacotes.fios.soltar("hefesto-aquece-as-abas", _aquecer_as_abas)
        vida = _segundos_de_vida()
        piloto = self._abertura["piloto"]
        janela = self._abertura.get("janela", piloto)
        total = vida if vida is not None else agora - piloto
        importar = max(0.0, total - (agora - piloto))
        marcos = sorted((t, nome) for nome, t in self._abertura.items()
                        if nome in MARCOS_DA_ABERTURA)
        linha = (f"[abertura] primeira pintura em {total * 1000:.0f} ms "
                 f"(importar {importar * 1000:.0f} · janela {(janela - piloto) * 1000:.0f} "
                 f"· página {(agora - janela) * 1000:.0f}) · marcos: "
                 + " · ".join(f"{nome} {(t - piloto) * 1000:.0f}" for t, nome in marcos))
        ponte = vars(self).get("ponte")
        if ponte is None:
            print(linha, file=sys.stderr)
            return
        dita = [False]

        def dizer(resposta: str | None) -> None:
            if dita[0]:
                return
            dita[0] = True
            dentro = _dentro_do_webkit(resposta)
            print(linha + (f" · dentro do WebKit: {dentro}" if dentro else ""), file=sys.stderr)

        def respondeu(resposta: str | None, _erro: Exception | None) -> None:
            dizer(resposta)

        try:
            ponte.perguntar(PERGUNTA_DE_DENTRO, respondeu)
        except Exception:
            dizer(None)
            return
        if dita[0]:
            return
        def sem_resposta() -> bool:
            dizer(None)
            return False

        GLib.timeout_add(ESPERA_DA_MEDIDA_DE_DENTRO_MS, sem_resposta)

    def _contar_mutacoes(self) -> None:
        quantos = int(getattr(self.args, "conta_mutacoes", 0) or 0)
        if quantos <= 0 or self._mutacoes_lidas:
            return
        self._voltas_do_contador += 1
        if self._voltas_do_contador == VOLTAS_ATE_ASSENTAR:
            self.ponte.rodar(OBSERVAR_MUTACOES)
            print(f"[mutações] observando {self.pagina} por {quantos} tiques "
                  f"(~{quantos * TIQUE_MS / 1000:.0f} s), com a mesa parada")
        if self._voltas_do_contador >= VOLTAS_ATE_ASSENTAR + quantos:
            self._mutacoes_lidas = True
            self.ponte.perguntar(LER_MUTACOES, self._leu_mutacoes)

    def _tornar_o_servico_mudavel(self) -> None:
        lida = self._estado_vivo._ler

        def ler() -> dict[str, Any]:
            if self._mudo_de_proposito:
                raise TimeoutError("cenário: o serviço mudo de propósito")
            return lida()

        self._estado_vivo._ler = ler

    def _simular_um_estado_da_janela(self, n: int) -> bool:
        import types

        from gi.repository import Gdk

        maximizada = int(Gdk.WindowState.MAXIMIZED) if n % 2 == 0 else 0
        evento = types.SimpleNamespace(
            changed_mask=int(Gdk.WindowState.MAXIMIZED), new_window_state=maximizada)
        janela = self.tela.janela
        self.tela._a_barra_se_refaz(janela, evento)
        self.tela._o_tamanho_mudou(janela, evento)
        self.estados_simulados += 1
        return False

    def _andar_o_cenario(self, volta: int, tiques: int) -> None:
        cenario = getattr(self.args, "cenario", "parado")
        if cenario == "mudo":
            self._mudo_de_proposito = tiques // 5 <= volta < 4 * tiques // 5
        elif cenario == "rajada" and volta == tiques // 4:
            for n in range(RAJADA_DE_ESTADOS):
                GLib.timeout_add(1 + n * TIQUE_MS, self._simular_um_estado_da_janela, n)

    def _contar_tamanho(self) -> None:
        quantos = int(getattr(self.args, "conta_tamanho", 0) or 0)
        if quantos <= 0 or self._tamanho_lido:
            return
        self._voltas_do_tamanho += 1
        volta = self._voltas_do_tamanho - VOLTAS_ATE_ASSENTAR
        if volta == 0:
            self._tamanho_da_janela_ao_partir = int(
                getattr(self.tela, "mudancas_de_tamanho", 0))
            self.ponte.rodar(OBSERVAR_TAMANHO)
            print(f"[tamanho] observando {self.pagina} por {quantos} tiques "
                  f"(~{quantos * TIQUE_MS / 1000:.0f} s), cenário "
                  f"{getattr(self.args, 'cenario', 'parado')}")
        if volta >= 0:
            self._andar_o_cenario(volta, quantos)
        if volta >= quantos:
            self._tamanho_lido = True
            self._mudo_de_proposito = False
            self.ponte.perguntar(LER_TAMANHO, self._leu_tamanho)

    def _leu_tamanho(self, valor: Any, erro: Any) -> None:
        import json

        if erro is not None:
            print(f"REPROVA: o observador de tamanho não respondeu — {erro}", file=sys.stderr)
            self._sair("a contagem de tamanho falhou")
            return
        try:
            fora = json.loads(str(valor))
        except ValueError as e:
            print(f"REPROVA: a tabela de tamanho não veio em JSON — {e}", file=sys.stderr)
            self._sair("a contagem de tamanho falhou")
            return
        fora["janela_gtk"] = int(getattr(self.tela, "mudancas_de_tamanho", 0)) \
            - self._tamanho_da_janela_ao_partir
        fora["estados_simulados"] = self.estados_simulados
        fora["cenario"] = getattr(self.args, "cenario", "parado")
        self.tamanhos = fora
        minutos = max(fora.get("ms", 0) / 60000.0, 1e-9)
        print(f"\nTAMANHO em {fora.get('ms', 0) / 1000:.1f} s na {self.pagina}, "
              f"cenário {fora['cenario']}")
        print(f"{'alvo':14s} {'mudanças':>9s} {'por minuto':>11s}  alturas (valor x vezes)")
        for ficha in fora.get("fichas", []):
            alturas = ", ".join(f"{h}x{n}" for h, n in ficha["alturas"].items())
            print(f"{ficha['alvo']:14s} {ficha['n']:9d} {ficha['n'] / minutos:11.1f}  {alturas}")
        for ausente in fora.get("ausentes", []):
            print(f"{ausente:14s}  (não existe nesta página)")
        print(f"JANELA GTK: {fora['janela_gtk']} mudança(s) de tamanho · "
              f"{fora['estados_simulados']} estado(s) simulado(s)")
        with contextlib.suppress(SystemExit):
            self._relatar()
        self._sair("a contagem de tamanho acabou")

    def _sair(self, motivo: str) -> None:
        self.tela.fechar(motivo)

    def _leu_mutacoes(self, valor: Any, erro: Any) -> None:
        import json

        if erro is not None:
            print(f"REPROVA: o observador não respondeu — {erro}",
                  file=sys.stderr)
            self._sair("a contagem de mutações falhou")
            return
        try:
            fora = json.loads(str(valor))
        except ValueError as e:
            print(f"REPROVA: a tabela não veio em JSON — {e}", file=sys.stderr)
            self._sair("a contagem de mutações falhou")
            return
        self.mutacoes = fora
        tiques = int(getattr(self.args, "conta_mutacoes", 0) or 0)
        print(f"\nMUTAÇÕES DE DOM em {tiques} tiques "
              f"({fora.get('ms', 0) / 1000:.1f} s) na {self.pagina}, "
              f"com a mesa parada")
        print(f"{'endereço':34s} {'tipo':14s} {'o quê':22s} {'n':>6s} {'nós':>6s}")
        for linha in fora.get("linhas", []):
            print(f"{str(linha['campo'])[:34]:34s} {linha['tipo']:14s} "
                  f"{str(linha['detalhe'])[:22]:22s} {linha['n']:6d} "
                  f"{linha['nos']:6d}")
        total = int(fora.get("total", 0))
        print(f"TOTAL: {total} mutações · {total / max(tiques, 1):.1f} por tique")
        if fora.get("blocos_adiados"):
            print(f"blocos ADIADOS por haver um `hef-em-voo` dentro: "
                  f"{fora['blocos_adiados']}")
        with contextlib.suppress(SystemExit):
            self._relatar()
        self._sair("a contagem de mutações acabou")

    def _agendar(self) -> None:
        if self.args.passear:
            roteiro = [p for p in sorted(pacotes.PACOTES) if p not in monta.PAGINAS_QUE_SAIRAM]
            for i, alvo in enumerate(roteiro):
                GLib.timeout_add(
                    1200 + i * self.args.parada,
                    lambda a=alvo: self._ir(a),
                )
            total = 1600 + len(roteiro) * self.args.parada
        elif self.args.segundos:
            total = int(self.args.segundos * 1000)
        else:
            return
        def fechar() -> bool:
            self._relatar()
            self._sair("o tempo da medição (--segundos ou --passear) acabou")
            return False

        GLib.timeout_add(total, fechar)

    def _provar_mockup(self) -> bool:
        self._fila_de_abas = monta.as_abas_do_produto()
        self.lugar_vazio_com_desenho: dict[str, list[str]] = {}
        print(f"[prova-de-mockup] {len(self._fila_de_abas)} abas · "
              f"{self.args.voltas_por_aba} voltas de {TIQUE_MS} ms em cada uma")
        return self._proxima_aba()

    def _proxima_aba(self) -> bool:
        if not self._fila_de_abas:
            self._relatar_mockup()
            self._sair("a prova de mockup passou pelas abas")
            return False
        self._voltas_da_aba = 0
        self._medindo = False
        self._carga_de_agora = {}
        self.pronto = False
        self._ir(self._fila_de_abas.pop(0))
        return False

    def _fechou_a_aba(self, pagina: str, valor: Any, erro: Any) -> None:
        import json

        if erro is not None:
            self.cegueiras.append(f"{pagina}: não li a tela ao fim — {erro}")
            self._proxima_aba()
            return
        try:
            vivos: list[list[Any]] = json.loads(str(valor))
        except ValueError as e:
            self.cegueiras.append(f"{pagina}: a leitura final não veio em JSON — {e}")
            self._proxima_aba()
            return

        arquivo = onde.pagina(pagina, publicado=True)
        texto = arquivo.read_text(encoding="utf-8")
        cravados = regua_do_mockup._campos_cravados(texto)
        self.cravados[pagina] = cravados

        virgem = self.pristino.get(pagina) or []
        if len(virgem) != len(cravados):
            self.cegueiras.append(
                f"{pagina}: o DOM virgem trouxe {len(virgem)} endereços e o "
                f"arquivo {len(cravados)}")
        else:
            for c, linha in zip(cravados, virgem, strict=True):
                k, d, _alvo, v = linha[:4]
                if (str(k), str(d)) != (c.chave, c.dono):
                    self.cegueiras.append(
                        f"{pagina}: o arquivo põe {c.endereco} onde a página "
                        f"virgem põe {d}·{k} — as duas leituras estão fora de ordem")
                elif str(v) != c.valor:
                    self.cegueiras.append(
                        f"{pagina}: a régua lê {c.endereco} como {c.valor!r} no "
                        f"arquivo e a página virgem mostra {v!r} — o parser e o "
                        f"leitor de tela discordam neste alvo ({c.alvo})")

        alinhados, nasceram = regua_do_mockup._alinhar(
            cravados, [(str(x[0]), str(x[1]), str(x[2]), str(x[3])) for x in vivos])
        selos = regua_do_mockup._selos_alinhados(
            cravados, [(str(x[0]), str(x[1]), str(x[2]), str(x[3]),
                        bool(x[4]) if len(x) > 4 else False) for x in vivos])
        if nasceram:
            print(f"[prova-de-mockup] {pagina}: {len(nasceram)} endereço(s) "
                  f"NASCERAM na tela (o produto trocou um bloco): "
                  f"{', '.join(f'{d}·{k}' if d else k for k, d in nasceram[:8])}")

        vazaram = _o_desenho_cheio_no_lugar_vazio(
            cravados, alinhados,
            [str(p) for p in (self._carga_de_agora.get("vazios") or [])], texto)
        if vazaram:
            self.lugar_vazio_com_desenho[pagina] = vazaram
            print(f"[prova-de-mockup] {pagina}: {len(vazaram)} campo(s) de lugar "
                  f"SEM controle mostram o desenho de um lugar CHEIO")

        if self.args.sem_cravado:
            cravados = [dataclasses.replace(c, valor="\x00cura arrancada")
                        for c in cravados]
        declarados = regua_do_mockup._declarados_do_pacote(self._carga_de_agora)
        if self.args.sem_selo:
            selos = [False] * len(cravados)
        self.vereditos[pagina] = regua_do_mockup._classificar(
            cravados, alinhados, declarados, selos)
        contas = regua_do_mockup._contar(self.vereditos[pagina])
        print(f"[prova-de-mockup] {pagina:22s} "
              f"produto {contas[regua_do_mockup.PRODUTO]:3d} · "
              f"mockup {contas[regua_do_mockup.MOCKUP]:3d} · "
              f"indecidível {contas[regua_do_mockup.INDECIDIVEL]:3d}")
        self._proxima_aba()

    def _relatar_mockup(self) -> None:
        r = regua_do_mockup
        print("\n" + "=" * 74)
        print("A RÉGUA DO MOCKUP — o que a tela mostra é dado, ou é o desenho?")
        print("=" * 74)
        print(f"{'aba':22s} {'campos':>7s} {'PRODUTO':>8s} {'RÓTULO':>7s} "
              f"{'MOCKUP':>7s} {'INDECID':>8s} {'pronto':>7s}")
        soma = {r.PRODUTO: 0, r.ROTULO: 0, r.MOCKUP: 0, r.INDECIDIVEL: 0}
        for pagina in sorted(self.vereditos):
            contas = r._contar(self.vereditos[pagina])
            for classe, quantos in contas.items():
                soma[classe] = soma.get(classe, 0) + quantos
            n = sum(contas.values())
            pronto = contas[r.PRODUTO] + contas.get(r.ROTULO, 0)
            print(f"{pagina:22s} {n:7d} {contas[r.PRODUTO]:8d} "
                  f"{contas.get(r.ROTULO, 0):7d} {contas[r.MOCKUP]:7d} "
                  f"{contas[r.INDECIDIVEL]:8d} {(100 * pronto // n) if n else 100:6d}%")
        total = sum(soma.values())
        pronto = soma[r.PRODUTO] + soma[r.ROTULO]
        print(f"{'TODAS':22s} {total:7d} {soma[r.PRODUTO]:8d} "
              f"{soma[r.ROTULO]:7d} {soma[r.MOCKUP]:7d} "
              f"{soma[r.INDECIDIVEL]:8d} {(100 * pronto // total) if total else 100:6d}%")

        print("\nOS CAMPOS QUE AINDA MOSTRAM O DESENHO — é este número que tem de cair:")
        for pagina in sorted(self.vereditos):
            presos = [v for v in self.vereditos[pagina] if v.classe == r.MOCKUP]
            if not presos:
                print(f"  {pagina}: nenhum")
                continue
            print(f"  {pagina} ({len(presos)}):")
            for preso in presos:
                marca = " ← ENDEREÇO MORTO" if preso.declarado is not None else ""
                print(f"      {preso.campo.endereco:28s} = {preso.vivo!r}{marca}")

        coincidem = sum(
            1 for vs in self.vereditos.values() for v in vs
            if v.classe == r.PRODUTO and v.vivo == v.campo.valor
            and v.declarado is not None and v.declarado == v.vivo)
        if coincidem:
            print(f"\nDESTES, {coincidem} SÃO PRODUTO PELO SELO DA VISITA: o valor que o "
                  "piloto\nescreveu COINCIDE com o que o desenho cravou, e antes do selo "
                  "isso\nera INDECIDÍVEL. O selo não é a tela — é o `escrever()` "
                  "registrando\nque esteve naquele elemento com aquele valor. Para "
                  "conferir que ele\ndecide alguma coisa: `--sem-selo` tem de devolvê-los "
                  "aos indecidíveis.")
        if soma[r.INDECIDIVEL]:
            print(f"\nOS {soma[r.INDECIDIVEL]} INDECIDÍVEIS que SOBRAM são campos em que o "
                  "valor coincide\ncom o desenho e o piloto NÃO passou pelo elemento — "
                  "quase sempre\num bloco que a pintura trocou inteiro. Ler a tela não "
                  "separa\n'pintou igual' de 'não pintou', e a régua prefere dizer "
                  "quantos são\na inventar certeza.")

        if self.lugar_vazio_com_desenho:
            print("\nREPROVA: lugar SEM controle mostrando o desenho de um lugar "
                  "COM controle:")
            for pagina in sorted(self.lugar_vazio_com_desenho):
                for linha in self.lugar_vazio_com_desenho[pagina]:
                    print(f"   · {pagina}: {linha}")
        else:
            print("\nNenhum lugar sem controle mostra o desenho de um lugar com "
                  "controle.")
        if self.cegueiras:
            print(f"\nA RÉGUA NÃO ENXERGOU {len(self.cegueiras)} coisa(s) — e isso reprova, "
                  "porque\numa régua que não sabe o que está lendo mede o que quiser:")
            for cegueira in self.cegueiras:
                print(f"   · {cegueira}")
            raise SystemExit(1)
        if self.lugar_vazio_com_desenho:
            raise SystemExit(1)
        if 0 <= self.args.teto_de_mockup < soma[r.MOCKUP]:
            print(f"\nREPROVA: {soma[r.MOCKUP]} campos no desenho, e o teto pedido "
                  f"era {self.args.teto_de_mockup}.")
            raise SystemExit(1)

    def _provar_cliques(self) -> bool:
        proibidos = sorted(
            g for g in dict.fromkeys(x.strip().split("@")[0] for x in self.args.prova_clique.split(","))
            if (self.pagina, g) in PERIGOSOS or ("*", g) in PERIGOSOS)
        if proibidos and not self.args.incluir_perigosos:
            print(f"[prova] RECUSA: {', '.join(proibidos)} mexe(m) na máquina "
                  f"de quem usa em {self.pagina}. Use --incluir-perigosos se for "
                  "mesmo isso que você quer.", file=sys.stderr)
            raise SystemExit(1)
        def clicar(g: str) -> bool:
            if not self.pronto:
                return True
            nome, pagina = g.strip(), self.pagina

            def respondeu(valor: Any, erro: Any) -> None:
                _a_resposta_do_clique(
                    self.alvos_sem_elemento, self._cliques_pendentes, pagina, nome, valor, erro)

            self.ponte.perguntar(TOCAR + SELETOR % _json(nome, pagina=pagina), respondeu)
            return False

        for i, gesto in enumerate(self.args.prova_clique.split(",")):
            GLib.timeout_add(600 + i * 900, lambda g=gesto: clicar(g))
        return False

    def _js(self, script: str) -> None:
        self.ponte.rodar(script)

    def _provar_no_aparelho(self) -> bool:
        arquivo = onde.pagina(self.pagina, publicado=True)
        texto = arquivo.read_text(encoding="utf-8")
        da_pagina = regua_do_mockup._gestos_cravados(texto)
        registrados = {n for (p, n) in pacotes.GESTOS if p in (self.pagina, "*")}
        perigosos = set() if self.args.incluir_perigosos else PERIGOSOS
        alvos, pulados = regua_do_mockup._alvos_a_clicar(
            da_pagina, registrados, self.pagina, perigosos)
        faltou = regua_do_mockup._cobertura_dos_gestos(
            da_pagina, registrados, alvos, pulados)
        if faltou:
            print(f"[prova] REPROVA: {len(faltou)} endereço(s) clicável(is) de "
                  f"{self.pagina} ficaram de fora: {', '.join(faltou)}", file=sys.stderr)
            raise SystemExit(1)
        so_na_pagina = sorted({g.nome for g in da_pagina} - registrados)
        so_no_codigo = sorted(registrados - {g.nome for g in da_pagina})
        papeis = sorted({g.nome for g in regua_do_mockup._papeis_cravados(texto)}
                        - registrados)
        print(f"[prova] {self.pagina}: {len(da_pagina)} endereços na página · "
              f"{len(registrados)} registrados no código")
        if so_na_pagina:
            print(f"[prova] SÓ NA PÁGINA (ninguém os ligou): {', '.join(so_na_pagina)}")
        if so_no_codigo:
            print(f"[prova] SÓ NO CÓDIGO (a página não tem `data-gesto`): "
                  f"{', '.join(so_no_codigo)}")
        if papeis:
            print(f"[prova] `data-papel` que o ouvinte aceita como gesto e nenhum "
                  f"pacote registra: {', '.join(papeis)}")
        if pulados:
            print(f"[prova] pulados por mexerem na máquina de quem usa: {', '.join(pulados)}")
        if not alvos:
            print(f"[prova] {self.pagina} não tem gesto seguro a clicar")
            return False
        print(f"[prova] {len(alvos)} gesto(s) em {self.pagina}: {', '.join(alvos)}")
        self._fila = list(alvos)
        GLib.timeout_add(400, self._proximo_da_fila)
        return False

    def _proximo_da_fila(self) -> bool:
        if self._fila:
            self._um_botao(self._fila.pop(0))
        return False

    def _um_botao(self, nome: str) -> None:
        try:
            antes = _achatar(mesa_viva.estado_do_daemon())
        except Exception as e:
            print(f"[prova] {nome}: não li o daemon antes ({e})", file=sys.stderr)
            self._proximo_da_fila()
            return
        self._antes_do_gesto = (nome, antes)
        self.desfechos.pop(f"{self.pagina}:{nome}", None)
        prefs = [c["pref"] for c in self._mesa_de_agora if c.get("pref")]

        pagina = self.pagina

        def anotou(valor: Any, erro: Any) -> None:
            self._onde_clicou[nome] = (
                f"o clique falhou: {erro}" if erro is not None else str(valor))
            if erro is None:
                _registrar_o_alvo_sem_elemento(self.alvos_sem_elemento, pagina, nome, valor)

        self.ponte.perguntar(TOCAR + CLIQUE_COM_ALVO % (_json(nome, pagina=self.pagina),
                                                _json(prefs, pagina=self.pagina)), anotou)
        from pacotes import ponte as _p

        espera = max(self.args.espera, int(_p.teto(_METODO_DO_GESTO.get(nome, "")) * 1000) + 800)
        GLib.timeout_add(espera, self._depois_do_gesto)

    def _depois_do_gesto(self) -> bool:
        nome, antes = getattr(self, "_antes_do_gesto", (None, {}))
        antes_do_daemon: dict[str, Any] = dict(antes)
        if nome is None:
            return False
        try:
            depois = _achatar(mesa_viva.estado_do_daemon())
        except Exception as e:
            print(f"[prova] {nome}: não li o daemon depois ({e})", file=sys.stderr)
            self._proximo_da_fila()
            return False
        mudou = {k: (antes_do_daemon.get(k), v) for k, v in depois.items()
                 if antes_do_daemon.get(k) != v
                 and not any(r in k for r in RUIDO)}
        sem_eco = nome in self._sem_eco_da_pagina()
        desfecho, frase = self.desfechos.get(f"{self.pagina}:{nome}", ("aplicou", ""))
        onde_ = self._onde_clicou.get(nome, "")
        sem_alvo = any(a.nome == nome and a.pagina == self.pagina
                       for a in self.alvos_sem_elemento)
        self.provas.append({"gesto": nome, "mudou": mudou, "sem_eco": sem_eco,
                            "desfecho": desfecho, "frase": frase, "onde": onde_,
                            "sem_alvo": sem_alvo})
        cabeca = f"[PROVA] {self.pagina} · {nome}"
        if onde_:
            cabeca += f" ({onde_})"
        if sem_alvo:
            print(f"{cabeca} → ALVO SEM ELEMENTO: a página não tem este endereço")
        elif desfecho == "sem dono":
            print(f"{cabeca} → SEM DONO: nenhum pacote registra este gesto")
        elif desfecho == "recusou dizendo":
            print(f"{cabeca} → RECUSOU DIZENDO: {frase}")
        elif desfecho == DESFECHO_DA_DEMORA:
            print(f"{cabeca} → DEMOROU, e o pedido segue: {frase}")
        elif mudou:
            print(f"{cabeca} → MUDOU {len(mudou)} campo(s):")
            for k, (a, d) in sorted(mudou.items())[:6]:
                print(f"          {k}: {a!r} → {d!r}")
        elif sem_eco:
            print(f"{cabeca} → ACEITO, sem eco no state "
                  f"(o daemon não publica este assunto)")
        else:
            print(f"{cabeca} → DISSE APLICADO E NADA MUDOU no estado do daemon")
        return self._proximo_da_fila()

    def _sem_eco_da_pagina(self) -> set[str]:
        import importlib

        sem_eco = {monta.GESTO_DA_FITA}
        for arq in sorted((AQUI / "pacotes").glob("a[0-9][0-9]_*.py")):
            mod = importlib.import_module(f"pacotes.{arq.stem}")
            if getattr(mod, "PAGINA", "") == self.pagina:
                return sem_eco | set(getattr(mod, "SEM_ECO", ()))
        return sem_eco

    def _navegar(self, st: dict[str, Any], ctx: pacotes.Contexto) -> None:
        nav = st.get("navegacao") if isinstance(st, dict) else None
        if not isinstance(nav, dict) or not nav.get("interna_ligada"):
            if self._com_molduras:
                self._com_molduras = False
                self._js(NAV_INSTALAR + "window.__hefNav.molduras([])")
            return
        from hefesto_dualsense4unix.interface.pacotes import a06_navegacao

        controles = [c for c in st.get("controllers") or [] if isinstance(c, dict)]
        inputs = {str(c.get("uniq") or ""): c.get("inputs") or {} for c in controles
                  if c.get("uniq")}
        sem = {str(c.get("uniq") or "") for c in controles
               if c.get("is_primary") and a06_navegacao.o_mouse_navega(st)}
        dez = monta.as_abas_do_produto()
        ativa = self._estado_vivo.ativa()
        atos = self._navegador.atos(
            pagina=self.pagina, dez=dez, toques=self._estado_vivo.toques(),
            ativa=ativa, inputs=inputs, sem_selecao=sem)
        if not ativa:
            return
        pref_de = {str(c.get("uniq") or ""): str(c.get("pref") or "") for c in ctx.mesa}
        cor_de = {str(c.get("uniq") or ""): monta.cor_da_zona(str(c.get("cor")))
                  for c in ctx.mesa if c.get("cor")}
        desfeitas = self._selecoes.esquecer_quem_saiu(set(inputs) - sem)
        if desfeitas:
            self._js(NAV_INSTALAR + "window.__hefNav.aplicar(" + json.dumps(desfeitas) + ","
                     + json.dumps(self._selecoes.molduras(pref_de, cor_de)) + ")")
        self._atos_pendentes.extend(atos)
        if self._leiaute_no_ar or not (self._atos_pendentes or self._selecoes.alguma()):
            return
        pendentes, self._atos_pendentes = self._atos_pendentes, []
        pagina = self.pagina
        self._leiaute_no_ar = True

        def mediu(valor: Any, erro: Any) -> None:
            self._leiaute_no_ar = False
            if erro is not None or pagina != self.pagina:
                return
            try:
                leiaute = json.loads(str(valor))
            except ValueError as e:
                self.cegueiras.append(f"{pagina}: o leiaute da navegação não veio em JSON — {e}")
                return
            if not isinstance(leiaute, dict):
                return
            self._agir(pendentes, leiaute, ctx, pref_de, cor_de)

        self.ponte.perguntar(NAV_INSTALAR + NAV_LER, mediu)

    def _agir(self, atos: list[navegacao_interna.Ato], leiaute: dict[str, Any],
              ctx: pacotes.Contexto, pref_de: dict[str, str],
              cor_de: dict[str, str]) -> None:
        popup = bool(leiaute.get("popup"))
        ops = self._selecoes.aplicar(
            navegacao_interna.no_espaco_da_pagina(atos, leiaute),
            lambda uniq: navegacao_interna.caixas_do_leiaute(leiaute, pref_de.get(uniq, "")),
            pref_de=pref_de, popup=popup)
        if any(a.tipo == "salvar" for a in atos):
            self._gesto({"gesto": GESTO_DO_START, "pagina": self.pagina, "texto": "Start"})
        for op in ops:
            if op.get("op") == "clicar" and op.get("pref") and \
                    _a_fita_desta_pagina_escolhe(self.pagina):
                with contextlib.suppress(Exception):
                    _escolher_na_fita(ctx, {"pref": op["pref"]}, ponte)
        molduras = self._selecoes.molduras(pref_de, cor_de)
        self._com_molduras = bool(molduras)
        self._js(NAV_INSTALAR + "window.__hefNav.aplicar("
                 + json.dumps(ops) + "," + json.dumps(molduras) + ")")
        ir = next((a.pagina for a in reversed(atos) if a.tipo == "ir"), "")
        if ir and not popup:
            GLib.idle_add(self._ir, ir)

    def _ir(self, pagina: str) -> bool:
        alvo = onde.pagina(_a_pagina_pedida(pagina), publicado=True)
        if alvo.name in gerar.faltam():
            gerar.garantir()
        if not alvo.exists():
            self.tela._morrer(f"não existe a página pedida: {alvo.name}")
            return False
        if self.tela.primeira_carga:
            self._ir_quando_confirmar = pagina
            return False
        if self.pronto and _a_pagina_pedida(pagina) == _pagina_da_uri(self.view.get_uri()):
            return False
        pacotes.largar_o_que_as_abas_seguram(ponte, mesa=self._mesa_de_agora)
        _soltar_as_ondas()
        self.pronto = False
        self._trocando = True
        self.view.load_uri(alvo.as_uri())
        return False

    def _relatar(self) -> bool:
        if self.relatou:
            return False
        self.relatou = True
        self._estado_vivo.parar()
        pacotes.largar_o_que_as_abas_seguram(ponte)
        if self.args.foto:
            self.tela.fotografar(self.args.foto)
        print(f"\nvoltas: {self.voltas} · abas visitadas: {len(self.visitadas)}")
        print(f"{'aba':22s} {'tiques':>7s} {'pinturas':>8s} {'valores':>8s}")
        mudas = []
        for pagina in sorted(pacotes.PACOTES):
            conta = self.pinturas.get(pagina) or ListaComTeto(None)
            pico = conta.maior or 0
            tiques = self.tiques.get(pagina, 0)
            print(f"{pagina:22s} {tiques:7d} {conta.total:8d} {pico:8d}")
            if tiques and not conta.total:
                mudas.append(pagina)
        if self.trocas:
            print("página trocada no meio do tique: " + " · ".join(
                f"{p} {n}" for p, n in sorted(self.trocas.items())))
        if self.provas:
            def classe(p: dict[str, Any]) -> str:
                if p.get("sem_alvo"):
                    return "alvo sem elemento"
                if p.get("desfecho") == "sem dono":
                    return "sem dono"
                if p.get("desfecho") == "recusou dizendo":
                    return "recusou dizendo"
                if p.get("desfecho") == DESFECHO_DA_DEMORA:
                    return DESFECHO_DA_DEMORA
                if p["mudou"]:
                    return "mudou o daemon"
                if p["sem_eco"]:
                    return "aceito sem eco"
                return "disse aplicado e nada mudou"

            marcas = {"mudou o daemon": "✓", "aceito sem eco": "·",
                      "recusou dizendo": "!", "sem dono": "?", DESFECHO_DA_DEMORA: "…",
                      "disse aplicado e nada mudou": "—", "alvo sem elemento": "✗"}
            contas: dict[str, int] = {}
            for p in self.provas:
                contas[classe(p)] = contas.get(classe(p), 0) + 1
            print("\nPROVA NO APARELHO: " + " · ".join(
                f"{n} {k}" for k, n in sorted(contas.items())))
            for p in self.provas:
                k = classe(p)
                extra = f" — {p['frase']}" if p.get("frase") else ""
                onde_ = f" ({p['onde']})" if p.get("onde") else ""
                print(f"   {marcas[k]} {p['gesto']}{onde_}{extra}")
            mudos = [p["gesto"] for p in self.provas
                     if classe(p) == "disse aplicado e nada mudou"]
            if mudos:
                print(f"   sem efeito e sem `SEM_ECO`: {', '.join(mudos)}")
            forcados = [p["gesto"] for p in self.provas
                        if str(p.get("onde", "")).startswith("ALVO FORCADO")]
            if forcados:
                print(f"   alvo FORÇADO pela régua (a página não diz em quem "
                      f"agir): {', '.join(forcados)}")
        if self.gestos:
            print(f"gestos: {self.gestos.total} · aplicados: {self.aplicados.total} · "
                  f"sem dono: {len(set(self.recusados))}")
            for r in sorted(set(self.recusados)):
                print(f"   sem dono: {r}")
        if self.custos:
            ordenado = sorted(self.custos)
            print(f"custo do tique: mediana {ordenado[len(ordenado)//2]:.2f} ms · "
                  f"max {ordenado[-1]:.2f} ms · teto {TIQUE_MS} ms")
        if self.custo_do_ipc:
            ipc = sorted(self.custo_do_ipc)
            print(f"custo do IPC:   mediana {ipc[len(ipc)//2]:.2f} ms · "
                  f"max {ipc[-1]:.2f} ms")
        if self._pulados_por_voo or self._pulados_por_custo:
            print(f"tiques pulados: {self._pulados_por_voo} com pintura no ar · "
                  f"{self._pulados_por_custo} pelo custo do anterior")
        reprovas = _reprovas_dos_alvos(self.alvos_sem_elemento, self._cliques_pendentes)
        for linha in reprovas:
            print(linha)
        if mudas:
            print(f"\nABAS MUDAS (pacote sem endereço que case): {', '.join(mudas)}")
        if mudas or reprovas:
            raise SystemExit(1)
        return False


_ALVOS_QUE_O_LUGAR_VAZIO_COBRA = frozenset(
    {"texto", "html", "cor", "atributo", "plastico"})

_TAG_DO_LUGAR = r'<[a-zA-Z][^>]*\bdata-controle="(p\d+)"[^>]*>'
_ENDERECO_NA_TAG = r'\bdata-(?:campo|papel|hef)="([^"]+)"'


def _o_lugar_no_arquivo(texto: str) -> tuple[frozenset[str], frozenset[tuple[str, str]]]:
    import re

    vazios: set[str] = set()
    proprios: set[tuple[str, str]] = set()
    for m in re.finditer(_TAG_DO_LUGAR, texto):
        tag, pref = m.group(0), m.group(1)
        if 'data-conectado="nao"' in tag:
            vazios.add(pref)
        proprios |= {(pref, chave) for chave in re.findall(_ENDERECO_NA_TAG, tag)}
    return frozenset(vazios), frozenset(proprios)


def _o_desenho_cheio_no_lugar_vazio(
        cravados: list[regua_do_mockup._Campo],
        vivos: list[str],
        vazios_agora: Iterable[str],
        texto: str) -> list[str]:
    do_desenho, proprios = _o_lugar_no_arquivo(texto)
    cheio: dict[tuple[str, str], set[str]] = {}
    vazio: dict[tuple[str, str], set[str]] = {}
    vazio_por_numero: dict[tuple[str, str], dict[int, list[str]]] = {}
    for c in cravados:
        if c.dono not in pacotes.TODOS_OS_LUGARES:
            continue
        (vazio if c.dono in do_desenho else cheio).setdefault(
            (c.chave, c.alvo), set()).add(c.valor)
        if c.dono in do_desenho:
            vazio_por_numero.setdefault((c.chave, c.alvo), {}).setdefault(
                int(c.dono[1:]), []).append(c.valor)
    agora = set(vazios_agora)
    fora: list[str] = []
    for c, vivo in zip(cravados, vivos, strict=True):
        if (c.dono not in agora or c.rotulo
                or c.alvo not in _ALVOS_QUE_O_LUGAR_VAZIO_COBRA
                or (c.dono, c.chave) in proprios
                or vivo in ("", pacotes.TRAVESSAO, regua_do_mockup.SUMIU)):
            continue
        k = (c.chave, c.alvo)
        if k in vazio_por_numero and vivo == pacotes._a_palavra_do_desenho(
                c.alvo, vazio_por_numero[k])(int(c.dono[1:])):
            continue
        if vivo in cheio.get(k, ()) and vivo not in vazio.get(k, ()):
            fora.append(f"{c.endereco} [{c.alvo}] = {vivo[:70]!r}")
    return fora


_SECOES_POR_CHAVE: dict[str, int] = {"mesa": 1, "colunas": 2, "blocos": 1, "marcas": 1}


def _achatar_a_carga(carga: dict[str, Any]) -> dict[tuple[str, ...], tuple[Any, Any]]:
    import json

    fora: dict[tuple[str, ...], tuple[Any, Any]] = {}

    def descer(caminho: tuple[str, ...], valor: Any, niveis: int) -> None:
        if niveis and isinstance(valor, dict):
            for k, v in valor.items():
                descer((*caminho, str(k)), v, niveis - 1)
            return
        retrato = (("t", valor) if isinstance(valor, str)
                   else ("j", json.dumps(valor, sort_keys=True, ensure_ascii=False,
                                         default=str)))
        fora[caminho] = (retrato, valor)

    for secao, valor in carga.items():
        descer((str(secao),), valor, _SECOES_POR_CHAVE.get(str(secao), 0))
    return fora


def _o_que_mudou(antes: dict[tuple[str, ...], tuple[Any, Any]],
                 agora: dict[tuple[str, ...], tuple[Any, Any]]) -> dict[str, Any]:
    dif: dict[str, Any] = {}
    for caminho, (retrato, valor) in agora.items():
        velho = antes.get(caminho)
        if velho is not None and velho[0] == retrato:
            continue
        no = dif
        for k in caminho[:-1]:
            no = no.setdefault(k, {})
        no[caminho[-1]] = valor
    return dif


def _a_diferenca_muda_a_forma(dif: dict[str, Any], moldes: frozenset[str]) -> bool:
    return ("ocupados" in dif or "vazios" in dif or "blocos" in dif
            or any(k in moldes for k in (dif.get("mesa") or {})))


def _so_abre_a_lista(o: dict[str, Any]) -> bool:
    if str(o.get("evento") or "").lower() != "click":
        return False
    tipo = str(o.get("tipo") or "").lower()
    return tipo == "select" or (
        tipo == "input" and str(o.get("tipoDoCampo") or "").lower() == "range")


def _em_modo_de_prova(args: Any) -> bool:
    return bool(getattr(args, "prova_clique", "") or getattr(args, "prova_no_aparelho", False)
                or getattr(args, "prova_de_mockup", False))


def _esquecer_a_pintura(piloto: Any) -> None:
    piloto._pintada = None
    montagem = getattr(piloto, "_montagem", None)
    if montagem is not None:
        montagem.esquecer()


def o_pedido_da_aba(pagina: str, viva: bool) -> dict[str, bool]:
    return {"entradas": viva or pagina in ABAS_COM_AS_ENTRADAS,
            "saude": pagina in ABAS_COM_A_SAUDE, "contadores": False}


def _a_steam_mudou(piloto: Any, st: dict[str, Any]) -> None:
    if "jogo_steam" not in st and "steam_input" not in st:
        return
    agora = (json.dumps(st.get("jogo_steam"), sort_keys=True, default=str),
             json.dumps(st.get("steam_input"), sort_keys=True, default=str))
    antes = vars(piloto).get("_steam_vista")
    piloto._steam_vista = agora
    pedir = getattr(piloto, "_pedir_os_externos", None)
    if antes is not None and antes != agora and pedir is not None:
        pedir("steam")


def _armar_o_tique(piloto: Any) -> None:
    if not getattr(piloto, "pronto", False) or getattr(piloto, "_tique_armado", True):
        return
    piloto._tique_armado = True
    piloto._agendar_o_tique(ms_do_relogio_do_tique(piloto), piloto._tique_do_relogio)


def ms_do_relogio_do_tique(piloto: Any) -> int:
    args = getattr(piloto, "args", None)
    conta = (_em_modo_de_prova(args) or bool(getattr(args, "conta_mutacoes", 0))
             or bool(getattr(args, "conta_tamanho", 0)))
    return TIQUE_MS if conta else TIQUE_MS * TIQUES_DO_TIQUE_LENTO


def _pedir_o_tique(piloto: Any, *, montar: bool = False) -> None:
    if montar:
        piloto._montagem_devida = True
    if getattr(piloto, "_tique_pedido", False):
        return
    piloto._tique_pedido = True

    def rodar() -> bool:
        piloto._tique_pedido = False
        piloto._tique()
        return False

    GLib.idle_add(rodar)


def _soltar_as_ondas() -> None:
    from hefesto_dualsense4unix.integrations import ondas_de_som

    with contextlib.suppress(Exception):
        ondas_de_som.o_de_sempre().seguir({})


def _json(obj: Any, pagina: str = "") -> str:
    import json

    from hefesto_dualsense4unix.interface.frases_banidas import (
        FRASES_BANIDAS,
        PALAVRAS_BANIDAS,
        primeiro_trecho_banido,
        sem_o_citado,
        sem_o_trecho,
    )

    saida = json.dumps(obj, ensure_ascii=False, default=str)
    teto = len(FRASES_BANIDAS) + len(PALAVRAS_BANIDAS) + 1
    for campo, folha in _folhas_da_carga(obj):
        if isinstance(folha, str) and folha in _TEXTOS_LIDOS_PELO_FUNIL:
            banidas = _TEXTOS_LIDOS_PELO_FUNIL[folha]
        else:
            lido = sem_o_citado(folha) if isinstance(folha, str) else folha
            resto = json.dumps(lido, ensure_ascii=False, default=str)
            achadas: list[str] = []
            for _ in range(teto):
                banida = primeiro_trecho_banido(resto)
                if banida is None:
                    break
                achadas.append(banida)
                resto = sem_o_trecho(resto, banida)
            banidas = tuple(achadas)
            if isinstance(folha, str):
                if len(_TEXTOS_LIDOS_PELO_FUNIL) >= TEXTOS_QUE_O_FUNIL_LEMBRA:
                    _TEXTOS_LIDOS_PELO_FUNIL.pop(next(iter(_TEXTOS_LIDOS_PELO_FUNIL)))
                _TEXTOS_LIDOS_PELO_FUNIL[folha] = banidas
        for banida in banidas:
            dono = (banida, pagina, campo)
            if dono in _BANIDAS_JA_DENUNCIADAS:
                continue
            _BANIDAS_JA_DENUNCIADAS.add(dono)
            print(f"[texto banido] {banida!r} em {_onde_foi(pagina, campo)}. A frase "
                  "é defeito do dono da frase — ver `interface/frases_banidas.py`.",
                  file=sys.stderr)
    return saida


def _onde_foi(pagina: str, campo: str) -> str:
    return f"{pagina or 'página sem nome'} · {campo or 'campo sem nome'}"


def _folhas_da_carga(obj: Any, campo: str = "") -> Iterable[tuple[str, Any]]:
    if isinstance(obj, dict):
        for chave, valor in obj.items():
            yield from _folhas_da_carga(valor, str(chave))
    elif isinstance(obj, (list, tuple)):
        for valor in obj:
            yield from _folhas_da_carga(valor, campo)
    elif obj is None or isinstance(obj, (bool, int, float)):
        return
    else:
        yield campo, obj


_BANIDAS_JA_DENUNCIADAS: set[tuple[str, str, str]] = set()

TEXTOS_QUE_O_FUNIL_LEMBRA = 4096
_TEXTOS_LIDOS_PELO_FUNIL: dict[str, tuple[str, ...]] = {}


SEGUNDOS_DA_LARGADA_NA_SAIDA = 2.0

SEGUNDOS_DO_LEITOR_NA_SAIDA = 2.0


INTERVALO_DO_GIL_DA_JANELA_S = 0.001


@contextlib.contextmanager
def _o_processo_da_janela() -> Iterator[None]:
    from hefesto_dualsense4unix.profiles import loader

    loader.ligar_a_leitura_pela_assinatura()
    loader.semear_os_jogos_em_fundo()
    pacotes.fios.ligar_a_janela()
    intervalo_de_antes = sys.getswitchinterval()
    sys.setswitchinterval(min(intervalo_de_antes, INTERVALO_DO_GIL_DA_JANELA_S))
    try:
        yield
    finally:
        sys.setswitchinterval(intervalo_de_antes)
        pacotes.fios.ligar_a_janela(False)
        loader.semear_os_jogos_em_fundo(False)
        from hefesto_dualsense4unix.app.actions.recarga_do_install import arquivo_da_aba

        arquivo_da_aba(os.getpid()).unlink(missing_ok=True)
        try:
            if _AS_ABAS_CHEGARAM:
                pacotes.largar_o_que_as_abas_seguram(
                    ponte, esperar_s=SEGUNDOS_DA_LARGADA_NA_SAIDA)
        finally:
            loader.desligar_a_leitura_pela_assinatura()


def _recusar_a_tela_que_nao_foi_desviada(desviada: str | None) -> None:
    from gi.repository import Gdk

    aberta = Gdk.Display.get_default()
    nome = aberta.get_name() if aberta is not None else "(nenhuma)"
    if desviada is None or nome != desviada:
        raise SystemExit(
            f"REPROVA: a janela do `--conta-tamanho` abriria na tela {nome}, que não é o X de "
            "mentira. Rode `hefesto_vivo.py --conta-tamanho N` direto (o desvio vem antes do "
            "GTK), no lar de mentira, ou com `--oculta`."
        )
    print(f"[conta-tamanho] a janela com barra nasce no Xvfb {nome}", file=sys.stderr)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--oculta", action="store_true",
                   help="Gtk.OffscreenWindow — nada aparece na tela de quem usa. "
                        "Há UMA tela só; é o padrão de toda régua desta casa.")
    p.add_argument("--segundos", type=float, default=0.0,
                   help="fecha a janela depois de N segundos e relata. ZERO (o "
                        "padrão) mantém a janela aberta até alguém fechar — que é "
                        "o comportamento do PRODUTO. Só o ensaio põe prazo.")
    p.add_argument("--passear", action="store_true",
                   help="visita as nove abas e mede a pintura de cada uma")
    p.add_argument("--parada", type=int, default=900,
                   help="ms em cada aba durante o passeio")
    p.add_argument("--foto", default="")
    p.add_argument("--abre", default="",
                   help="abrir direto numa aba: o número (`10`), o nome sem "
                        "extensão (`10-perfis`) ou o arquivo "
                        "(`10-perfis.html`). Página que não existe REPROVA")
    p.add_argument("--prova-no-aparelho", action="store_true",
                   help="clica CADA gesto da aba, um por vez, e mede o que mudou "
                        "no estado do daemon — a prova pedida")
    p.add_argument("--entre", type=int, default=2500,
                   help="ms entre um gesto e o próximo")
    p.add_argument("--espera", type=int, default=1200,
                   help="ms entre o clique e a leitura do daemon")
    p.add_argument("--incluir-perigosos", action="store_true",
                   help="inclui os gestos que mexem na máquina de quem usa (desligar, "
                        "reiniciar, restaurar) — escolha de quem roda")
    p.add_argument("--prova-clique", default="",
                   help="gestos a tocar, por vírgula, até o daemon; `gesto@linha` escolhe o "
                        "`data-linha` e `gesto@linha=valor` a opção da lista; a barra é arrastada e solta, e a lista passa à seguinte")
    p.add_argument("--sem-cor", action="store_true",
                   help="MORDIDA: sem o leitor de cor do plástico")
    p.add_argument("--sem-ondas", action="store_true",
                   help="MORDIDA: arranca o medidor de áudio das ondas sonoras "
                        "da aba 02. As catorze barrinhas de cada medidor têm de "
                        "ACHATAR e ficar cinza — se continuarem desenhando a "
                        "onda do arquivo, as ondas nunca foram dado")
    p.add_argument("--prova-de-mockup", action="store_true",
                   help="passa pelas abas e diz, campo a campo, o que é DADO "
                        "e o que ainda é o DESENHO cravado no arquivo")
    p.add_argument("--voltas-por-aba", type=int, default=8,
                   help="quantos tiques a pintura corre em cada aba antes da "
                        "medição. Uma volta só mede um INSTANTE, não um "
                        "comportamento — o padrão dá 4 s por aba")
    p.add_argument("--teto-de-mockup", type=int, default=-1,
                   help="reprova se mais de N campos ainda mostrarem o desenho. "
                        "NEGATIVO (o padrão) só mede e relata — é assim que ele "
                        "vira catraca quando o número começar a cair")
    p.add_argument("--sem-cravado", action="store_true",
                   help="MORDIDA: arranca a comparação com o arquivo publicado e "
                        "compara a tela consigo mesma. A régua tem de parar de "
                        "acusar — se continuar acusando, a régua não mede o que diz")
    p.add_argument("--na-frente", action="store_true",
                   help="PROVA: a janela (mesmo oculta) se declara na frente à "
                        "Navegação Interna, para o ensaio no lar de mentira "
                        "provar o R1, o L1 e a seleção sem janela visível")
    p.add_argument("--sem-selo", action="store_true",
                   help="MORDIDA: arranca o selo da visita. Os campos que "
                        "coincidem com o desenho voltam a ser INDECIDÍVEIS — e "
                        "se o número não voltar, o selo não estava decidindo nada")
    p.add_argument("--conta-mutacoes", type=int, default=0, metavar="N",
                   help="conta as mutações de DOM em N tiques COM A MESA "
                        "PARADA, por endereço e por tipo, e sai. O número certo "
                        "é ZERO para tudo o que não mudou de valor — o que "
                        "sobrar é a tela sambando")
    p.add_argument("--conta-tamanho", type=int, default=0, metavar="N",
                   help="conta, em N tiques, quantas vezes mudou a caixa de `.janela`, "
                        "`.miolo`, `.registro` e a vista (o que `100dvh` lê), e sai. O "
                        "número certo, sem a janela mudar de tamanho de verdade, é ZERO. "
                        "Abre uma janela com barra: só roda no X de mentira")
    p.add_argument("--cenario", choices=("parado", "mudo", "rajada"), default="parado",
                   help="o que acontece durante o `--conta-tamanho`: `parado` (nada), "
                        "`mudo` (o serviço vence o prazo no terço do meio) ou `rajada` "
                        "(%d estados de maximizar/restaurar, sem mudar o tamanho)"
                   % RAJADA_DE_ESTADOS)
    args = _ler_os_argumentos(p)

    if args.conta_tamanho and os.environ.get("HEFESTO_NA_TELA") == "1" and not args.oculta:
        print("[conta-tamanho] ligando `--oculta`: a tela é UMA e não é do instrumento.")
        args.oculta = True
    if args.conta_tamanho and not args.oculta:
        from hefesto_dualsense4unix.utils.tela_de_mentira import garantir_tela_de_mentira

        _recusar_a_tela_que_nao_foi_desviada(garantir_tela_de_mentira(anunciar=False))

    if args.conta_mutacoes and not args.oculta:
        print("[conta-mutações] ligando `--oculta`: há UMA tela só.")
        args.oculta = True

    if args.prova_de_mockup and not args.oculta:
        print("[prova-de-mockup] ligando `--oculta`: esta régua abre as nove abas e "
              "há UMA tela só.")
        args.oculta = True

    instrumento = o_piloto_e_o_instrumento(args.oculta, sys.argv[1:])
    if instrumento:
        recusar_a_sessao_de_verdade()

    from hefesto_dualsense4unix.integrations import ondas_de_som

    ondas_de_som.ligar(not args.sem_ondas)

    if instrumento:
        import atexit

        atexit.register(_relatar_a_raiz_recusada, declarar_a_raiz_de_mentira())

    gerar.garantir()
    piloto = Piloto(args)

    def _quando_a_pagina_estiver_de_pe(tarefa: Callable[[], Any]) -> None:
        def _tique() -> bool:
            if piloto.tela.morreu is not None:
                return False
            if not piloto.tela.na_aba:
                return True
            tarefa()
            return False

        GLib.timeout_add(120, _tique)

    if args.prova_de_mockup:
        _quando_a_pagina_estiver_de_pe(piloto._provar_mockup)
    if args.prova_no_aparelho:
        _quando_a_pagina_estiver_de_pe(
            lambda: GLib.timeout_add(2500, piloto._provar_no_aparelho))
    if args.prova_clique:
        _quando_a_pagina_estiver_de_pe(
            lambda: GLib.timeout_add(2000, piloto._provar_cliques))
    if args.abre:
        _quando_a_pagina_estiver_de_pe(lambda: piloto._ir(args.abre))
    with _o_processo_da_janela():
        piloto.tela.fechar_por_sinal()
        Gtk.main()
        piloto.tela.anotar_o_fim("o laço do GTK terminou sem motivo registrado")

    if piloto.tela.morreu is not None:
        print(f"\nREPROVA: a página morreu e nada foi medido — {piloto.tela.morreu}",
              file=sys.stderr)
        raise SystemExit(1)
    if args.prova_de_mockup and not piloto.visitadas:
        print("\nREPROVA: `--prova-de-mockup` não visitou aba nenhuma.",
              file=sys.stderr)
        raise SystemExit(1)
    _sair_se_o_alvo_faltou(piloto)


RESPIRO_DA_FOTO_PX = 12
MS_ANTES_DOS_PASSOS = 500
MS_DEPOIS_DO_CLIQUE = 300
MS_DEPOIS_DE_PAIRAR = 700
TETO_DO_HTML_SOLTO_S = 30.0
MS_ENTRE_AS_OLHADAS = 100
OLHADAS_IGUAIS = 4
TETO_DA_PINTURA_S = 5.0
OPCOES_DO_HTML_SOLTO = ("recorte", "uniao", "clicar", "pairar", "vista")


def o_html_solto(pedido: str) -> tuple[pathlib.Path, str] | None:
    caminho, _, ancora = (pedido or "").strip().partition("#")
    if "/" not in caminho or not caminho.endswith((".html", ".htm")):
        return None
    arquivo = pathlib.Path(caminho).expanduser()
    if not arquivo.is_file():
        return None
    arquivo = arquivo.resolve()
    if arquivo.parent == onde.pagina(PRIMEIRA, publicado=True).parent.resolve():
        return None
    return arquivo, ancora


_ACHAR_NA_PAGINA = r"""
(function(seletor, rolar){
  const el = document.querySelector(seletor);
  if(!el) return JSON.stringify(null);
  if(rolar) el.scrollIntoView({block: 'nearest', inline: 'nearest'});
  const r = el.getBoundingClientRect();
  return JSON.stringify({x: r.left, y: r.top, w: r.width, h: r.height});
})(%s, %s)
"""

_CLICAR_NA_PAGINA = r"""
(function(seletor){
  const el = document.querySelector(seletor);
  if(!el) return 'falta';
  el.scrollIntoView({block: 'nearest', inline: 'nearest'});
  const tag = (el.tagName || '').toLowerCase();
  const texto = tag === 'textarea' || tag === 'select' || (tag === 'input' &&
    !['button', 'submit', 'reset', 'checkbox', 'radio', 'range', 'color', 'file']
      .includes(String(el.type).toLowerCase()));
  if(texto) el.focus();
  el.click();
  return 'ok';
})(%s)
"""

_PAIRAR_NA_PAGINA = r"""
(function(seletor){
  const el = document.querySelector(seletor);
  if(!el) return 'falta';
  el.scrollIntoView({block: 'nearest', inline: 'nearest'});
  const r = el.getBoundingClientRect();
  const onde = {bubbles: true, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2};
  el.dispatchEvent(new PointerEvent('pointerover', onde));
  el.dispatchEvent(new MouseEvent('mouseover', onde));
  el.dispatchEvent(new MouseEvent('mouseenter', Object.assign({}, onde, {bubbles: false})));
  el.dispatchEvent(new MouseEvent('mousemove', onde));
  return 'ok';
})(%s)
"""

A_FICHA_E_O_DESENHO = r"""
(function(){
  document.documentElement.classList.add('hef-dados-na-tela');
  document.querySelectorAll('.tela-nova > .tn-cx[id]').forEach(function(cx){
    cx.setAttribute('data-hef-real', '');
  });
  return 'ok';
})()
"""

_CAIXA_DA_FOTO = r"""
(function(seletores){
  const caixas = [];
  for(const [i, s] of seletores.entries()){
    const el = document.querySelector(s);
    const r = el ? el.getBoundingClientRect() : null;
    if(i === 0 && !r) return JSON.stringify(null);
    if(r && r.width > 0 && r.height > 0) caixas.push(r);
  }
  if(!caixas.length) return JSON.stringify(null);
  return JSON.stringify({
    x0: Math.min(...caixas.map(c => c.left)), y0: Math.min(...caixas.map(c => c.top)),
    x1: Math.max(...caixas.map(c => c.right)), y1: Math.max(...caixas.map(c => c.bottom)),
  });
})(%s)
"""


def recorte_da_foto(caixa: dict[str, float], zoom: float, largura: int,
                    altura: int) -> tuple[int, int, int, int] | None:
    x = max(0.0, caixa["x0"] - RESPIRO_DA_FOTO_PX)
    y = max(0.0, caixa["y0"] - RESPIRO_DA_FOTO_PX)
    x1 = x + caixa["x1"] - caixa["x0"] + 2 * RESPIRO_DA_FOTO_PX
    y1 = y + caixa["y1"] - caixa["y0"] + 2 * RESPIRO_DA_FOTO_PX
    px0, py0 = round(x * zoom), round(y * zoom)
    px1, py1 = min(largura, round(x1 * zoom)), min(altura, round(y1 * zoom))
    if px1 <= px0 or py1 <= py0:
        return None
    return px0, py0, px1 - px0, py1 - py0


class FotoDoHtmlSolto:

    def __init__(self, arquivo: pathlib.Path, destino: str, *, ancora: str = "",
                 seletor: str = "", uniao: Iterable[str] = (), clicar: Iterable[str] = (),
                 pairar: str = "", vista: tuple[int, int] | None = None) -> None:
        self.destino = destino
        self.ancora = ancora
        self.seletor = seletor
        self.uniao = list(uniao)
        self.passos: list[tuple[str, str]] = [("clicar", s) for s in clicar]
        if pairar:
            self.passos.append(("pairar", pairar))
        self.rc = 1
        self.motivo = "a página não carregou"
        self.pairou = False
        self._com_a_ancora = False
        self._fim = False
        self._pinturas = 0
        self._caixa: dict[str, float] | None = None
        self._quadro_visto: bytes | None = None
        self._iguais = 0
        self._pinturas_no_quadro = 0
        self._assentar_desde = 0.0
        self.tela = JanelaDaAba(arquivo=arquivo, titulo_esperado="",
                                ao_carregar=self._carregou, ao_falhar=self._falhou,
                                oculta=True, tamanho=vista)
        self.tela.janela.connect("damage-event", self._pintou)
        GLib.timeout_add(int(TETO_DO_HTML_SOLTO_S * 1000), self._teto)

    def _pintou(self, *_args: Any) -> bool:
        self._pinturas += 1
        return False

    def _acabar(self, rc: int, motivo: str) -> None:
        if self._fim:
            return
        self._fim = True
        self.rc, self.motivo = rc, motivo
        self.tela.fechar(motivo)

    def _falhou(self, motivo: str) -> None:
        self._acabar(1, f"a página falhou: {motivo}")

    def _teto(self) -> bool:
        self._acabar(1, f"a foto não saiu em {TETO_DO_HTML_SOLTO_S:g} s ({self.motivo})")
        return False

    def _carregou(self) -> None:
        if self.ancora and not self._com_a_ancora:
            self._com_a_ancora = True
            self.tela.ponte.rodar(f"location.hash = {json.dumps('#' + self.ancora)}; "
                                  "location.reload();")
            return
        self.tela.ponte.rodar(A_FICHA_E_O_DESENHO)
        self.tela.ponte.rodar(DICA_DA_CASA)
        self.motivo = "a página carregou e a foto não saiu"
        GLib.timeout_add(MS_ANTES_DOS_PASSOS, self._proximo_passo)

    def _proximo_passo(self) -> bool:
        if not self.passos:
            self._rolar_ate_o_seletor()
            return False
        tipo, seletor = self.passos.pop(0)
        self.pairou = self.pairou or tipo == "pairar"
        molde = _CLICAR_NA_PAGINA if tipo == "clicar" else _PAIRAR_NA_PAGINA
        espera = MS_DEPOIS_DO_CLIQUE if tipo == "clicar" else MS_DEPOIS_DE_PAIRAR

        def feito(resposta: str | None, erro: Exception | None) -> None:
            if erro is not None or resposta != "ok":
                self._acabar(1, f"o --{tipo} não casou com nada: {seletor}")
                return
            GLib.timeout_add(espera, self._proximo_passo)

        self.tela.ponte.perguntar(molde % json.dumps(seletor), feito)
        return False

    def _rolar_ate_o_seletor(self) -> None:
        if not self.seletor:
            self._fotografar(None)
            return

        def rolou(resposta: str | None, erro: Exception | None) -> None:
            if erro is not None or json.loads(resposta or "null") is None:
                self._acabar(1, f"o seletor não casou com nada: {self.seletor}")
                return
            self._medir_a_caixa()

        rolar = "false" if self.pairou else "true"
        self.tela.ponte.perguntar(_ACHAR_NA_PAGINA % (json.dumps(self.seletor), rolar), rolou)

    def _medir_a_caixa(self) -> None:
        def mediu(resposta: str | None, erro: Exception | None) -> None:
            caixa = None if erro is not None else json.loads(resposta or "null")
            if caixa is None:
                self._acabar(1, f"o seletor não casou com nada: {self.seletor}")
                return
            self._fotografar(caixa)

        self.tela.ponte.perguntar(
            _CAIXA_DA_FOTO % json.dumps([self.seletor, *self.uniao]), mediu)

    def _fotografar(self, caixa: dict[str, float] | None) -> None:
        self._caixa = caixa
        self._quadro_visto, self._iguais = None, 0
        self._assentar_desde = time.monotonic()
        GLib.timeout_add(MS_ENTRE_AS_OLHADAS, self._olhar)

    def _o_quadro(self) -> Any:
        pix = self.tela.janela.get_pixbuf()
        if pix is None:
            return "a janela oculta ainda não tem pixbuf"
        if self._caixa is None:
            return pix
        zoom = escala_na_tela(self.tela.view)
        recorte = recorte_da_foto(self._caixa, zoom, pix.get_width(), pix.get_height())
        if recorte is None:
            return f"a caixa de {self.seletor} fica fora da vista: {self._caixa}"
        return pix.new_subpixbuf(*recorte).copy()

    def _olhar(self) -> bool:
        if self._fim:
            return False
        quadro = self._o_quadro()
        if isinstance(quadro, str):
            self._acabar(1, quadro)
            return False
        dados = bytes(quadro.get_pixels())
        if dados == self._quadro_visto:
            self._iguais += 1
        else:
            self._quadro_visto, self._iguais = dados, 0
            self._pinturas_no_quadro = self._pinturas
        pintou = self._pinturas > self._pinturas_no_quadro
        assentou = self._iguais >= OLHADAS_IGUAIS and (pintou or self._iguais >= 2 * OLHADAS_IGUAIS)
        no_teto = time.monotonic() - self._assentar_desde >= TETO_DA_PINTURA_S
        if not (assentou or no_teto):
            return True
        if not assentou:
            print(f"[foto] a pintura não assentou em {TETO_DA_PINTURA_S:g} s: a foto é a última",
                  file=sys.stderr)
        quadro.savev(self.destino, "png", [], [])
        print(f"foto: {self.destino}")
        self._acabar(0, "a foto saiu")
        return False


def fotografar_o_html_solto(args: argparse.Namespace, arquivo: pathlib.Path, ancora: str) -> int:
    if not args.oculta or not args.foto:
        print("REPROVA: o HTML solto só se fotografa com `--oculta` e `--foto`.", file=sys.stderr)
        return 2
    vista = None
    if args.vista:
        largura, _, altura = args.vista.partition("x")
        vista = (int(largura), int(altura))
    foto = FotoDoHtmlSolto(arquivo, args.foto, ancora=ancora, seletor=args.recorte,
                           uniao=args.uniao, clicar=args.clicar, pairar=args.pairar, vista=vista)
    Gtk.main()
    if foto.rc:
        print(f"REPROVA: {foto.motivo}", file=sys.stderr)
    return foto.rc


def _ler_os_argumentos(p: argparse.ArgumentParser) -> argparse.Namespace:
    p.add_argument("--recorte", default="",
                   help="com o `--abre` de um HTML solto (o caminho com barra, `#âncora` "
                        "opcional), `--oculta` e `--foto`: a foto é só a caixa deste seletor, "
                        f"com {RESPIRO_DA_FOTO_PX} px em volta, e o vivo sai sem o serviço")
    p.add_argument("--uniao", action="append", default=[],
                   help="com o HTML solto: junta ao recorte a caixa deste seletor (a dica "
                        "que se abriu); repetível")
    p.add_argument("--clicar", action="append", default=[],
                   help="com o HTML solto: clica neste seletor antes da foto; repetível, "
                        "na ordem")
    p.add_argument("--pairar", default="",
                   help="com o HTML solto: passa o ponteiro por cima deste seletor "
                        "depois dos cliques")
    p.add_argument("--vista", default="",
                   help="com o HTML solto: LARGxALT da janela oculta (o padrão é o da "
                        "janela oculta do produto)")
    args = p.parse_args()
    largura, x, altura = args.vista.partition("x")
    if args.vista and not (x and largura.isdigit() and altura.isdigit()):
        p.error(f"o --vista é LARGxALT em pixels (veio {args.vista!r})")
    solto = o_html_solto(args.abre)
    if solto is not None:
        raise SystemExit(fotografar_o_html_solto(args, *solto))
    sobra = [f"--{nome}" for nome in OPCOES_DO_HTML_SOLTO if getattr(args, nome)]
    if sobra:
        p.error(f"{', '.join(sobra)} só vale com o `--abre` de um HTML solto (o caminho com "
                f"barra, fora das páginas do produto); veio --abre {args.abre!r}")
    return args


def _sair_se_o_alvo_faltou(piloto: Any) -> None:
    reprovas = _reprovas_dos_alvos(piloto.alvos_sem_elemento, piloto._cliques_pendentes)
    if reprovas:
        if not piloto.relatou:
            print("\n" + "\n".join(reprovas), file=sys.stderr)
        raise SystemExit(1)


def _ligar_as_abas() -> None:
    global PERIGOSOS, SELETOR_DO_DONO
    _registrar_a_fita()
    _registrar_o_menu()
    PERIGOSOS = pacotes.perigosos()
    SELETOR_DO_DONO = '[data-uniq],[data-controle=""],' + ",".join(
        f'[data-controle="{lugar}"]' for lugar in sorted(pacotes.TODOS_OS_LUGARES))


def _agora(piloto: Any) -> float:
    return float(getattr(piloto, "_relogio", time.monotonic)())


def _segundos_de_vida() -> float | None:
    try:
        with open("/proc/self/stat", encoding="ascii") as arq:
            campos = arq.read().rsplit(")", 1)[1].split()
        nasceu = int(campos[19]) / os.sysconf("SC_CLK_TCK")
        return time.clock_gettime(time.CLOCK_BOOTTIME) - nasceu
    except (OSError, ValueError, IndexError, AttributeError):
        return None


_AS_ABAS_CHEGARAM = __name__ != "__main__"

TETO_DA_ESPERA_DO_WEBKIT_S = 3.0


def _esperar_o_webkit_comecar(tela: Any, teto_s: float = TETO_DA_ESPERA_DO_WEBKIT_S) -> None:
    from gi.repository import WebKit2

    fim: list[str] = []
    vigia_no_ar = [True]

    def acabou(motivo: str) -> None:
        if not fim:
            fim.append(motivo)
            Gtk.main_quit()

    def viu(_view: Any, evento: Any) -> None:
        if evento in (WebKit2.LoadEvent.COMMITTED, WebKit2.LoadEvent.FINISHED):
            acabou("carregando")

    def olhar() -> bool:
        if tela.morreu is not None:
            acabou("morreu")
        elif time.monotonic() >= prazo:
            acabou("teto")
        vigia_no_ar[0] = not fim
        return vigia_no_ar[0]

    def sair_do_laco_que_vem() -> bool:
        Gtk.main_quit()
        return False

    ligacao = tela.view.connect("load-changed", viu)
    prazo = time.monotonic() + teto_s
    vigia = GLib.timeout_add(20, olhar)
    try:
        Gtk.main()
    finally:
        if vigia_no_ar[0]:
            GLib.source_remove(vigia)
        tela.view.disconnect(ligacao)
    if not fim:
        GLib.idle_add(sair_do_laco_que_vem)


MODULOS_DAS_ABAS = ("hefesto_dualsense4unix.interface.mesa_viva",
                    "hefesto_dualsense4unix.interface.pacotes",
                    "hefesto_dualsense4unix.interface.pacotes.ponte")


MODULOS_DA_PRIMEIRA_VISITA = tuple(f"hefesto_dualsense4unix.{nome}" for nome in (
    "app.actions.janela_ao_entrar", "app.actions.launch_wrapper_dialog", "app.actions.relancar",
    "app.actions.rumble_actions", "app.actions.status_actions", "app.ambiente",
    "core.acoes_do_gesto", "core.system_check", "daemon.subsystems.tato_vivo",
    "integrations.apelido_do_dongle", "integrations.api_de_entrada",
    "integrations.atalhos_dos_lancadores", "integrations.camadas_vulkan",
    "integrations.censo_do_gabinete", "integrations.dicas_da_conexao",
    "integrations.escada_de_rotas", "integrations.hidraw_broker_client",
    "integrations.mapa_das_portas", "integrations.nivel_do_microfone",
    "integrations.o_cabo_em_espera", "integrations.ondas_de_som", "integrations.ordens_da_mesa",
    "integrations.pad_usb", "integrations.portas_do_barramento",
    "integrations.prontuario_dos_jogos", "integrations.qualificar_proton",
    "integrations.retrato_do_som", "integrations.sentinela_do_wrapper",
    "integrations.steam_input_ponte", "integrations.uhid_gamepad",
    "interface.calibracao_das_entradas", "interface.conexoes", "interface.frases_banidas",
    "interface.logica_do_mapa", "mods.manifesto", "mods.vitrine", "profiles.autoswitch",
    "profiles.manager", "profiles.o_padrao_do_computador", "utils.color_contrast"))


def _aquecer_as_abas() -> None:
    import importlib

    for nome in MODULOS_DA_PRIMEIRA_VISITA:
        importlib.import_module(nome)
    from hefesto_dualsense4unix.mods.manifesto import modos_pedidos

    modos_pedidos()


def _importar_no_fio_das_abas() -> None:
    import importlib

    for nome in MODULOS_DAS_ABAS:
        importlib.import_module(nome)


def _importar_as_abas(tela: Any = None) -> None:
    global _AS_ABAS_CHEGARAM, mesa_viva, pacotes, ponte
    if _AS_ABAS_CHEGARAM:
        return
    if tela is not None:
        from hefesto_dualsense4unix.interface import registro_dos_fios

        fio = registro_dos_fios.registrar(threading.Thread(
            target=_importar_no_fio_das_abas, name="hefesto-abas", daemon=True))
        fio.start()
        _esperar_o_webkit_comecar(tela)
        fio.join()
    from hefesto_dualsense4unix.interface import mesa_viva, pacotes
    from hefesto_dualsense4unix.interface.pacotes import ponte

    _AS_ABAS_CHEGARAM = True
    _ligar_as_abas()


RAIZ_DE_MENTIRA_LOG = "HEFESTO_RAIZ_DE_MENTIRA_LOG"
AJUDANTE_DO_ATUALIZADOR = "HEFESTO_AJUDANTE"

_SUDO_DE_MENTIRA = """#!/bin/sh
echo "sudo $*" >> "$HEFESTO_RAIZ_DE_MENTIRA_LOG"
echo "sudo: a password is required" >&2
exit 1
"""

_AJUDANTE_DE_MENTIRA = """#!/bin/sh
echo "atualizador-raiz $*" >> "$HEFESTO_RAIZ_DE_MENTIRA_LOG"
exit 1
"""


def o_piloto_e_o_instrumento(oculta: bool, argv: list[str]) -> bool:
    from hefesto_dualsense4unix.interface.abrir import a_janela_vai_para_a_tela

    return oculta or not a_janela_vai_para_a_tela(argv)


def recusar_a_sessao_de_verdade(ambiente: Any = None, uid: int | None = None,
                                lar_da_conta: str | None = None) -> None:
    import pwd

    ambiente = os.environ if ambiente is None else ambiente
    uid = os.getuid() if uid is None else uid
    if lar_da_conta is None:
        try:
            lar_da_conta = pwd.getpwuid(uid).pw_dir
        except KeyError:
            lar_da_conta = ""
    da_sessao = f"/run/user/{uid}"
    pares = (("XDG_RUNTIME_DIR", (ambiente.get("XDG_RUNTIME_DIR") or "").strip() or da_sessao, da_sessao),
             ("HOME", (ambiente.get("HOME") or "").strip() or lar_da_conta, lar_da_conta))
    for nome, valor, de_verdade in pares:
        if de_verdade and valor and pathlib.Path(valor).resolve() == pathlib.Path(de_verdade).resolve():
            raise SystemExit(
                f"GUARDA: o {nome} é {valor}, o da sessão de verdade: o piloto não sobe nele. Rode pela "
                "receita bancada-de-tela-em-lar-de-mentira/rodar.sh, que dá o lar e o runtime de mentira, "
                "ou abra o HTML solto (`--abre` de um arquivo fora das páginas)")


def declarar_a_raiz_de_mentira(ambiente: Any = None, achar: Callable[[str], str | None] | None = None
                               ) -> pathlib.Path:
    import shutil
    import stat
    import tempfile

    ambiente = os.environ if ambiente is None else ambiente
    pasta = pathlib.Path(tempfile.mkdtemp(prefix="hv-raiz-")).resolve()
    ambiente[RAIZ_DE_MENTIRA_LOG] = str(pasta / "chamadas.log")
    for nome, texto in {"sudo": _SUDO_DE_MENTIRA, "atualizador-raiz": _AJUDANTE_DE_MENTIRA}.items():
        arquivo = pasta / nome
        arquivo.write_text(texto, encoding="utf-8")
        arquivo.chmod(arquivo.stat().st_mode | stat.S_IXUSR)
    ambiente["PATH"] = f"{pasta}{os.pathsep}{ambiente.get('PATH', '')}"
    ambiente[AJUDANTE_DO_ATUALIZADOR] = str(pasta / "atualizador-raiz")
    achado = achar("sudo") if achar else shutil.which("sudo", path=ambiente["PATH"])
    if achado is None or pathlib.Path(achado).resolve() != pasta / "sudo":
        shutil.rmtree(pasta, ignore_errors=True)
        raise SystemExit(f"GUARDA: o sudo é {achado}, não o de mentira: o piloto não sobe com o root ao alcance")
    return pasta


def _relatar_a_raiz_recusada(pasta: pathlib.Path) -> None:
    import shutil

    try:
        chamadas = (pasta / "chamadas.log").read_text(encoding="utf-8").splitlines()
    except OSError:
        chamadas = []
    if chamadas:
        print(f"[raiz de mentira] {len(chamadas)} chamada(s) recusada(s): " + "; ".join(chamadas[:6]),
              file=sys.stderr)
    shutil.rmtree(pasta, ignore_errors=True)


TOCAR = r"""
window.__hefTocar = window.__hefTocar || {
  seletor: function(pedido){
    const g = String(pedido).split('@')[0];
    return '[data-gesto="' + g + '"],[data-hef-gesto="' + g + '"],'
         + '[data-papel="' + g + '"],.r-' + g;
  },
  achar: function(raiz, pedido){
    const linha = (String(pedido).split('@')[1] || '').split('=')[0];
    const todos = Array.from(raiz.querySelectorAll(this.seletor(pedido)));
    const casa = function(el){
      return linha ? el.dataset.linha === linha || el.dataset.campo === linha
                   : !el.dataset.linha && !el.dataset.campo;
    };
    return todos.find(casa) || (linha ? null : todos[0] || null);
  },
  tocar: function(el, pedido){
    const tag = (el.tagName || '').toLowerCase();
    const valor = String(pedido || '').split('=')[1];
    if(tag === 'select' && valor !== undefined){
      el.value = valor;
      el.dispatchEvent(new Event('change', {bubbles: true}));
      return;
    }
    if(tag === 'input' && String(el.type).toLowerCase() === 'range'){
      const antes = el.value;
      el.stepUp();
      if(el.value === antes) el.stepDown();
      el.dispatchEvent(new Event('input', {bubbles: true}));
      el.dispatchEvent(new Event('change', {bubbles: true}));
      return;
    }
    if(tag === 'select'){
      const n = el.options.length;
      for(let k = 1; k < n; k++){
        const i = (el.selectedIndex + k) % n;
        const o = el.options[i];
        if(o.disabled || o.hidden || (o.parentElement && o.parentElement.disabled)) continue;
        el.selectedIndex = i;
        el.dispatchEvent(new Event('change', {bubbles: true}));
        return;
      }
      return;
    }
    el.click();
  },
};
"""


if __name__ != "__main__":
    _ligar_as_abas()

if __name__ == "__main__":
    main()
