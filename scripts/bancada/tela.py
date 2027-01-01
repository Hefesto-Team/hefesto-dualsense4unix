from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bancada.contrato import RAIZ, Aparelho, Cenario, Leitura, Passo

RODAR = RAIZ / "docs/process/ferramentas-da-leva/bancada-de-tela-em-lar-de-mentira/rodar.sh"
RESPONDEU, RECUSOU, JA_ESTAVA = "respondeu", "recusou dizendo", "já estava"
SEM_DONO, SEM_RESPOSTA, SO_DISSE = "sem dono", "sem resposta", "disse que sim e nada mudou"
NAO_MEDIDO = "não medido"
VOLTOU_DO_DONO = "tela: a escolha, largada na página, voltou com a resposta do gesto"
REPROVAM = frozenset({SEM_DONO, SEM_RESPOSTA, SO_DISSE})
LEITURA_DO_SERVICO = re.compile(r"(status|\.list|\.get|\.ler|\.foco|\.versao|\.ping)$")
PROGRAMA_QUE_SO_LE = re.compile(
    r"^(pactl( --format=json)?( -f json)? (list|info|get)|systemctl( --user)? (is-|show|status|cat|list)|journalctl"
    r"|dpkg|modinfo|ps |lsusb|lspci|pw-dump|pw-cli (ls|info)|wpctl (status|inspect|get)|flatpak (list|info|ps)|loginctl show"
    r"|git |uname|fc-list|gsettings get|xdg-mime query|bwrap .*true$)")
PERIGO = re.compile(
    r"_systemctl|reinicia|para ou liga|delete_|esquecer_o_pareamento|fecha |^instala|continua a atualização|volta a peça"
    r"|_instalar_a_modificacao|_tirar_da|voltar_o_computador|a_vontade|desinstala")
QUEM_DA_CASA, NUMERO_DA_CASA = "bancada", 1500
EGL_DO_MESA = "/usr/share/glvnd/egl_vendor.d/50_mesa.json"
SO_NA_VIRTUAL = "perigoso: só na máquina virtual"
CAMPO_SEM_GESTO = "campo sem gesto: só guarda o valor, e quem o lê é outra peça"
PROGRAMAS_DE_MENTIRA = (
    "xdg-open", "gio", "steam", "flatpak", "reboot", "poweroff", "shutdown", "loginctl", "pkexec", "notify-send",
    "bluetoothctl", "busctl", "gtk-launch", "udevadm", "x-terminal-emulator", "firefox", "curl", "wget")

MAOS = r"""
(function(){
  if(window.__bancada) return 'já';
  const NATIVOS = 'a[href],button,summary,input:not([type="hidden"]),select,textarea,[contenteditable="true"],' +
    '[draggable="true"],[role="button"],[role="switch"],[role="tab"],[role="slider"],[role="option"],[onclick],' +
    '[data-gesto],[data-hef-gesto],label';
  const presente = function(el){
    if(!el.getClientRects().length) return false;
    for(let d = el.closest('details:not([open])'); d; d = d.parentElement && d.parentElement.closest('details:not([open])'))
      if(!(d.querySelector('summary') || d).contains(el)) return false;
    const e = getComputedStyle(el);
    return e.visibility !== 'hidden' && !el.closest('[inert],[aria-hidden="true"]');
  };
  const caixa = function(el){ return el.tagName === 'INPUT' && /^(checkbox|radio)$/.test(el.type); };
  const some = function(el){
    const e = getComputedStyle(el), r = el.getBoundingClientRect();
    return e.opacity === '0' || r.width < 4 || r.height < 4 || e.appearance === 'none' && r.width < 4;
  };
  const alvo_do_rotulo = function(l){ return l.control || null; };
  const dica_de = function(el){
    return el.getAttribute('data-hef-dica') || el.getAttribute('data-dica') || el.getAttribute('title') || '';
  };
  const texto = function(el){
    return (el.getAttribute('aria-label') || (el.innerText || el.textContent || '').trim() || dica_de(el) || el.getAttribute('placeholder') || '')
      .replace(/\s+/g, ' ').trim().slice(0, 48);
  };
  const dono = function(el){
    let b = el.closest('[data-controle]');
    while(b && !/^p[1-9]$/.test(b.dataset.controle || '')) b = b.parentElement ? b.parentElement.closest('[data-controle]') : null;
    return b ? b.dataset.controle : '';
  };
  const manda = function(el){
    const d = el.closest('[data-gesto],[data-hef-gesto]'), alvo = el.tagName === 'LABEL' ? alvo_do_rotulo(el) : null;
    if(d && (d === el || !d.querySelector('button,select,input:not([type="hidden"])'))) return d.dataset.gesto || d.dataset.hefGesto || '';
    return alvo && (alvo.dataset.gesto || alvo.dataset.hefGesto) || '';
  };
  const gesto = function(el){
    if(manda(el)) return manda(el);
    const r = Array.from(el.classList).find(function(k){ return /^r-[a-z]/.test(k); });
    return el.dataset.papel || (r ? r.slice(2) : '');
  };
  const tipo = function(el){
    const alvo = el.tagName === 'LABEL' ? (alvo_do_rotulo(el) || el) : el;
    if(alvo.tagName === 'SELECT') return 'escolhe';
    if(alvo.tagName === 'INPUT' && alvo.type === 'range') return 'arrasta';
    if(alvo.tagName === 'TEXTAREA' || alvo.isContentEditable) return 'escreve';
    if(alvo.tagName === 'INPUT' && !/^(checkbox|radio|button|submit|image|reset)$/.test(alvo.type)) return 'escreve';
    if(el.draggable && el.tagName !== 'A' && (el.tagName === 'LI' || !el.matches('button,[data-gesto],[data-hef-gesto]'))) return 'ordena';
    if(el.tagName === 'A' && /\.html(#|$)/.test(el.getAttribute('href') || '')) return 'aba';
    return 'clica';
  };
  const guarda = function(el){
    return /^(escolhe|arrasta|escreve)$/.test(tipo(el)) || caixa(el.tagName === 'LABEL' ? (alvo_do_rotulo(el) || el) : el);
  };
  const ativa = function(el){
    const alvo = el.tagName === 'LABEL' ? (alvo_do_rotulo(el) || el) : el;
    const marcada = function(x){ return /(^| )(on|ativo|ativa|sel|atual)( |$)/.test(x.getAttribute('class') || ''); };
    const pares = el.dataset.campo ? Array.from(document.querySelectorAll('[data-campo="' + el.dataset.campo + '"]')) : [];
    if(caixa(alvo)) return pares.some(marcada) ? marcada(el) : alvo.type === 'radio' && alvo.checked;
    return ['aria-pressed', 'aria-checked', 'aria-selected', 'aria-current'].some(function(a){
      return /^(true|page|step)$/.test(el.getAttribute(a) || ''); }) || marcada(el);
  };
  const do_duplo = function(el){
    return el.matches('[data-gesto],[data-hef-gesto]') && getComputedStyle(el).pointerEvents === 'none' ? el.closest('[data-dica*="uplo clique"],th[data-coluna]') : null;
  };
  const desligada = function(el){
    if(do_duplo(el)) return false;
    const alvo = el.tagName === 'LABEL' ? (alvo_do_rotulo(el) || el) : el;
    return !!alvo.disabled || el.getAttribute('aria-disabled') === 'true' || getComputedStyle(el).pointerEvents === 'none';
  };
  const nome = function(el){
    const d = el.dataset, a = el.tagName === 'LABEL' ? alvo_do_rotulo(el) : null;
    const linha = el.closest('[data-id],[data-linha],[data-mod],[data-hef-perfil]');
    const lugar = linha ? (linha.dataset.linha || linha.dataset.id || linha.dataset.mod || linha.dataset.hefPerfil) : '';
    const resto = d.v || d.valor || d.modo || d.rota || d.forca || d.player || d.sensor || d.motor || d.lado || d.efeito || (a ? a.id : '') ||
      el.id || (el.getAttribute('href') || '').split('/').pop() || (gesto(el) || lugar ? '' : texto(el).slice(0, 24));
    return [gesto(el), d.campo || (a && a.name) || el.name || '', lugar, resto].join('|');
  };
  const juntar = function(raiz){
    const fora = [], postos = new Set();
    const por = function(el){ if(!postos.has(el) && presente(el)){ postos.add(el); fora.push(el); } };
    for(const el of raiz.querySelectorAll(NATIVOS)){
      if(el.closest('svg') && !el.matches('[data-gesto],[data-hef-gesto]')) continue;
      if(el.tagName === 'LABEL'){
        const alvo = alvo_do_rotulo(el);
        if(!alvo || (presente(alvo) && !some(alvo))) continue;
        por(el); continue;
      }
      if((caixa(el) || el.type === 'file') && some(el)) continue;
      if(el.matches('[data-gesto],[data-hef-gesto]') && !el.matches('a[href],button,summary,input,select,textarea,[draggable],[role],[onclick]')){
        const g = el.dataset.gesto || el.dataset.hefGesto;
        if(el.querySelector('button,select,input,textarea,a[href],[data-gesto],[data-hef-gesto]')) continue;
        if(!g) continue;
      }
      por(el);
    }
    for(const el of raiz.querySelectorAll('*')){
      if(postos.has(el) || el.closest('svg') !== null && el.tagName !== 'svg') continue;
      if(getComputedStyle(el).cursor !== 'pointer' || !presente(el) || (el.tagName === 'TD' && !el.closest('[data-hef-perfil]'))) continue;
      const pai = el.parentElement;
      if(pai && getComputedStyle(pai).cursor === 'pointer') continue;
      if(el.closest(NATIVOS) || el.querySelector(NATIVOS)) continue;
      por(el);
    }
    return fora;
  };
  let finais = [];
  const inventario = function(){
    const conta = {};
    finais = juntar(document.body).flatMap(function(el){
      const base = dono(el) + '|' + nome(el);
      conta[base] = (conta[base] || 0) + 1;
      const id = base + '#' + conta[base];
      const renomeia = el.querySelector('td[data-hef="perfis.linha.nome"]');
      if(renomeia && !renomeia.querySelector('input')) return [{el: el, id: id}, {el: renomeia, id: id + '+duplo'}];
      return tipo(el) === 'ordena' && /\bEnter\b/.test(el.getAttribute('aria-label') || '') ? [{el: el, id: id}, {el: el, id: id + '+clica'}] : [{el: el, id: id}];
    });
    return finais.map(function(p){
      const el = p.el, r = el.getBoundingClientRect(), d = el.closest('[role="dialog"],dialog,.tela-nova,.popup,.hef-atualiza');
      return {id: p.id, gesto: gesto(el), tipo: /\+(clica|duplo)$/.test(p.id) ? 'clica' : tipo(el), fixa: el.dataset.fixo === 'sim', dono: dono(el), texto: texto(el) || el.tagName.toLowerCase() + '.' + Array.from(el.classList).join('.'), tag: el.tagName.toLowerCase(),
              guarda: guarda(el), manda: !!manda(el), ativa: ativa(el), desligada: desligada(el), janela: d ? (d.id || d.className || 'janela') : '',
              x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height)};
    });
  };
  const achar = function(id){
    const p = finais.find(function(x){ return x.id === id && x.el.isConnected && presente(x.el); });
    if(p) return p.el;
    inventario();
    const q = finais.find(function(x){ return x.id === id; });
    return q ? q.el : null;
  };
  const nela = function(el){
    el.scrollIntoView({block: 'nearest', inline: 'nearest'});
    const pontos = [];
    for(const r of el.getClientRects()){
      for(const f of [[.5, .5], [.2, .5], [.8, .5], [.5, .2], [.5, .8], [.06, .5], [.94, .5]])
        pontos.push([r.left + r.width * f[0], r.top + r.height * f[1]]);
    }
    let quem = '';
    for(const p of pontos){
      const t = document.elementFromPoint(p[0], p[1]);
      if(!t) continue;
      const l = t.closest('label');
      if(t === el || el.contains(t) || (l && l.control === el)) return {em: t, x: p[0], y: p[1]};
      if(!quem) quem = t.tagName.toLowerCase() + (t.id ? '#' + t.id : '') + '.' + Array.from(t.classList).join('.');
    }
    return {em: null, quem: quem || 'fora da janela'};
  };
  const descobrir = function(id){
    const el = achar(id);
    if(!el) return false;
    const r = el.getBoundingClientRect();
    let c = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    while(c && !/^(fixed|absolute)$/.test(getComputedStyle(c).position)) c = c.parentElement;
    if(!c || c.contains(el)) return false;
    const x = c.querySelector('.tn-x,[aria-label="Fechar"],[data-dica="Fechar"],[title="Fechar"],[data-gesto$="-fechar"]');
    if(x){ x.click(); return true; }
    document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
    ['pointerdown', 'mousedown', 'click'].forEach(function(q){ rato(document.body, q, {x: 1, y: 1}); });
    return true;
  };
  const rato = function(t, tipo, p){
    const C = /^pointer/.test(tipo) ? PointerEvent : MouseEvent;
    t.dispatchEvent(new C(tipo, {bubbles: true, cancelable: true, composed: true, view: window, detail: 1,
      clientX: p.x, clientY: p.y, button: 0, buttons: /down|move/.test(tipo) ? 1 : 0, pointerId: 1, isPrimary: true}));
  };
  const avisar = function(el, quais){
    quais.forEach(function(q){ el.dispatchEvent(new Event(q, {bubbles: true})); });
  };
  const inedito = function(nome){
    const tudo = document.body.innerText + Array.from(document.querySelectorAll('input')).map(function(x){ return x.value; }).join('\n');
    let k = 1;
    while(tudo.includes(k > 1 ? nome + ' ' + k : nome)) k++;
    return k > 1 ? nome + ' ' + k : nome;
  };
  let dela = new Set(), largada = '';
  const largar = function(el, antes){ el.blur(); el.value = largada = antes; };
  const voltou = function(id){ const el = achar(id); return !!el && el.value !== largada; };
  const agir = function(id, valor, coberta, larga){
    const el = achar(id);
    if(!el) return {fez: false, porque: 'sumiu'};
    const campo = el.tagName === 'LABEL' ? (alvo_do_rotulo(el) || el) : el;
    dela = new Set([campo.__bk, ...(caixa(campo) && campo.name ? Array.from(document.getElementsByName(campo.name)).map(function(x){ return x.__bk; }) : [])]);
    if(desligada(el)) return {fez: false, porque: 'desligada'};
    if(do_duplo(el) || id.endsWith('+duplo')){
      const r = (do_duplo(el) || el).getBoundingClientRect(), meio = {x: r.left + r.width / 2, y: r.top + r.height / 2};
      rato(document.elementFromPoint(meio.x, meio.y) || el, 'dblclick', meio);
      return {fez: true, valor: 'duplo clique'};
    }
    const p = nela(el);
    if(!p.em && !coberta) return {fez: false, porque: 'coberta por ' + p.quem};
    const t = p.em || el, alvo = el.tagName === 'LABEL' ? (alvo_do_rotulo(el) || el) : el, que = id.endsWith('+clica') ? 'clica' : tipo(el);
    if(que === 'escolhe'){
      const antes = alvo.selectedIndex, n = alvo.options.length, de = alvo.value;
      let i = -1;
      if(valor !== null && valor !== undefined) i = Array.from(alvo.options).findIndex(function(o){ return o.value === String(valor) || o.text.trim() === String(valor); });
      else for(let k = 1; k < n && i < 0; k++){
        const o = alvo.options[(antes + k + n) % n];
        if(!o.disabled && !o.hidden && o.value !== '' && !(o.parentElement && o.parentElement.disabled)) i = (antes + k + n) % n;
      }
      if(i < 0) return {fez: false, porque: 'sem outra opção'};
      alvo.focus(); alvo.selectedIndex = i; avisar(alvo, ['input', 'change']);
      const foi = alvo.options[i] ? alvo.options[i].text.trim() : '';
      if(larga) largar(alvo, de);
      return {fez: true, valor: foi};
    }
    if(que === 'arrasta'){
      const antes = alvo.value, min = Number(alvo.min || 0), max = Number(alvo.max || 100);
      rato(t, 'pointerdown', p); rato(t, 'mousedown', p); alvo.focus();
      const quer = valor !== null && valor !== undefined ? Number(valor)
        : (Number(antes) + (max - min) * .25 <= max ? Number(antes) + (max - min) * .25 : Number(antes) - (max - min) * .25);
      for(const f of [.5, 1]){ alvo.value = String(Number(antes) + (quer - Number(antes)) * f); avisar(alvo, ['input']); }
      rato(t, 'pointerup', p); rato(t, 'mouseup', p); avisar(alvo, ['change']);
      const foi = alvo.value;
      if(larga) largar(alvo, antes);
      return {fez: foi !== antes, valor: foi, porque: foi !== antes ? '' : 'não andou'};
    }
    if(que === 'escreve'){
      const quer = valor !== null && valor !== undefined ? String(valor)
        : alvo.type === 'color' ? '#3366cc' : alvo.type === 'number' ? String(Number(alvo.value || 0) + 1) : inedito('Bancada');
      alvo.focus();
      if(alvo.isContentEditable) alvo.textContent = quer; else alvo.value = quer;
      avisar(alvo, ['input', 'change']);
      if(alvo.tagName !== 'TEXTAREA') alvo.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}));
      alvo.blur();
      return {fez: true, valor: quer};
    }
    if(que === 'ordena'){
      const casa = el.classList.contains('linha') && el.closest('.lugar');
      const pares = (casa ? Array.from(document.querySelectorAll('.lugar')).filter(function(x){ return x !== casa; })
        : Array.from(el.parentElement.children).filter(function(x){ return x !== el && x.draggable; })).filter(presente);
      const vai = pares[0] || el.parentElement;
      if(!pares.length) return {fez: false, porque: 'não tem par para trocar de lugar'};
      const dados = new DataTransfer(), r = vai.getBoundingClientRect(), depois = el.compareDocumentPosition(vai) & 4;
      const joga = function(q, onde, y){ onde.dispatchEvent(new DragEvent(q, {bubbles: true, cancelable: true, dataTransfer: dados, clientX: r.left + r.width / 2, clientY: y})); };
      joga('dragstart', el, r.top); joga('dragenter', vai, r.top); joga('dragover', vai, depois ? r.bottom - 2 : r.top + 2);
      joga('drop', vai, depois ? r.bottom - 2 : r.top + 2); joga('dragend', el, r.top);
      return {fez: true, valor: 'trocou de lugar'};
    }
    if(id.endsWith('+clica')){
      el.focus(); el.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true, cancelable: true}));
      return {fez: true, valor: 'Enter'};
    }
    ['pointerover', 'mouseover', 'pointerdown', 'mousedown'].forEach(function(q){ rato(t, q, p); });
    if(alvo.focus) alvo.focus({preventScroll: true});
    ['pointerup', 'mouseup'].forEach(function(q){ rato(t, q, p); });
    if(t.click) t.click(); else rato(t, 'click', p);
    if(!document.contains(t)) return {fez: true, valor: ''};
    if(valor === 'duplo') rato(t, 'dblclick', p);
    return {fez: true, valor: ''};
  };
  const retratos = {};
  const retratar = function(qual){
    const m = new Map(), vez = {};
    for(const el of document.body.querySelectorAll('*')){
      if(/^(SCRIPT|STYLE|TEMPLATE)$/.test(el.tagName) || el.closest('.hef-nav-moldura')) continue;
      const pai = el.parentElement;
      let i = 0;
      for(let a = el.previousElementSibling; a; a = a.previousElementSibling) i++;
      const chave = (pai === document.body ? '' : (pai.__bk || '')) + '/' + i;
      el.__bk = chave;
      if(el.closest('svg') && el.tagName !== 'svg' && !el.id && !el.getAttribute('class')) continue;
      const classes = (el.getAttribute('class') || '').split(/\s+/).filter(function(c){ return c && !/^hef-/.test(c); }).sort().join('.');
      let doDono = '';
      for(const n of el.childNodes) if(n.nodeType === 3) doDono += n.nodeValue;
      const ligados = ['aria-pressed', 'aria-checked', 'aria-selected', 'aria-expanded', 'aria-hidden', 'hidden', 'open', 'href', 'src', 'style', 'disabled', 'data-colorway']
        .map(function(a){ return el.hasAttribute(a) ? a + '=' + el.getAttribute(a) : ''; }).join(';');
      m.set(chave, [presente(el) ? 1 : 0, doDono.replace(/\s+/g, ' ').trim(), classes, ligados,
        'value' in el ? String(el.value) : '', el.checked === undefined ? '' : String(el.checked)].join('\u0001'));
    }
    retratos[qual] = m;
    return m.size;
  };
  const no = function(chave){
    let el = document.body;
    for(const i of chave.split('/').slice(1)){ el = el && el.children[Number(i)]; }
    if(!el) return 'saiu';
    const c = el.closest('[data-campo],[data-gesto],[id]');
    return (dono(el) ? dono(el) + ' ' : '') + el.tagName.toLowerCase() + (c ? ' em ' + (c.dataset.campo || c.dataset.gesto || c.id) : '');
  };
  const mudou = function(a, b){
    const x = retratos[a] || new Map(), y = retratos[b] || new Map(), fora = [];
    const lido = function(m, k){ const v = m.get(k); return v !== undefined && dela.has(k) ? v.split('\u0001').slice(0, 4).join('\u0001') : v; };
    for(const k of y.keys()) if(lido(x, k) !== lido(y, k)) fora.push(k);
    for(const k of x.keys()) if(!y.has(k)) fora.push(k);
    return fora;
  };
  const textos = function(){
    const fora = [], anda = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while(anda.nextNode()){
      const n = anda.currentNode, el = n.parentElement;
      if(!el || /^(SCRIPT|STYLE|TEMPLATE|OPTION)$/.test(el.tagName) || el.closest('.log') || !presente(el)) continue;
      const t = n.nodeValue.replace(/\s+/g, ' ').trim();
      if(t) fora.push({em: dono(el), texto: t, intacto: !!el.closest('[translate="no"]')});
    }
    for(const el of document.querySelectorAll('[title],[data-hef-dica],[data-dica],[placeholder],[aria-label]')){
      if(!presente(el)) continue;
      for(const a of ['title', 'data-hef-dica', 'data-dica', 'placeholder', 'aria-label'])
        if(el.getAttribute(a)) fora.push({em: dono(el), texto: el.getAttribute(a).replace(/\s+/g, ' ').trim(), dica: true});
    }
    return fora;
  };
  const cor = function(c){
    let m = /^rgba?\(([\d.]+), ([\d.]+), ([\d.]+)(?:, ([\d.]+))?\)/.exec(c || ''), k = 1;
    if(!m){ m = /^color\(srgb ([\d.]+) ([\d.]+) ([\d.]+)(?: \/ ([\d.]+))?\)/.exec(c || ''); k = 255; }
    return m ? [m[1] * k, m[2] * k, m[3] * k, m[4] === undefined ? 1 : Number(m[4])] : null;
  };
  const e_vermelho = function(c){
    const v = cor(c);
    if(!v || v[3] < .25) return false;
    const M = Math.max(v[0], v[1], v[2]), m = Math.min(v[0], v[1], v[2]);
    if(M !== v[0] || M < 110 || (M - m) / M < .55) return false;
    const h = 60 * (v[1] - v[2]) / (M - m);
    return h > -12 && h < 14;
  };
  const da_cor_do_aparelho = function(el){
    return !!el.closest('svg.ds,svg.cv-ds,.desenho,[data-colorway],[data-plastico],.ext-desenho,input[type="color"],.cor,.cores,.paleta,.tom,.tira-luz,path.peca,[data-gesto="cor"]');
  };
  const no_rolo = function(el){
    for(let p = el.parentElement; p && p !== document.body; p = p.parentElement) if(/auto|scroll/.test(getComputedStyle(p).overflowY)) return true;
    return false;
  };
  const invariantes = function(){
    const raiz = document.scrollingElement, vermelhos = [], acesas = [], bordas = [];
    const presa = [document.documentElement, document.body].some(function(e){ return getComputedStyle(e).overflowY === 'hidden'; });
    let passou = 0;
    for(const el of document.body.querySelectorAll('*')){
      if(!presente(el)) continue;
      const s = getComputedStyle(el), plastico = s.getPropertyValue('--plastico').trim();
      const quem = el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + '.' + Array.from(el.classList).join('.');
      const letra = Array.from(el.childNodes).some(function(n){ return n.nodeType === 3 && n.nodeValue.trim(); });
      if(presa && (letra || el.dataset.gesto) && !no_rolo(el)) passou = Math.max(passou, Math.ceil(el.getBoundingClientRect().bottom - raiz.clientHeight));
      const pintas = [['fundo', s.backgroundColor]];
      if(letra) pintas.push(['letra', s.color]);
      if(parseFloat(s.borderTopWidth) > 0 && s.borderTopStyle !== 'none') pintas.push(['borda', s.borderTopColor]);
      if(el.ownerSVGElement) pintas.push(['tinta', s.fill], ['traço', s.stroke]);
      for(const p of pintas) if(e_vermelho(p[1]) && !da_cor_do_aparelho(el)){
        const t = document.createElement('i'); t.style.color = plastico; document.body.appendChild(t);
        const igual = plastico && getComputedStyle(t).color === p[1]; t.remove();
        if(!igual) vermelhos.push(dono(el) + ' ' + quem + ' ' + p[0] + ' ' + p[1]);
      }
      if(!el.closest('#mod-janela') && /(^| )(cv-apertado|cv-aceso|apertado|apertada)( |$)/.test(el.getAttribute('class') || '')) acesas.push((dono(el) + ' ' + quem).trim());
    }
    for(const el of document.querySelectorAll('[data-controle]')){
      const q = el.dataset.controle, s = getComputedStyle(el);
      if(!/^p[1-9]$/.test(q) || !presente(el)) continue;
      bordas.push({dono: q, plastico: s.getPropertyValue('--plastico').trim(), forte: s.getPropertyValue('--border-forte').trim(),
                   borda: parseFloat(s.borderTopWidth) > 0 && s.borderTopStyle !== 'none' ? s.borderTopColor : '',
                   quem: el.tagName.toLowerCase() + '.' + Array.from(el.classList).join('.')});
    }
    return {rolagem: presa ? passou : Math.max(0, raiz.scrollHeight - raiz.clientHeight), vermelhos: vermelhos, acesas: acesas, bordas: bordas,
            letreiros: Array.from(document.querySelectorAll('.letreiro')).filter(presente).map(function(l){
              const r = l.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2, ponta: r.left + 20}; })};
  };
  const letreiro = function(){
    return Array.from(document.querySelectorAll('.letreiro')).filter(presente).map(function(l){
      const t = l.querySelector('.lt-trilho') || l.firstElementChild || l;
      return Math.round(t.getBoundingClientRect().left * 10) / 10; });
  };
  window.__bancada = {inventario: inventario, agir: agir, voltou: voltou, descobrir: descobrir, retratar: retratar, mudou: mudou, no: no, textos: textos,
                      invariantes: invariantes, letreiro: letreiro};
  return 'pronta';
})()
"""


@dataclass
class Peca:
    pagina: str
    id: str
    tipo: str
    gesto: str
    texto: str
    dono: str = ""
    janela: str = ""
    caminho: tuple[str, ...] = ()
    disparou: list[str] = field(default_factory=list)
    classe: str = NAO_MEDIDO
    onde: list[str] = field(default_factory=list)
    porque: str = ""
    em_ms: int = 0
    desperta: bool = False

    @property
    def nome(self) -> str:
        return " › ".join((*self.caminho, self.id))

    @property
    def molde(self) -> str:
        sem_vez = re.sub(r"#\d+$", "", self.id.split("|", 1)[-1])
        return f"{self.tipo}:{re.sub(r'(?i)(?:[0-9a-f]{2}[:_]){5}[0-9a-f]{2}|p[1-9](?=-|$)|[0-9]+', '*', sem_vez)}"


@dataclass(frozen=True)
class Fatos:
    pedidos: tuple[str, ...] = ()
    programas: tuple[str, ...] = ()
    dialogos: tuple[str, ...] = ()
    arquivos: Mapping[str, str] = field(default_factory=dict)
    gestos: int = 0
    desfechos: tuple[tuple[str, str, str], ...] = ()
    pagina: str = ""
    em_voo: int = 0


def so_pergunta(metodo: str) -> bool:
    from hefesto_dualsense4unix.app.ipc_bridge import PERGUNTAS

    return metodo in PERGUNTAS or bool(LEITURA_DO_SERVICO.search(metodo))


def classificar(antes: Fatos, depois: Fatos, mudou: Sequence[str], ativa: bool,
                quieto: Fatos | None = None, guarda: bool = False, manda: bool = True) -> tuple[str, list[str], str]:
    quieto = quieto or antes
    de_fundo = {*antes.pedidos[len(quieto.pedidos):], *antes.programas[len(quieto.programas):],
                *(a for a in {*quieto.arquivos, *antes.arquivos} if quieto.arquivos.get(a) != antes.arquivos.get(a))}
    pedidos = [p for p in depois.pedidos[len(antes.pedidos):] if p not in de_fundo]
    novos = depois.desfechos[len(antes.desfechos):]
    onde = [f"serviço: {p}" for p in dict.fromkeys(pedidos) if not so_pergunta(p)]
    onde += [f"programa: {p}" for p in dict.fromkeys(depois.programas[len(antes.programas):])
             if p not in de_fundo and not PROGRAMA_QUE_SO_LE.search(p)]
    onde += [f"diálogo: {d}" for d in depois.dialogos[len(antes.dialogos):]]
    onde += [f"arquivo: {a}" for a in sorted({*antes.arquivos, *depois.arquivos})
             if a not in de_fundo and antes.arquivos.get(a) != depois.arquivos.get(a)]
    if depois.pagina != antes.pagina:
        onde.append(f"navegou: {depois.pagina}")
    onde += [f"tela: {t}" for t in mudou[:4]]
    if any(d[1] == "sem dono" for d in novos):
        return SEM_DONO, onde, "ninguém registrou o gesto"
    recusas = [d[2] for d in novos if d[1] == RECUSOU]
    if recusas:
        return RECUSOU, onde, recusas[0][:160]
    so_a_tela = all(o.startswith("tela: ") for o in onde)
    if guarda and manda and so_a_tela and not novos and not depois.em_voo:
        return SEM_RESPOSTA, onde, "o valor mudou na tela, e o gesto não chegou a ninguém"
    if onde:
        return RESPONDEU, onde, ""
    if ativa:
        return JA_ESTAVA, [], "a peça já mostrava o que se pediu"
    if any(d[1] == "aplicou" for d in novos):
        return SO_DISSE, [], "o gesto voltou aplicado, e nem serviço, nem arquivo, nem tela mudaram"
    if depois.em_voo:
        return NAO_MEDIDO, [], "o gesto ainda não tinha voltado"
    if guarda and not manda:
        return NAO_MEDIDO, [], CAMPO_SEM_GESTO
    return SEM_RESPOSTA, [], "nada mudou no serviço, no arquivo nem na tela"


def resumo(pecas: Iterable[Peca]) -> dict[str, Any]:
    pecas = list(pecas)
    contas = Counter(p.classe for p in pecas)
    return {"pecas": len(pecas), "contas": dict(sorted(contas.items())),
            "reprovam": [f"{p.pagina} · {p.nome} · {p.classe}: {p.porque}" for p in pecas if p.classe in REPROVAM],
            "nao_medidas": dict(Counter(p.porque for p in pecas if p.classe == NAO_MEDIDO)),
            "gestos": sorted({g for p in pecas for g in p.disparou})}


Volta = Generator[tuple[Any, ...], Any, Any]


class Laco:
    def __init__(self, perguntar: Callable[[str, Callable[[Any, Any], None]], None], depois: Callable[[int, Callable[[], bool]], Any],
                 ao_fim: Callable[[Any, BaseException | None], None]) -> None:
        self._perguntar, self._depois, self._ao_fim = perguntar, depois, ao_fim
        self._volta: Volta | None = None

    def rodar(self, volta: Volta) -> None:
        self._volta = volta
        self._seguir(None)

    def _seguir(self, valor: Any, erro: BaseException | None = None) -> bool:
        assert self._volta is not None
        try:
            pedido = self._volta.throw(erro) if erro else self._volta.send(valor)
        except StopIteration as fim:
            self._ao_fim(fim.value, None)
            return False
        except BaseException as falha:
            self._ao_fim(None, falha)
            return False
        if pedido[0] == "espera":
            self._depois(int(pedido[1]), lambda: self._seguir(None))
            return False
        self._pedir(pedido, 0)
        return False

    def _pedir(self, pedido: tuple[Any, ...], tentativa: int) -> None:
        respondido = [False]

        def respondeu(texto: Any, mal: Any) -> None:
            if respondido[0]:
                return
            respondido[0] = True
            if mal and tentativa < 3 and ".agir(" not in pedido[1]:
                self._depois(1500, lambda: bool(self._pedir(pedido, tentativa + 1)))
                return
            falha = RuntimeError(f"a página não respondeu: {mal}") if mal else None
            self._depois(0, lambda: self._seguir(None if falha else json.loads(texto) if texto else None, falha))

        def calou() -> bool:
            respondeu(None, "10 s de silêncio")
            return False

        self._depois(10_000, calou)
        antes = f"{MAOS}, " if tentativa and pedido[1] != MAOS else ""
        self._perguntar(f"JSON.stringify(({antes}{pedido[1]}))", respondeu)


def chamar(funcao: str, *args: Any) -> str:
    return f"window.__bancada.{funcao}({', '.join(json.dumps(a) for a in args)})"


class Explorador:
    def __init__(self, casa: Any, *, perigosos: bool = False, por_molde: int = 0, janelas: int = 3, olhar_ms: int = 100,
                 teto_ms: int = 2500, quieto_ms: int = 350, dizer: Callable[[str], None] = print) -> None:
        self.casa, self.perigosos, self.por_molde, self.janelas = casa, perigosos, por_molde, janelas
        self.olhar_ms, self.teto_ms, self.quieto_ms, self.dizer = olhar_ms, teto_ms, quieto_ms, dizer
        self.pecas: list[Peca] = []
        self.respondem: dict[tuple[str, str], bool] = {}
        self.volta: dict[str, list[str]] = {}

    def _inventario(self) -> Volta:
        yield ("js", MAOS)
        return (yield ("js", chamar("inventario")))

    def _abrir(self, pagina: str, caminho: Sequence[str], alvo: str = "") -> Volta:
        yield from self.casa.abrir(pagina)
        lidas = yield from self._inventario()
        for passo in caminho:
            if alvo and alvo in {c["id"] for c in lidas}:
                return lidas
            feito = yield ("js", chamar("agir", passo, None, False))
            if not feito["fez"]:
                return None
            yield ("espera", 500)
            lidas = yield from self._inventario()
        return lidas

    def _o_ruido(self) -> Volta:
        yield ("js", chamar("retratar", "a"))
        yield ("espera", self.quieto_ms)
        yield ("js", chamar("retratar", "b"))
        return set((yield ("js", chamar("mudou", "a", "b"))))

    def agir(self, peca: Peca, crua: Mapping[str, Any], valor: Any = None) -> Volta:
        quieto = self.casa.fatos()
        ruido = yield from self._o_ruido()
        antes = self.casa.fatos()
        comeco = time.monotonic()
        try:
            feito = yield ("js", chamar("agir", peca.id, valor, False))
        except RuntimeError as mudez:
            feito = {"fez": False, "porque": str(mudez)}
        if not feito["fez"]:
            peca.classe, peca.porque = NAO_MEDIDO, feito["porque"]
            return False
        mudou: list[str] = []
        while True:
            yield ("espera", self.olhar_ms)
            depois = self.casa.fatos()
            passou = (time.monotonic() - comeco) * 1000
            if depois.pagina == antes.pagina:
                yield ("js", MAOS)
                yield ("js", chamar("retratar", "c"))
                mexidas = [k for k in (yield ("js", chamar("mudou", "b", "c"))) if k not in ruido]
                mudou = yield ("js", f"{json.dumps(mexidas[:4])}.map(window.__bancada.no)")
            classe, onde, porque = classificar(antes, depois, mudou, bool(crua.get("ativa")), quieto,
                                              bool(crua.get("guarda")), bool(crua.get("manda")))
            pousou = depois.em_voo == 0
            if (classe in (RESPONDEU, RECUSOU, SEM_DONO) and pousou and passou > 2.5 * self.olhar_ms) or passou > self.teto_ms:
                break
        if classe == SO_DISSE and crua.get("fixa"):
            classe, porque = JA_ESTAVA, "o desenho marca a peça como fixa: não se troca ali"
        elif classe == SO_DISSE and peca.texto.startswith("Relê"):
            classe, porque = JA_ESTAVA, "releu, e a tela já mostrava o que está no disco"
        elif classe == SO_DISSE and crua["tipo"] in ("escolhe", "arrasta") and (yield from self._a_escolha_volta(peca.id)):
            classe, onde, porque = RESPONDEU, [VOLTOU_DO_DONO], ""
        peca.classe, peca.onde, peca.porque, peca.em_ms = classe, onde, porque, round(passou)
        peca.disparou = [d[0] for d in depois.desfechos[len(antes.desfechos):]] or self.casa.gestos_desde(antes.gestos)
        return True

    def _a_escolha_volta(self, qual: str) -> Volta:
        comeco = time.monotonic()
        if not (yield ("js", chamar("agir", qual, None, False, True)))["fez"]:
            return False
        while (time.monotonic() - comeco) * 1000 < self.teto_ms:
            yield ("espera", self.olhar_ms)
            if (yield ("js", chamar("voltou", qual))):
                return True
        return False

    def _mexer_antes_na_vizinha(self, peca: Peca, crua: Mapping[str, Any], lidas: Sequence[Mapping[str, Any]]) -> Volta:
        vizinhas = sorted((c for c in lidas if c["id"] != peca.id and not c["desligada"] and c["tipo"] != "aba" and c["janela"] == crua["janela"]
                           and self.respondem.get((peca.pagina, c["id"])) and not self.casa.perigo(peca.pagina, c["gesto"])),
                          key=lambda c: (c["gesto"] != crua["gesto"], abs(c["y"] - crua["y"]) * 4 + abs(c["x"] - crua["x"])))
        if peca.classe == RECUSOU:
            vizinhas = [v for v in vizinhas if v["id"].endswith("+clica")][:1]
        antes = [(v["id"],) for v in vizinhas[:3]]
        if "padrão" in peca.texto.lower():
            de_dentro = [(*p.caminho, p.id) for p in self.pecas if p.pagina == peca.pagina and p.caminho and p.gesto and p.tipo != "aba"
                         and p.classe == RESPONDEU and not self.casa.perigo(p.pagina, p.gesto)]
            por_caminho = [[d for d in de_dentro if d[0] == raiz][:4] for raiz in dict.fromkeys(d[0] for d in de_dentro)]
            antes = [(v["id"],) for v in vizinhas[:12]] + [d for ds in por_caminho[:4] for d in ds]
        for gestos in antes:
            for vizinha in gestos:
                feito = yield ("js", chamar("agir", vizinha, None, False))
                if not feito["fez"]:
                    break
                yield ("espera", 700)
            outra = Peca(peca.pagina, peca.id, peca.tipo, peca.gesto, peca.texto)
            if not feito["fez"] or not (yield from self.agir(outra, crua)):
                yield from self._abrir(peca.pagina, peca.caminho)
                continue
            if outra.classe in (RESPONDEU, RECUSOU):
                peca.classe, peca.onde, peca.em_ms, peca.disparou = outra.classe, outra.onde, outra.em_ms, outra.disparou
                peca.porque = f"só depois de mexer em {gestos[-1]}"
                return

    def _devolver(self, pagina: str, escolhas: Sequence[str], lidas: Sequence[dict[str, Any]], alvo: str = "") -> Volta:
        for escolha in escolhas:
            if alvo and any(c["id"] == alvo and not c["desligada"] for c in lidas):
                break
            crua = next((c for c in lidas if c["id"] == escolha), None)
            if crua is None or crua["ativa"] or crua["desligada"] or self.casa.perigo(pagina, crua["gesto"]):
                continue
            yield ("js", chamar("agir", escolha, None, False))
            for _ in range(5 if alvo else 1):
                yield ("espera", 900)
                lidas = yield from self._inventario()
                if any(c["id"] == alvo and not c["desligada"] for c in lidas):
                    break
        return lidas

    def pagina(self, pagina: str) -> Volta:
        lidas = yield from self._abrir(pagina, ())
        yield from self.casa.conferir(pagina, "")
        moldes: Counter[str] = Counter()
        vistas: set[tuple[str, str]] = set()
        fila: list[tuple[Peca, dict[str, Any]]] = []

        def entrar(cruas: Sequence[dict[str, Any]], caminho: tuple[str, ...]) -> None:
            for c in cruas:
                chave = (c["janela"], c["id"])
                if chave in vistas:
                    continue
                vistas.add(chave)
                peca = Peca(pagina, c["id"], c["tipo"], c["gesto"], c["texto"], c["dono"], c["janela"], caminho)
                moldes[peca.molde] += 1
                if self.por_molde and moldes[peca.molde] > self.por_molde:
                    peca.porque = "igual a outra já clicada (amostra)"
                    self.pecas.append(peca)
                    continue
                self.pecas.append(peca)
                fila.append((peca, c))

        def vez(item: tuple[Peca, dict[str, Any]]) -> tuple[int, int]:
            peca = item[0]
            return -1 if peca.desperta else len(peca.caminho), 2 if peca.tipo == "aba" else int(bool(self.casa.perigo(pagina, peca.gesto)))

        entrar(lidas, ())
        aberto: tuple[str, ...] | None = ()
        ultima = ""
        self.volta = {}
        do_comeco = [c["id"] for c in lidas if c["ativa"]]
        dormindo: dict[tuple[tuple[str, ...], str], tuple[Peca, dict[str, Any]]] = {}
        repetir: list[tuple[Peca, dict[str, Any]]] = []
        while fila or repetir:
            if not fila:
                fila, repetir = [(p, {**c, "ativa": False, "outra_vez": True}) for p, c in repetir], []
                aberto = None
            fila.sort(key=vez)
            peca, crua = fila.pop(0)
            perigo = self.casa.perigo(pagina, peca.gesto)
            if perigo and not self.perigosos:
                peca.porque = SO_NA_VIRTUAL
                continue
            agora = {c["id"]: c for c in lidas or ()} if aberto == peca.caminho else {}
            if peca.id in agora and agora[peca.id]["desligada"]:
                lidas = yield from self._devolver(pagina, self.volta.get(peca.id) or do_comeco, lidas or (), peca.id)
                agora = {c["id"]: c for c in lidas}
            if agora.get(peca.id, crua)["desligada"]:
                peca.porque = "desligada"
                dormindo[(peca.caminho, peca.id)] = (peca, crua)
                continue
            if aberto != peca.caminho:
                lidas = yield from self._abrir(pagina, peca.caminho, peca.id)
                aberto = peca.caminho
                if lidas is None:
                    peca.porque, aberto = "o caminho até ela não abriu de novo", None
                    continue
            aqui = {c["id"]: c for c in lidas}
            if peca.id not in aqui:
                lidas = yield from self._abrir(pagina, peca.caminho, peca.id)
                if lidas and peca.id not in {c["id"] for c in lidas}:
                    lidas = yield from self._devolver(pagina, self.volta.get(peca.id) or do_comeco, lidas, peca.id)
                if lidas is None or peca.id not in {c["id"] for c in lidas}:
                    peca.porque, aberto = "sumiu depois de outro gesto", None
                    continue
                aqui = {c["id"]: c for c in lidas}
            if aqui[peca.id]["desligada"]:
                lidas = yield from self._devolver(pagina, self.volta.get(peca.id) or do_comeco, lidas, peca.id)
                aqui = {**aqui, **{c["id"]: c for c in lidas}}
            crua = {**aqui[peca.id], "outra_vez": crua.get("outra_vez")}
            fez = yield from self.agir(peca, crua)
            if not fez and peca.porque == "desligada":
                dormindo[(peca.caminho, peca.id)] = (peca, crua)
                continue
            if not fez and peca.porque.startswith("coberta por"):
                de_cima = [c for c in (yield from self._inventario()) if c["id"] not in aqui]
                if (yield ("js", chamar("descobrir", peca.id))):
                    if ultima and len(peca.caminho) < self.janelas:
                        entrar(de_cima, (*peca.caminho, ultima))
                    yield ("espera", 600)
                    peca.porque = ""
                    fez = yield from self.agir(peca, crua)
            if not fez and peca.porque.startswith(("coberta por", "sumiu", "a página não")):
                de_novo = yield from self._abrir(pagina, peca.caminho, peca.id)
                if de_novo and peca.id in {c["id"] for c in de_novo}:
                    aqui, peca.porque = {c["id"]: c for c in de_novo}, ""
                    fez = yield from self.agir(peca, crua)
            if fez and peca.classe == RESPONDEU:
                ultima = peca.id
            muda = peca.classe in (JA_ESTAVA, SO_DISSE, SEM_RESPOSTA, RECUSOU)
            if fez and muda and crua["outra_vez"]:
                yield from self._mexer_antes_na_vizinha(peca, crua, lidas or [])
            elif fez and muda:
                repetir.append((peca, crua))
            self.respondem[(pagina, peca.id)] = peca.classe == RESPONDEU and not any(o.startswith("navegou") for o in peca.onde)
            self.dizer(f"{pagina} · {peca.nome} · {peca.tipo} · {peca.classe}: {'; '.join(peca.onde[:2]) or peca.porque}")
            if self.casa.fatos().pagina != pagina:
                aberto = None
                continue
            novas = yield from self._inventario()
            if peca.classe == RESPONDEU and not peca.gesto and peca.id in (restam := {c["id"] for c in novas}) and restam < set(aqui):
                yield ("js", chamar("agir", peca.id, None, False))
                yield ("espera", 900)
                novas = yield from self._inventario()
            if peca.janela and not any(c["janela"] == peca.janela for c in novas):
                self.respondem[(pagina, peca.id)] = False
            ligadas = {c["id"] for c in novas if not c["desligada"]}
            apagadas = [i for i, c in aqui.items() if c["ativa"] and not any(n["ativa"] for n in novas if n["id"] == i)]
            if not apagadas:
                apagadas = [i for i, c in aqui.items() if i != peca.id and i.split("|")[:3] == peca.id.split("|")[:3]] or [peca.id]
            if peca.classe == RESPONDEU and not perigo:
                self.volta |= {i: apagadas for i, c in aqui.items() if not c["desligada"] and i not in ligadas}
            for c in novas:
                if not c["desligada"] and (acordou := dormindo.pop((peca.caminho, c["id"]), None)):
                    acordou[0].porque, acordou[0].desperta = "", True
                    fila.append((acordou[0], c))
            if {c["id"] for c in novas} != set(aqui):
                aberto = None
                if len(peca.caminho) < self.janelas and peca.classe == RESPONDEU:
                    entrar([c for c in novas if c["id"] not in aqui], (*peca.caminho, peca.id))
                    if any(c["janela"] and c["id"] not in aqui for c in novas):
                        yield from self.casa.conferir(pagina, peca.id)
            lidas = novas
        if do_comeco and (lidas := (yield from self._abrir(pagina, ()))):
            yield from self._devolver(pagina, do_comeco, lidas)
        return self.pecas


ZERADO = re.compile(r"[+-]?0([.,]0+)?\D{0,3}$")
IGNORA_NO_PERFIL = re.compile(r"(^|\.)(salvo_em|modificado_em|atualizado_em|updated_at|quando|versao_do_app)$")


def diferencas(antes: Any, depois: Any, onde: str = "") -> list[str]:
    if isinstance(antes, dict) and isinstance(depois, dict):
        fora: list[str] = []
        for k in sorted({*antes, *depois}):
            aqui = f"{onde}.{k}".lstrip(".")
            if IGNORA_NO_PERFIL.search(aqui):
                continue
            if k in antes or not onde:
                fora += diferencas(antes.get(k), depois.get(k), aqui)
        return fora
    return [] if antes == depois else [f"{onde}: {json.dumps(antes, ensure_ascii=False)[:60]} virou {json.dumps(depois, ensure_ascii=False)[:60]}"]


def _rgb(texto: str) -> tuple[int, int, int] | None:
    if m := re.match(r"#([0-9a-fA-F]{6})", texto.strip()):
        return tuple(bytes.fromhex(m.group(1)))  # type: ignore[return-value]
    if m := re.match(r"rgba?\(([\d.]+), ([\d.]+), ([\d.]+)", texto.strip()):
        return tuple(round(float(x)) for x in m.groups())  # type: ignore[return-value]
    return None


def julgar_invariantes(lido: Mapping[str, Any], textos: Sequence[Mapping[str, Any]], exemplos: Sequence[str],
                       banida: Callable[[str], str | None], apertadas: frozenset[str] = frozenset()) -> list[str]:
    fora = [f"rolagem vertical: sobram {lido['rolagem']} px"] if lido["rolagem"] > 1 else []
    fora += [f"vermelho: {v}" for v in dict.fromkeys(lido["vermelhos"])]
    fora += [f"palavra proibida «{p}» em «{t['texto'][:60]}»" for t in textos if not t.get("intacto") and (p := banida(t["texto"]))]
    fora += [f"dado de exemplo: {e}" for e in exemplos]
    fora += [f"peça acesa sem aperto: {a}" for a in lido["acesas"] if a.split(" ")[0] not in apertadas]
    por_dono: dict[str, list[Mapping[str, str]]] = {}
    for b in lido["bordas"]:
        if b["plastico"].startswith("#") and b["plastico"].lower() != b["forte"].lower() and b["borda"]:
            por_dono.setdefault(b["dono"], []).append(b)
    for quem, bordas in por_dono.items():
        if not any(_rgb(b["borda"]) == _rgb(b["plastico"]) for b in bordas):
            fora.append(f"borda fora da cor do plástico: {quem} tem {bordas[0]['borda']} e o plástico é {bordas[0]['plastico']}")
    return list(dict.fromkeys(fora))


def _pixels(caminho: Path) -> Any:
    import gi
    import numpy

    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf

    foto = GdkPixbuf.Pixbuf.new_from_file(str(caminho))
    linhas = numpy.frombuffer(foto.get_pixels(), dtype=numpy.uint8)
    largura, canais, passo = foto.get_width(), foto.get_n_channels(), foto.get_rowstride()
    cheia = numpy.zeros(foto.get_height() * passo, dtype=numpy.uint8)
    cheia[:linhas.size] = linhas
    return cheia.reshape(foto.get_height(), passo)[:, :largura * canais].reshape(-1, largura, canais)[:, :, :3].astype(int)


def comparar_fotos(antes: Path, depois: Path, pecas: Sequence[Mapping[str, Any]] = (), ladrilho: int = 8,
                   folga: int = 12) -> dict[str, Any]:
    a, b = _pixels(antes), _pixels(depois)
    if a.shape != b.shape:
        return {"igual": False, "porque": f"o tamanho mudou de {a.shape[1]}x{a.shape[0]} para {b.shape[1]}x{b.shape[0]}", "onde": []}
    ys, xs = (abs(a - b).max(axis=2) > folga).nonzero()
    soltos = set(zip((ys // ladrilho).tolist(), (xs // ladrilho).tolist(), strict=True))
    caixas = []
    while soltos:
        pilha, grupo = [soltos.pop()], []
        while pilha:
            y, x = pilha.pop()
            grupo.append((y, x))
            for viz in [(y + dy, x + dx) for dy in (-2, -1, 0, 1, 2) for dx in (-2, -1, 0, 1, 2)]:
                if viz in soltos:
                    soltos.remove(viz)
                    pilha.append(viz)
        y0, x0 = min(g[0] for g in grupo) * ladrilho, min(g[1] for g in grupo) * ladrilho
        y1, x1 = (max(g[0] for g in grupo) + 1) * ladrilho, (max(g[1] for g in grupo) + 1) * ladrilho
        dentro = [p["id"] for p in pecas if p["x"] < x1 and p["x"] + p["w"] > x0 and p["y"] < y1 and p["y"] + p["h"] > y0]
        caixas.append({"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "pecas": dentro[:6]})
    caixas.sort(key=lambda c: -c["w"] * c["h"])
    return {"igual": not caixas, "mudou_por_cento": round(100 * len(ys) / (a.shape[0] * a.shape[1]), 3), "onde": caixas[:20]}


class Fora:
    def __init__(self, lar: Path, de_mentira: Path | None) -> None:
        self.lar, self.de_mentira = lar, de_mentira
        self.pedidos: list[str] = []
        self.programas: list[str] = []
        self.dialogos: list[str] = []
        self.mortes: list[str] = []
        self._somas: dict[str, tuple[int, int, str]] = {}
        self._calado = threading.local()

    def vestir(self) -> None:
        from hefesto_dualsense4unix.cli import ipc_client

        original = ipc_client.IpcClient.call
        pedidos = self.pedidos

        async def call(cliente: Any, method: str, *args: Any, **kwargs: Any) -> Any:
            pedidos.append(method)
            return await original(cliente, method, *args, **kwargs)

        ipc_client.IpcClient.call = call  # type: ignore[method-assign]
        if self.de_mentira is not None:
            pasta = self.lar / "bin-da-bancada"
            pasta.mkdir(exist_ok=True)
            for nome in PROGRAMAS_DE_MENTIRA:
                if not (self.de_mentira / nome).exists():
                    (pasta / nome).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                    (pasta / nome).chmod(0o755)
            os.environ["PATH"] = f"{self.de_mentira}:{pasta}:{os.environ['PATH']}"
        sys.addaudithook(self._escutar)

    def _escutar(self, evento: str, args: tuple[Any, ...]) -> None:
        if evento not in ("subprocess.Popen", "os.posix_spawn", "os.exec", "os.system", "os.kill", "os.killpg") or getattr(self._calado, "x", False):
            return
        self._calado.x = True
        try:
            if evento in ("os.kill", "os.killpg"):
                if args[1] and self.de_mentira is not None and not self._e_do_lar(args[0]):
                    self.mortes.append(f"{evento} {args[1]}")
                    raise ProcessLookupError(f"a bancada não deixa mandar sinal para fora do lar ({args[0]})")
                return
            linha = args[1] if len(args) > 1 and evento != "os.system" else args[0]
            partes = [os.fsdecode(x) for x in linha] if isinstance(linha, (list, tuple)) else os.fsdecode(linha).split()
            programa = shutil.which(partes[0]) or partes[0]
            dito = " ".join([Path(partes[0]).name, *partes[1:]]).replace(str(self.lar), "~")[:160]
            self.programas.append(dito)
            if self.de_mentira is None or PROGRAMA_QUE_SO_LE.search(dito):
                return
            real = Path(programa).resolve()
            if not (real.is_relative_to(self.de_mentira) or real.is_relative_to(self.lar)):
                raise PermissionError(f"a bancada não deixa rodar {partes[0]} fora da máquina virtual")
        finally:
            self._calado.x = False

    def _e_do_lar(self, pid: int) -> bool:
        try:
            return str(self.lar).encode() in Path(f"/proc/{pid}/environ").read_bytes()
        except OSError:
            return True

    def arquivos(self) -> dict[str, str]:
        fora = {}
        for pasta in (".config", ".local/share", ".local/state"):
            for raiz, pastas, nomes in os.walk(self.lar / pasta):
                pastas[:] = [p for p in pastas if p not in ("webkitgtk", "gstreamer-1.0", "__pycache__", "pulse", "dconf")]
                for nome in nomes:
                    caminho = Path(raiz) / nome
                    if nome.endswith((".log", ".tmp", ".lock")):
                        continue
                    try:
                        s = caminho.stat()
                        velha = self._somas.get(str(caminho))
                        if velha is None or velha[:2] != (s.st_mtime_ns, s.st_size):
                            velha = (s.st_mtime_ns, s.st_size, hashlib.md5(caminho.read_bytes()).hexdigest())
                            self._somas[str(caminho)] = velha
                    except OSError:
                        continue
                    fora[str(caminho.relative_to(self.lar))] = velha[2]
        return fora


BANDEIRAS_DO_PILOTO: dict[str, Any] = {
    "oculta": True, "foto": "", "segundos": 0.0, "passear": False, "parada": 900, "espera": 1200, "incluir_perigosos": False,
    "prova_clique": "", "prova_de_mockup": False, "sem_cravado": False, "sem_selo": False, "teto_de_mockup": -1,
    "voltas_por_aba": 8, "sem_cor": True, "sem_ondas": True, "prova_no_aparelho": False, "entre": 2500, "conta_mutacoes": 0,
    "abre": "01-jogar.html", "na_frente": False}


class CasaDoPiloto:
    def __init__(self, fora: Fora, prefixo: str) -> None:
        import gi

        for nome, versao in (("Gtk", "3.0"), ("Gdk", "3.0"), ("WebKit2", "4.1")):
            gi.require_version(nome, versao)
        from gi.repository import Gdk, GLib

        from hefesto_dualsense4unix.interface import frases_banidas, hefesto_vivo, onde, pacotes

        self.fora, self.prefixo, self.GLib, self.Gdk = fora, prefixo, GLib, Gdk
        self.onde, self.pacotes, self.vivo, self.banida = onde, pacotes, hefesto_vivo, frases_banidas.primeiro_trecho_banido
        self.violacoes: dict[str, list[str]] = {}
        self.fotos: dict[str, str] = {}
        self.indecidiveis: dict[str, int] = {}
        self.letreiros_medidos = 0
        self.avancar_letreiro: list[str] = []
        self.desfechos: list[tuple[str, str, str]] = []
        self.no_ar: set[str] = set()
        casa = self

        class Desfechos(dict):  # type: ignore[type-arg]
            def __setitem__(self, chave: str, valor: tuple[str, str]) -> None:
                casa.desfechos.append((chave.split(":", 1)[-1], *valor))
                super().__setitem__(chave, valor)

        class PilotoDaBancada(hefesto_vivo.Piloto):  # type: ignore[misc]
            def _gesto(self, o: dict[str, Any]) -> None:
                if o.get("voo") and not o.get("vivo"):
                    casa.no_ar.add(str(o["voo"]))
                super()._gesto(o)

            def _pousou(self, voo: str, certo: bool | None = None) -> bool:
                casa.no_ar.discard(str(voo))
                return bool(super()._pousou(voo, certo))

            def _antes_de_instalar(self) -> None:
                if self.pagina not in self.pristino:
                    pagina = self.pagina
                    self.ponte.perguntar(hefesto_vivo.LER_CAMPOS, lambda v, e: self._leu_virgem(pagina, v, e))
                super()._antes_de_instalar()

        self.piloto = PilotoDaBancada(argparse.Namespace(**BANDEIRAS_DO_PILOTO))
        self.piloto.desfechos = Desfechos()
        hefesto_vivo._FECHAR_A_JANELA[:] = [lambda: fora.dialogos.append("a janela pediu para fechar")]

        def escolher(titulo: str, *_a: Any, **_k: Any) -> None:
            fora.dialogos.append(f"escolher arquivo «{titulo}»")

        def salvar(titulo: str, sugestao: str = "", **_k: Any) -> str:
            fora.dialogos.append(f"salvar arquivo «{titulo}»")
            return str(fora.lar / "salvos-pela-bancada" / (Path(sugestao).name or "arquivo"))

        (fora.lar / "salvos-pela-bancada").mkdir(exist_ok=True)
        hefesto_vivo.ponte.escolher_arquivo, hefesto_vivo.ponte.salvar_arquivo = escolher, salvar
        from gi.repository import Gtk

        self.area = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        self.area.connect("owner-change", lambda *_a: fora.dialogos.append("copiou para a área de transferência"))

    def perguntar(self, js: str, volta: Callable[[Any, Any], None]) -> None:
        self.piloto.ponte.perguntar(js, volta)

    def perigo(self, pagina: str, gesto: str) -> bool:
        dito = self.pacotes.GESTOS_QUE_MEXEM.get((pagina, gesto)) or self.pacotes.GESTOS_QUE_MEXEM.get(("*", gesto)) or ""
        return bool(dito and PERIGO.search(dito))

    def fatos(self) -> Fatos:
        return Fatos(tuple(self.fora.pedidos), tuple(self.fora.programas), tuple(self.fora.dialogos), self.fora.arquivos(),
                     len(self.piloto.gestos), tuple(self.desfechos), self.piloto.pagina, len(self.no_ar))

    def gestos_desde(self, quantos: int) -> list[str]:
        return [str(g.get("gesto") or "") for g in list(self.piloto.gestos)[quantos:]]

    def abrir(self, pagina: str) -> Volta:
        for _ in range(300):
            if self.piloto.pronto and any(self.piloto.tiques.values()):
                break
            yield ("espera", 50)
        self.no_ar.clear()
        antes = self.piloto.tiques.get(pagina, 0)
        self.piloto.pronto = False
        self.piloto._instalada_nesta_carga = False
        self.piloto.view.load_uri(self.onde.pagina(pagina, publicado=True).as_uri())
        for _ in range(300):
            yield ("espera", 50)
            if self.piloto.pagina == pagina and self.piloto.pronto and self.piloto.tiques.get(pagina, 0) > antes + 1:
                break
        else:
            raise RuntimeError(f"a página {pagina} não pintou em 15 s")
        yield ("espera", 250)

    def _rato(self, x: float, y: float) -> None:
        view, Gdk = self.piloto.view, self.Gdk
        ponteiro = Gdk.Display.get_default().get_default_seat().get_pointer()
        for tipo in (Gdk.EventType.ENTER_NOTIFY, Gdk.EventType.MOTION_NOTIFY):
            ev = Gdk.Event.new(tipo)
            campo = ev.motion if tipo == Gdk.EventType.MOTION_NOTIFY else ev.crossing
            campo.window, campo.send_event = view.get_window(), 1
            campo.x, campo.y, campo.x_root, campo.y_root, campo.time = x, y, x, y, Gdk.CURRENT_TIME
            ev.set_device(ponteiro)
            view.event(ev)

    def _os_letreiros(self, onde: Sequence[Mapping[str, float]]) -> Volta:
        fora = []
        for i, ponto in enumerate(onde):
            zoom = float(self.piloto.view.get_zoom_level())
            solto = []
            self._rato(ponto["ponta"] * zoom, ponto["y"] * zoom)
            for _ in range(3):
                yield ("espera", 500)
                solto.append((yield ("js", chamar("letreiro")))[i])
            self._rato(ponto["x"] * zoom, ponto["y"] * zoom)
            yield ("espera", 300)
            preso = []
            for _ in range(3):
                preso.append((yield ("js", chamar("letreiro")))[i])
                yield ("espera", 500)
            self._rato(2, 2)
            if len(set(solto)) > 1:
                self.letreiros_medidos += 1
                if len(set(preso)) > 1:
                    fora.append(f"o letreiro {i + 1} anda com o mouse em cima")
        return fora

    def _os_exemplos(self, pagina: str, vivos: Sequence[Sequence[Any]]) -> list[str]:
        r = self.vivo.regua_do_mockup
        texto = self.onde.pagina(pagina, publicado=True).read_text(encoding="utf-8")
        carga = self.piloto._carga_de_agora
        vazios = {str(p) for p in carga.get("vazios") or ()} | ({*self.pacotes.TODOS_OS_LUGARES} - {str(c.get("pref")) for c in self.piloto._mesa_de_agora})
        declarados = r._declarados_do_pacote(carga)
        cravados = r._campos_cravados(texto)
        lidos = [tuple(str(x) for x in v[:4]) for v in vivos]
        alinhados, _novos = r._alinhar(cravados, lidos)
        selos = r._selos_alinhados(cravados, [(*x, bool(v[4])) for x, v in zip(lidos, vivos, strict=True)])
        julgados = r._classificar(cravados, alinhados, declarados, selos)
        self.indecidiveis[pagina] = r._contar(julgados)[r.INDECIDIVEL]
        fora = [f"{v.campo.endereco} = {v.vivo[:60]!r}" for v in julgados
                if v.classe == r.MOCKUP and v.campo.dono not in vazios and v.campo.alvo in self.vivo._ALVOS_QUE_O_LUGAR_VAZIO_COBRA
                and not ZERADO.match(v.vivo.strip()) and v.vivo.strip() not in {"", self.pacotes.TRAVESSAO, v.campo.dono.upper(), v.campo.dono[1:]}]
        cheios = self.vivo._o_desenho_cheio_no_lugar_vazio(cravados, alinhados, vazios, texto)
        ditos = {f"{p}·{k} [html] = {' '.join(re.sub(r'<[^>]*>', ' ', str(v)).split())[:70]!r}" for (p, k), v in declarados.items() if p in vazios}
        return fora + [c for c in cheios if c not in ditos]

    def _apertadas(self) -> frozenset[str]:
        fora = set()
        for c in self.piloto._mesa_de_agora:
            if (c.get("inputs") or {}).get("buttons") or c.get("glifos_on"):
                fora.add(str(c.get("pref")))
        return frozenset(fora)

    def conferir(self, pagina: str, por: str) -> Volta:
        yield ("js", MAOS)
        lido = yield ("js", chamar("invariantes"))
        textos = yield ("js", chamar("textos"))
        vivos = (yield ("js", f"JSON.parse({self.vivo.LER_CAMPOS.strip()})")) if not por else []
        fora = julgar_invariantes(lido, textos, self._os_exemplos(pagina, vivos) if vivos else (), self.banida, self._apertadas())
        if not por:
            fora += yield from self._os_letreiros(lido["letreiros"])
        nome = re.sub(r"[^a-z0-9]+", "-", f"{pagina[:-5]} {por}".lower()).strip("-")[:70]
        self.violacoes[f"{pagina} {por}".strip()] = fora
        pecas = yield ("js", chamar("inventario"))
        self.fotografar(nome, pecas)

    def fotografar(self, nome: str, pecas: Sequence[Mapping[str, Any]]) -> str:
        destino = f"{self.prefixo}-{nome}.png"
        if self.piloto.tela.fotografar(destino):
            Path(destino).with_suffix(".json").write_text(json.dumps(list(pecas), ensure_ascii=False), encoding="utf-8")
            self.fotos[nome] = destino
        return destino

    def os_perfis(self) -> dict[str, Any]:
        fora = {}
        for caminho in sorted((self.fora.lar / ".config").rglob("*.json")):
            if "profiles" in caminho.parts and not re.match(r"\d{8}T\d+", caminho.name):
                try:
                    fora[caminho.name] = json.loads(caminho.read_text(encoding="utf-8"))
                except ValueError:
                    fora[caminho.name] = None
        return fora

    def salvar_sem_escolher(self, pagina: str) -> Volta:
        yield from self.abrir(pagina)
        yield ("js", MAOS)
        for p in (yield ("js", chamar("inventario"))):
            if p["gesto"] == "salvar" and not p["desligada"]:
                break
        else:
            return None
        antes, voltas, de_antes = self.os_perfis(), len(self.desfechos), set(self.no_ar)
        feito = yield ("js", chamar("agir", p["id"], None, False))
        if not feito["fez"] and (yield ("js", chamar("descobrir", p["id"]))):
            yield ("espera", 600)
            feito = yield ("js", chamar("agir", p["id"], None, False))
        if not feito["fez"]:
            return [f"o Salvar não se clicou ({feito['porque']}), e o que ele grava não se mediu"]
        for _ in range(PRAZO_DO_SALVAR_S * 20):
            yield ("espera", 50)
            novos = [d[0] for d in self.desfechos[voltas:]]
            if "salvar" in novos and not self.no_ar - de_antes:
                break
        else:
            return [f"o Salvar não voltou em {PRAZO_DO_SALVAR_S} s, e o que ele grava não se mediu"]
        return [f"Salvar mudou o que ninguém escolheu: {d}" for d in diferencas(antes, self.os_perfis())]


def as_paginas() -> list[str]:
    from hefesto_dualsense4unix.interface import gerar

    return sorted(gerar.PAGINAS.values(), key=lambda p: (p[:2] in ("01", "09"), p))


class Bandeja:
    def __init__(self, fora: Fora) -> None:
        self.fora = fora
        self.viva: Any = None

    def subir(self) -> Volta:
        if self.viva is not None:
            return
        from hefesto_dualsense4unix.app import tray
        from hefesto_dualsense4unix.cli import cmd_tray

        achadas: list[Any] = []
        entrou = tray.AppTray.start

        def start(bandeja: Any) -> bool:
            achadas.append(bandeja)
            entrou(bandeja)
            return False

        tray.AppTray.start = start  # type: ignore[method-assign]
        try:
            cmd_tray.tray_cmd()
        except BaseException as erro:
            if not achadas:
                raise RuntimeError(f"a bandeja não subiu: {erro}") from erro
        finally:
            tray.AppTray.start = entrou  # type: ignore[method-assign]
        self.viva = achadas[0]
        self.viva.on_quit = lambda: self.fora.dialogos.append("a bandeja saiu")
        antes, igual = set(self.itens()), 0
        for _ in range(150):
            yield ("espera", 100)
            agora = set(self.itens())
            antes, igual = agora, igual + 1 if agora == antes else 0
            if igual >= 20 and any(c[0] == "Perfis" for c in agora if len(c) > 1):
                return
        raise RuntimeError("a bandeja não listou os perfis em 15 s")

    def itens(self) -> dict[tuple[str, ...], Any]:
        from gi.repository import Gtk

        def ler(menu: Any, caminho: tuple[str, ...]) -> dict[tuple[str, ...], Any]:
            lidos: dict[tuple[str, ...], Any] = {}
            for item in menu.get_children():
                if isinstance(item, Gtk.SeparatorMenuItem):
                    continue
                aqui = (*caminho, item.get_label() or "")
                lidos |= ler(filho, aqui) if (filho := item.get_submenu()) else {aqui: item}
            return lidos

        return ler(self.viva._menu, ())

    def _fatos(self) -> Fatos:
        return Fatos(tuple(self.fora.pedidos), tuple(self.fora.programas), tuple(self.fora.dialogos), self.fora.arquivos())

    def clicar(self, caminho: tuple[str, ...], perigosos: bool) -> Volta:
        peca = Peca("bandeja", caminho[-1], "clica", "", caminho[-1], caminho=caminho[:-1])
        item = self.itens().get(caminho)
        if item is None:
            peca.porque = "sumiu depois de outro gesto"
        elif not item.get_sensitive():
            peca.porque = "desligada"
        elif re.search(r"serviço|^Sair", caminho[-1]) and not perigosos:
            peca.porque = SO_NA_VIRTUAL
        if peca.porque:
            return peca
        ativa = bool(getattr(item, "get_active", bool)())
        quieto = self._fatos()
        yield ("espera", 700)
        antes, havia = self._fatos(), set(self.itens())
        item.activate()
        for vez in range(150):
            yield ("espera", 100)
            novos = [" › ".join(c) for c in self.itens() if c not in havia]
            peca.classe, peca.onde, peca.porque = classificar(antes, self._fatos(), novos, ativa, quieto)
            peca.em_ms = (vez + 1) * 100
            if peca.classe == RESPONDEU:
                break
        return peca

    def tudo(self, perigosos: bool) -> Volta:
        yield from self.subir()
        pecas = []
        for caminho in self.itens():
            pecas.append((yield from self.clicar(caminho, perigosos)))
        return pecas


def _nome_simples(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", sem_acento).strip("_")


def o_perfil_em_linhas(perfil: Any, onde: str) -> list[str]:
    if isinstance(perfil, dict) and perfil:
        return [linha for k in sorted(perfil) for linha in o_perfil_em_linhas(perfil[k], f"{onde}.{k}".lstrip("."))]
    return [f"{onde}={json.dumps(perfil, ensure_ascii=False)}"]


CANAIS = frozenset({"tela.texto", "tela.resposta", "tela.onde", "tela.invariantes", "tela.pecas", "tela.gesto", "tela.reprova",
                    "tela.sem_medida", "perfil.arquivo"})
GESTOS = {"tela.aba": "aba", "tela.clica": "clica", "tela.arrasta": "arrasta", "tela.escolhe": "escolhe", "tela.escreve": "escreve",
          "tela.foto": "foto", "tela.tudo": "tudo", "bandeja.clica": "bandeja"}


NADA_A_REPROVAR = "nada a reprovar"
PRAZO_DO_SALVAR_S = 30


def o_que_faltou(prova: Iterable[str], lista: Iterable[Mapping[str, Any]]) -> list[str]:
    medidas = set()
    for p in lista:
        if p["classe"] not in (RESPONDEU, RECUSOU):
            continue
        pagina = p["pagina"].removesuffix(".html")
        if pagina == "bandeja":
            medidas |= {f"bandeja.{_nome_simples(x)}" for x in (*p["caminho"], p["texto"])}
        else:
            medidas |= {f"aba.{pagina}", *(f"tela.{pagina}.{g}" for g in p["disparou"])}
    return [f"o cenário promete {c} e a corrida não a mediu" for c in prova
            if c.split(".")[0] in ("aba", "bandeja", "tela") and c not in medidas]


def o_que_reprova(relato: Mapping[str, Any]) -> list[str]:
    if not relato:
        return []
    mal = [*relato["reprovam"], *relato["quebras"], *o_que_faltou(relato["prova"], relato["lista"]), *(f"{p}: {v}" for p, vs in relato["violacoes"].items() for v in vs)]
    return mal or [NADA_A_REPROVAR]


class Servida:
    def __init__(self, casa: CasaDoPiloto) -> None:
        self.casa, self.mao = casa, Explorador(casa, perigosos=True)
        self.bandeja = Bandeja(casa.fora)
        self.ultima: Peca | None = None
        self.relato: dict[str, Any] = {}

    def _achar(self, cruas: Sequence[dict[str, Any]], em: int | None, v: Mapping[str, Any]) -> dict[str, Any]:
        serve = [c for c in cruas if (em is None or c["dono"] in ("", f"p{em}"))
                 and v.get("peca", "") in c["id"] and v.get("gesto", c["gesto"]) == c["gesto"]
                 and v.get("texto", "").casefold() in c["texto"].casefold()]
        do_lugar = [c for c in serve if em is not None and c["dono"] == f"p{em}"] or serve
        if not do_lugar:
            raise LookupError(f"nenhuma peça em {self.casa.piloto.pagina} para {dict(v)} (lugar {em})")
        return do_lugar[0]

    def atender(self, pedido: Mapping[str, Any]) -> Volta:
        if "ler" in pedido:
            return (yield from self._ler(pedido["ler"], pedido.get("em")))
        valores, em = pedido.get("valores") or {}, pedido.get("em")
        que = GESTOS[pedido["faz"]]
        if que != "foto":
            self.ultima, self.relato = None, {}
        if que == "aba":
            alvo = str(valores["pagina"])
            pagina = next((p for p in as_paginas() if alvo in p), "")
            if not pagina:
                raise LookupError(f"a janela não tem a página «{alvo}»")
            yield from self.casa.abrir(pagina)
            yield ("js", MAOS)
            return {"pagina": pagina}
        if que == "bandeja":
            yield from self.bandeja.subir()
            alvos = [c for c in self.bandeja.itens() if _nome_simples(str(valores["item"])) in _nome_simples(" ".join(c))]
            if not alvos:
                raise LookupError(f"a bandeja não tem «{valores['item']}»")
            self.ultima = yield from self.bandeja.clicar(alvos[0], True)
            return self._saiu(self.ultima)
        yield ("js", MAOS)
        cruas = yield ("js", chamar("inventario"))
        if que == "foto":
            return {"foto": self.casa.fotografar(str(valores["nome"]), cruas)}
        crua = self._achar(cruas, em, valores)
        if valores.get("tipo_conferido", True) and que != "clica" and crua["tipo"] != que:
            raise LookupError(f"{crua['id']} é peça que se {crua['tipo']}, não que se {que}")
        peca = Peca(self.casa.piloto.pagina, crua["id"], crua["tipo"], crua["gesto"], crua["texto"], crua["dono"])
        yield from self.mao.agir(peca, crua, valores.get("valor"))
        self.ultima = peca
        return self._saiu(peca)

    def _saiu(self, peca: Peca) -> dict[str, Any]:
        if peca.classe == NAO_MEDIDO:
            raise LookupError(f"o gesto não saiu: {peca.id} {peca.porque}")
        return asdict(peca)

    def _ler(self, canal: str, em: int | None) -> Volta:
        yield ("js", MAOS)
        if canal == "tela.texto":
            lidos = yield ("js", chamar("textos"))
            return [[int(t["em"][1:]) if t["em"] else None, t["texto"]] for t in lidos
                    if not t.get("dica") and (em is None or t["em"] == f"p{em}")]
        if canal == "perfil.arquivo":
            return [[None, x] for x in o_perfil_em_linhas(self.casa.os_perfis(), "")]
        if canal == "tela.reprova":
            return [[None, x] for x in o_que_reprova(self.relato)]
        if canal == "tela.sem_medida":
            return [[None, self.relato["contas"].get(NAO_MEDIDO, 0)]] if self.relato else []
        if canal == "tela.pecas" and self.relato:
            return [[None, self.relato["pecas"] - self.relato["contas"].get(NAO_MEDIDO, 0)]]
        if canal == "tela.pecas":
            return [[None, len((yield ("js", chamar("inventario"))))]]
        if canal == "tela.invariantes":
            yield from self.casa.conferir(self.casa.piloto.pagina, "")
            return [[None, len(self.casa.violacoes[self.casa.piloto.pagina])]]
        if self.ultima is None:
            return []
        lugar = int(self.ultima.dono[1:]) if self.ultima.dono else None
        valores = {"tela.resposta": [self.ultima.classe], "tela.onde": self.ultima.onde, "tela.gesto": self.ultima.disparou}[canal]
        return [[lugar, v] for v in valores]


class Robo:
    def __init__(self, prefixo: str, saida: Path) -> None:
        self.prefixo, self.saida = prefixo, saida
        self.na_virtual = "virtme" in Path("/proc/cmdline").read_text(encoding="utf-8")
        lar = Path(os.environ["HOME"]).resolve()
        de_mentira: Path | None = None
        if "LAR_DE_MENTIRA" in os.environ:
            if lar != Path(os.environ["LAR_DE_MENTIRA"]).resolve():
                sys.exit("GUARDA: o HOME não é o lar de mentira")
            import importlib.util

            sys.argv[1:] = [prefixo, str(saida)]
            nota = importlib.util.spec_from_file_location("prova_da_bancada", RODAR.with_name("prova.py"))
            assert nota is not None and nota.loader is not None
            modulo = importlib.util.module_from_spec(nota)
            sys.modules[nota.name] = modulo
            nota.loader.exec_module(modulo)
            de_mentira = RODAR.parent / "bin"
        elif not self.na_virtual:
            sys.exit("GUARDA: sem lar de mentira, o robô da tela só roda dentro da máquina virtual")
        from hefesto_dualsense4unix.interface import gerar

        gerar.garantir()
        self.fora = Fora(lar, de_mentira)
        self.fora.vestir()
        self.casa = CasaDoPiloto(self.fora, prefixo)

    def correr(self, volta: Volta) -> Any:
        from gi.repository import GLib, Gtk

        fim: list[Any] = [None, None]

        def acabou(valor: Any, erro: BaseException | None) -> None:
            fim[:] = [valor, erro]
            Gtk.main_quit()

        laco = Laco(self.casa.perguntar, GLib.timeout_add, acabou)
        GLib.idle_add(lambda: laco.rodar(volta))
        Gtk.main()
        if fim[1] is not None:
            raise fim[1]
        return fim[0]

    def medir(self, paginas: Sequence[str], perigosos: bool, por_molde: int, bandeja: bool, salvar: bool) -> dict[str, Any]:
        if perigosos and not self.na_virtual:
            sys.exit(f"GUARDA: {SO_NA_VIRTUAL}")
        mao = Explorador(self.casa, perigosos=perigosos, por_molde=por_molde, dizer=lambda t: print(t, flush=True))
        quebras: list[str] = []
        salvou: dict[str, str] = {}
        for pagina in paginas:
            comeco = time.monotonic()
            try:
                if salvar:
                    mal = self.correr(self.casa.salvar_sem_escolher(pagina))
                    salvou[pagina] = "não tem Salvar" if mal is None else "igual" if not mal else "mudou"
                    self.casa.violacoes[f"{pagina} salvar"] = mal or []
                antes = len(mao.pecas)
                self.correr(mao.pagina(pagina))
                if len(mao.pecas) == antes:
                    quebras.append(f"{pagina}: nenhuma peça achada, e página sem peça não se mede")
            except Exception as erro:
                quebras.append(f"{pagina}: {type(erro).__name__}: {erro}")
            print(f"== {pagina}: {time.monotonic() - comeco:.0f} s", flush=True)
        if bandeja:
            try:
                mao.pecas += self.correr(Bandeja(self.fora).tudo(perigosos))
            except Exception as erro:
                quebras.append(f"bandeja: {type(erro).__name__}: {erro}")
        conta = resumo(mao.pecas)
        registrados = {nome for pagina, nome in self.casa.pacotes.GESTOS if pagina == "*" or pagina in paginas}
        relato = {**conta, "casa": "máquina virtual" if self.na_virtual else "dublê",
                  "por_pagina": {p: resumo([x for x in mao.pecas if x.pagina == p])["contas"] for p in [*paginas, "bandeja"]},
                  "gestos_nao_alcancados": sorted(registrados - set(conta["gestos"])),
                  "violacoes": {k: v for k, v in self.casa.violacoes.items() if v}, "salvar_sem_escolher": salvou,
                  "indecidiveis": self.casa.indecidiveis, "letreiros_medidos": self.casa.letreiros_medidos,
                  "prova": [],
                  "quebras": quebras, "sinais_barrados": self.fora.mortes,
                  "fotos": self.casa.fotos, "lista": [asdict(p) for p in mao.pecas]}
        self.saida.write_text(json.dumps(relato, ensure_ascii=False, indent=1), encoding="utf-8")
        for chave in ("casa", "pecas", "contas", "por_pagina", "reprovam", "violacoes", "nao_medidas", "salvar_sem_escolher", "quebras"):
            print(f"{chave}: {json.dumps(relato[chave], ensure_ascii=False)}", flush=True)
        return relato

    def servir(self, canal: str) -> int:
        servida = Servida(self.casa)
        self.correr(self.casa.abrir("01-jogar.html"))
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as porta:
            porta.bind(canal)
            porta.listen(1)
            porta.settimeout(120)
            fio: list[Any] = []
            espera = threading.Thread(target=lambda: fio.append(porta.accept()[0]), name="bancada-tela-porta", daemon=True)
            espera.start()
            self._girar_ate(lambda: bool(fio) or not espera.is_alive())
            if not fio:
                return 1
            linhas: list[str | None] = []
            leitor = fio[0].makefile("r", encoding="utf-8")

            def ouvir() -> None:
                for lida in leitor:
                    linhas.append(lida)
                linhas.append(None)

            threading.Thread(target=ouvir, name="bancada-tela-pedidos", daemon=True).start()
            while True:
                self._girar_ate(lambda: bool(linhas))
                linha = linhas.pop(0)
                if linha is None or "fim" in (pedido := json.loads(linha)):
                    return 0
                try:
                    if pedido.get("faz") == "tela.tudo":
                        servida.ultima, servida.relato = None, {}
                        servida.relato = {**self.medir(**o_que_medir(pedido.get("valores") or {})), "prova": pedido.get("prova") or []}
                        resposta: dict[str, Any] = {"ok": servida.relato["contas"]}
                    else:
                        resposta = {"ok": self.correr(servida.atender(pedido))}
                except Exception as erro:
                    resposta = {"erro": f"{type(erro).__name__}: {erro}"}
                fio[0].sendall((json.dumps(resposta, ensure_ascii=False) + "\n").encode())

    def _girar_ate(self, pronto: Callable[[], bool]) -> None:
        def volta() -> Volta:
            while not pronto():
                yield ("espera", 30)

        self.correr(volta())


def o_que_medir(v: Mapping[str, Any]) -> dict[str, Any]:
    pedidas = [p for p in str(v.get("paginas", "")).split(",") if p]
    return {"paginas": [p for p in as_paginas() if not pedidas or any(q in p for q in pedidas)],
            "perigosos": str(v.get("perigosos", "0")) == "1", "por_molde": int(v.get("por_molde", 0)),
            "bandeja": str(v.get("bandeja", "1")) == "1", "salvar": str(v.get("salvar", "1")) == "1"}


def a_mesa_em_fichas(mesa: Sequence[Aparelho]) -> str:
    fichas = []
    for a in mesa:
        meio = {"cabo": "usb", "radio": "bt"}[a.transporte]
        fichas.append(f"ext-{meio}" if a.modelo == "externo" else f"p{a.lugar}-{meio}")
    return ",".join([*fichas, "cores"]) if fichas else "vazia"


TETO_DA_JANELA_S = 300.0
PACIENCIA_S = (20.0, 10.0, 10.0)


class Janela:
    def __init__(self) -> None:
        self.processo: subprocess.Popen[bytes] | None = None
        self._pasta = ""
        self._linha: Any = None
        self._fio: socket.socket | None = None
        self.donos = 0
        self.cenario: Cenario | None = None

    def preparar(self, cenario: Cenario) -> None:
        self.donos, self.cenario = self.donos + 1, cenario

    def abrir(self, cenario: Cenario) -> None:
        self._pasta = tempfile.mkdtemp(prefix="bk-tela-", dir="/tmp")
        canal = f"{self._pasta}/canal"
        ambiente = {**os.environ, "BANCADA_TELA_CANAL": canal, "PYTHONPATH": f"{RAIZ / 'src'}:{os.environ.get('PYTHONPATH', '')}"}
        aqui = str(Path(__file__).resolve())
        if "virtme" in Path("/proc/cmdline").read_text(encoding="utf-8"):
            ambiente |= {"GDK_BACKEND": "x11", "LIBGL_ALWAYS_SOFTWARE": "1", "__EGL_VENDOR_LIBRARY_FILENAMES": EGL_DO_MESA}
            comando = ["xvfb-run", "-a", "-s", "-screen 0 1920x1080x24 -extension GLX", sys.executable, aqui,
                       f"{self._pasta}/foto", f"{self._pasta}/leitura.json"]
            comando = [*self._a_pessoa(ambiente), *comando]
        elif RODAR.exists():
            rotulo = Path(self._pasta).name[-6:]
            ambiente["HEFESTO_PY"] = sys.executable
            ambiente["HEFESTO_RAIZ_DO_SYS"] = f"{self._pasta}/tela/lar-{rotulo}/sys"
            comando = ["bash", str(RODAR), "--w", str(RAIZ), "--s", self._pasta, "--estado", a_mesa_em_fichas(cenario.mesa),
                       "--prova", aqui, rotulo]
        else:
            raise RuntimeError("não medido: a bancada de tela em lar de mentira não está nesta árvore")
        self.diario = Path(self._pasta) / "diario.log"
        with self.diario.open("wb") as diario:
            self.processo = subprocess.Popen(comando, env=ambiente, stdout=diario, stderr=subprocess.STDOUT,
                                             start_new_session=True)
        fim = time.monotonic() + TETO_DA_JANELA_S
        while time.monotonic() < fim and self.processo.poll() is None:
            self._fio = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                self._fio.connect(canal)
            except OSError:
                self._fio.close()
                time.sleep(0.2)
                continue
            self._linha = self._fio.makefile("r", encoding="utf-8")
            return
        rabo = self.diario.read_text(encoding="utf-8", errors="replace")[-600:]
        self.encerrar()
        raise RuntimeError(f"a janela não abriu: {rabo}")

    def _a_pessoa(self, ambiente: Mapping[str, str]) -> list[str]:
        if os.geteuid():
            return ["dbus-run-session", "--"]
        os.chown(self._pasta, NUMERO_DA_CASA, NUMERO_DA_CASA)
        corrida = f"/run/user/{NUMERO_DA_CASA}"
        leva = [f"{k}={v}" for k, v in ambiente.items() if k.startswith(("BANCADA_", "PYTHON", "LANG", "GDK_", "LIBGL_", "__EGL_"))]
        return ["runuser", "-u", QUEM_DA_CASA, "--", "env", f"HOME=/home/{QUEM_DA_CASA}", f"XDG_RUNTIME_DIR={corrida}",
                f"DBUS_SESSION_BUS_ADDRESS=unix:path={corrida}/bus", *leva]

    def pedir(self, pedido: Mapping[str, Any], teto_s: float = TETO_DA_JANELA_S) -> Any:
        if self.processo is None:
            assert self.cenario is not None
            self.abrir(self.cenario)
        assert self._fio is not None
        self._fio.settimeout(teto_s)
        self._fio.sendall((json.dumps(pedido, ensure_ascii=False) + "\n").encode())
        try:
            linha = self._linha.readline()
        except TimeoutError:
            self.encerrar()
            raise RuntimeError(f"a janela não respondeu em {teto_s:.0f} s") from None
        if not linha:
            raise RuntimeError("a janela caiu no meio do cenário")
        resposta = json.loads(linha)
        if "erro" in resposta:
            raise RuntimeError(resposta["erro"])
        return resposta["ok"]

    def fechar(self) -> None:
        self.donos -= 1
        if self.donos <= 0 and self.processo is not None:
            self.encerrar()

    def encerrar(self) -> None:
        assert self.processo is not None
        if self._linha is not None and self._fio is not None:
            with contextlib.suppress(OSError):
                self._fio.sendall(b'{"fim": true}\n')
            self._linha.close()
            self._fio.close()
        for espera, sinal in zip(PACIENCIA_S, (signal.SIGTERM, signal.SIGKILL, None), strict=True):
            try:
                self.processo.wait(espera)
                break
            except subprocess.TimeoutExpired:
                if sinal is not None:
                    os.killpg(self.processo.pid, sinal)
        if guardar := os.environ.get("BANCADA_SAIDA"):
            shutil.copytree(self._pasta, Path(guardar) / "tela", dirs_exist_ok=True, ignore=shutil.ignore_patterns("canal"))
        self.processo = self._linha = self._fio = None
        shutil.rmtree(self._pasta, ignore_errors=True)


JANELA = Janela()


class Tela:
    gestos = frozenset(GESTOS)

    def montar(self, cenario: Cenario) -> None:
        JANELA.preparar(cenario)

    def fazer(self, passo: Passo) -> None:
        inteira = passo.faz == "tela.tudo"
        prova = list(JANELA.cenario.prova) if JANELA.cenario else []
        JANELA.pedir({"faz": passo.faz, "em": passo.em, "valores": dict(passo.valores), "prova": prova}, passo.por_s if inteira and passo.por_s else TETO_DA_JANELA_S)
        if passo.por_s and not inteira:
            time.sleep(passo.por_s)

    def desmontar(self) -> None:
        JANELA.fechar()


class OlhosDaTela:
    canais = CANAIS

    def comecar(self, cenario: Cenario) -> None:
        JANELA.preparar(cenario)

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        lidas = JANELA.pedir({"ler": canal, "em": em})
        return [Leitura(canal, lugar, valor, max(desde, time.monotonic())) for lugar, valor in lidas]

    def parar(self) -> None:
        JANELA.fechar()


ESTIMULOS = (Tela,)
OBSERVADORES = (OlhosDaTela,)


def _fotos_de_duas_corridas(antes: Path, depois: Path) -> dict[str, Any]:
    a, b = ({n: f if Path(f).exists() else str(p.parent / Path(f).name) for n, f in json.loads(p.read_text(encoding="utf-8"))["fotos"].items()}
            for p in (antes, depois))
    fora: dict[str, Any] = {"so_antes": sorted({*a} - {*b}), "so_depois": sorted({*b} - {*a}), "mudaram": {}}
    for nome in sorted({*a} & {*b}):
        pecas = json.loads(Path(b[nome]).with_suffix(".json").read_text(encoding="utf-8"))
        lido = comparar_fotos(Path(a[nome]), Path(b[nome]), pecas)
        if not lido["igual"]:
            fora["mudaram"][nome] = {**lido, "antes": a[nome], "depois": b[nome]}
    return fora


def main(argv: Sequence[str]) -> int:
    if len(argv) == 3 and argv[0] == "comparar":
        dito = _fotos_de_duas_corridas(Path(argv[1]), Path(argv[2]))
        print(json.dumps(dito, ensure_ascii=False, indent=1))
        return 1 if dito["mudaram"] or dito["so_antes"] or dito["so_depois"] else 0
    if len(argv) != 2:
        print(f"uso: {Path(__file__).name} <prefixo das fotos> <relato.json> (por rodar.sh --prova, ou dentro da máquina virtual)\n"
              f"     {Path(__file__).name} comparar <relato de antes> <relato de depois>")
        return 2
    robo = Robo(argv[0], Path(argv[1]))
    if canal := os.environ.get("BANCADA_TELA_CANAL"):
        return robo.servir(canal)
    relato = robo.medir(**o_que_medir({k: os.environ[f"BANCADA_TELA_{k.upper()}"] for k in (
        "paginas", "perigosos", "por_molde", "bandeja", "salvar") if f"BANCADA_TELA_{k.upper()}" in os.environ}))
    return 1 if relato["reprovam"] or relato["violacoes"] or relato["quebras"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
