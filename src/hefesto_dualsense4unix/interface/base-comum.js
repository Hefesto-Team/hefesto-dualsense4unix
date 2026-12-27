(() => {
  const LINGUAS = {"linguas-da-pagina": null};
  const ATRIBUTOS = LINGUAS.atributos || [];
  const FORA = 'script,style,textarea' + (LINGUAS.intacto ? ',' + LINGUAS.intacto : '');
  const COM_FRASE = ATRIBUTOS.map(nome => `[${nome}]`).join(',');
  const FICAM = (LINGUAS.ficam || []).slice().sort((a, b) => b.length - a.length)
    .map(p => new RegExp('(^|[^\\p{L}\\p{N}])' + p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(?![\\p{L}\\p{N}])', 'gu'));
  const pagina = location.pathname.split('/').pop();
  const textos = new WeakMap(), postos = new WeakMap();
  let codigo = null, frases = null, tabela = LINGUAS.plural || [], saidas = new Set(), origem = new Map(), vigia = null;
  const chave = s => s.replace(/[ \t\n\r\f]+/g, ' ').replace(/^ | $/g, '');
  const achar = k => {
    if (!frases) return undefined;
    const daPagina = frases[pagina + '\u0004' + k];
    return daPagina === undefined ? frases[k] : daPagina;
  };
  const eFrase = k => {
    for (const fica of FICAM) k = k.replace(fica, '$1 ');
    return (k.match(/\p{L}/gu) || []).length >= 2;
  };
  const traduzir = fonte => {
    const v = achar(chave(fonte));
    return typeof v === 'string' && v ? /^[ \t\n\r\f]*/.exec(fonte)[0] + v + /[ \t\n\r\f]*$/.exec(fonte)[0] : fonte;
  };
  const daOrigem = agora => {
    const k = chave(agora);
    return frases && achar(k) === undefined && origem.has(k) ? agora.replace(k, origem.get(k)) : agora;
  };
  const posto = (guardado, agora) => {
    const fonte = guardado && guardado.escrito === agora ? guardado.fonte : daOrigem(agora);
    return {fonte, escrito: traduzir(fonte)};
  };
  const noTexto = no => {
    if (!no.parentElement || no.parentElement.closest(FORA)) return;
    const agora = no.nodeValue, g = posto(textos.get(no), agora);
    textos.set(no, g);
    if (g.escrito !== agora) no.nodeValue = g.escrito;
  };
  const noAtributo = (el, nome) => {
    if (!el.hasAttribute(nome) || el.closest(FORA)) return;
    let daqui = postos.get(el);
    if (!daqui) postos.set(el, daqui = {});
    const agora = el.getAttribute(nome), g = daqui[nome] = posto(daqui[nome], agora);
    if (g.escrito !== agora) el.setAttribute(nome, g.escrito);
  };
  const varrer = raiz => {
    if (raiz.nodeType === 3) { noTexto(raiz); return; }
    if (raiz.nodeType !== 1) return;
    const anda = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT);
    for (let no = anda.nextNode(); no; no = anda.nextNode()) noTexto(no);
    if (COM_FRASE) for (const el of [raiz, ...raiz.querySelectorAll(COM_FRASE)]) for (const nome of ATRIBUTOS) noAtributo(el, nome);
  };
  const vigiar = () => {
    vigia = new MutationObserver(ms => {
      for (const m of ms) {
        if (m.type === 'characterData') noTexto(m.target);
        else if (m.type === 'attributes') noAtributo(m.target, m.attributeName);
        else m.addedNodes.forEach(varrer);
      }
    });
    vigia.observe(document.body, Object.assign({subtree: true, childList: true, characterData: true},
      ATRIBUTOS.length ? {attributes: true, attributeFilter: ATRIBUTOS} : {}));
  };
  const lingua = (novo, pacote) => {
    frases = (pacote && pacote.frases) || null;
    codigo = frases ? novo : null;
    tabela = (pacote && pacote.plural) || LINGUAS.plural || [];
    saidas = new Set();
    origem = new Map();
    for (const [k, v] of Object.entries(frases || {})) {
      for (const forma of [].concat(v)) saidas.add(chave(forma));
      if (typeof v === 'string') origem.set(chave(v), k.split('\u0004').pop());
    }
    if (frases && !vigia) vigiar();
    varrer(document.body);
    if (!frases && vigia) { vigia.disconnect(); vigia = null; }
    document.dispatchEvent(new CustomEvent('hefesto-lingua', {detail: codigo}));
  };
  const preencher = (molde, campos) => {
    const dito = campos ? molde.replace(/\{(\w+)\}/g, (tudo, nome) => nome in campos ? campos[nome] : tudo) : molde;
    if (frases && saidas.size < 50000) saidas.add(chave(String(dito)));
    return dito;
  };
  const t = (frase, campos) => {
    const v = achar(frase);
    return preencher(typeof v === 'string' && v ? v : frase, campos);
  };
  const tn = (um, varios, n, campos) => {
    const i = Math.abs(Math.trunc(n)) || 0, v = achar(um), formas = Array.isArray(v) ? v : [um, varios];
    return preencher(formas[Math.min(tabela[i < 200 ? i : 100 + i % 100] || 0, formas.length - 1)], Object.assign({n}, campos));
  };
  const semTraducao = () => {
    const faltam = new Set();
    const ver = g => { const k = g ? chave(g.fonte) : ''; if (k && eFrase(k) && achar(k) === undefined && !saidas.has(k)) faltam.add(k); };
    const anda = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let no = anda.nextNode(); no; no = anda.nextNode()) ver(textos.get(no));
    if (COM_FRASE) for (const el of document.body.querySelectorAll(COM_FRASE)) {
      const daqui = postos.get(el) || {};
      for (const nome in daqui) if (el.hasAttribute(nome)) ver(daqui[nome]);
    }
    return [...faltam];
  };
  window.hefesto = {t, tn, lingua, linguaEmUso: () => codigo, semTraducao};
})();
(() => {
  let dica = null, alvo = null;
  const descrever = (el, liga) => {
    const lista = (el.getAttribute('aria-describedby') || '').split(/\s+/).filter(t => t && t !== 'hef-dica');
    if (liga && el.getAttribute('data-hef-nome') !== 'dica') lista.push('hef-dica');
    if (lista.length) el.setAttribute('aria-describedby', lista.join(' ')); else el.removeAttribute('aria-describedby');
  };
  const mostrar = (el, onde = el) => {
    if (alvo && alvo !== el) descrever(alvo, false);
    if (!dica) { dica = document.createElement('div'); dica.id = 'hef-dica'; dica.className = 'da-base'; dica.setAttribute('role', 'tooltip'); }
    alvo = el; dica.textContent = el.dataset.dica;
    descrever(el, true);
    if (!dica.isConnected) document.body.append(dica);
    const r = onde.getBoundingClientRect(), d = dica.getBoundingClientRect();
    let x = r.left + r.width / 2 - d.width / 2, y = r.bottom + 8;
    if (y + d.height > innerHeight - 6) y = r.top - d.height - 8;
    dica.style.left = Math.max(6, Math.min(x, innerWidth - d.width - 6)) + 'px'; dica.style.top = y + 'px';
    dica.classList.add('visivel');
  };
  const esconder = () => { if (alvo) descrever(alvo, false); alvo = null; if (dica) dica.classList.remove('visivel'); };
  document.addEventListener('mousemove', e => {
    let el = e.target && e.target.nodeType === 1 ? e.target : null;
    for (let n = 0; el && n < 4; el = el.parentElement, n++) {
      if (getComputedStyle(el).textOverflow !== 'ellipsis') continue;
      const daRegra = el.hasAttribute('data-dica-do-corte');
      if (el.hasAttribute('data-dica') && !daRegra) return;
      const texto = (el.textContent || '').replace(/\s+/g, ' ').trim();
      if (texto && el.scrollWidth > el.clientWidth + 1) {
        el.setAttribute('data-dica', texto); el.setAttribute('data-dica-do-corte', '');
      } else if (daRegra) {
        el.removeAttribute('data-dica'); el.removeAttribute('data-dica-do-corte');
      }
      return;
    }
  }, true);
  const dizerOCanal = (faixa, n) => {
    const [mhz, passo, porCanal] = faixa.dataset.mhz.split(',').map(Number), c = Math.floor(n / porCanal);
    let trecho = faixa.children[n];
    while (!trecho.dataset.dicaDoCanal) trecho = trecho.previousElementSibling;
    faixa.dataset.canal = n;
    faixa.dataset.dica = hefesto.t(trecho.dataset.dicaDoCanal, {c, mhz: mhz + c * passo});
  };
  document.addEventListener('mouseover', e => {
    const canal = e.target.closest && e.target.closest('[data-mhz]>i'), faixa = canal && canal.parentElement;
    if (!faixa) return;
    dizerOCanal(faixa, Array.prototype.indexOf.call(faixa.children, canal));
    if (alvo === faixa) mostrar(faixa, canal);
  }, true);
  document.addEventListener('focusin', e => {
    if (e.target.matches('[data-mhz]')) dizerOCanal(e.target, +e.target.dataset.canal || 0);
  }, true);
  document.addEventListener('keydown', e => {
    const anda = {ArrowLeft: -1, ArrowRight: 1}[e.key], faixa = e.target;
    if (!anda || !faixa.matches || !faixa.matches('[data-mhz]')) return;
    e.preventDefault();
    const n = Math.max(0, Math.min(faixa.children.length - 1, (+faixa.dataset.canal || 0) + anda));
    dizerOCanal(faixa, n);
    if (window.__hefDica) window.__hefDica.focar(faixa, faixa.children[n]); else mostrar(faixa, faixa.children[n]);
  });
  for (const [ev, f] of [['mouseover', 'in'], ['focusin', 'in'], ['mouseout', 'out'], ['focusout', 'out']])
    document.addEventListener(ev, e => {
      if (window.__hefDica || (f === 'in' && window.__hefFocoDoCodigo === e.target)) return;
      const el = e.target.closest && e.target.closest('[data-dica]');
      if (f === 'in' && el && el.dataset.dica && el !== alvo) mostrar(el);
      if (f === 'out' && el && !el.contains(e.relatedTarget)) esconder();
    });
  const sincronizar = b => {
    const on = b.getAttribute('aria-pressed') === 'true';
    const pedido = on ? 'personalizado' : 'automatico';
    if (b.dataset.modo !== pedido) b.dataset.modo = pedido;
    if (b.dataset.governa)
      document.querySelectorAll(b.dataset.governa).forEach(el => el.classList.toggle('governado-pelo-jogo', on));
  };
  const sincronizarTodos = () => document.querySelectorAll('.modo-auto').forEach(sincronizar);
  sincronizarTodos();
  new MutationObserver(ms => {
    if (ms.some(m => m.type === 'childList' || (m.target.matches && m.target.matches('.modo-auto')))) sincronizarTodos();
  }).observe(document.body, {subtree: true, childList: true, attributes: true, attributeFilter: ['aria-pressed']});
  document.addEventListener('click', e => {
    const b = e.target.closest && e.target.closest('button.modo-auto');
    if (b) setTimeout(() => b.setAttribute('aria-pressed', b.getAttribute('aria-pressed') === 'true' ? 'false' : 'true'), 0);
  });
  const fechar = () => {
    document.querySelectorAll('.menu-hefesto.vivo').forEach(m => m.remove());
    document.querySelectorAll('[aria-haspopup="menu"][aria-expanded]').forEach(b => b.removeAttribute('aria-expanded'));
    if (alvo && !alvo.isConnected) esconder();
  };
  document.addEventListener('contextmenu', e => {
    e.preventDefault(); fechar();
    const m = document.createElement('div'); m.className = 'menu-hefesto vivo'; m.setAttribute('role', 'menu');
    const sel = String(getSelection()).trim() !== '';
    const servico = (document.querySelector('[data-campo="servico"]') || {dataset: {}}).dataset.servico;
    const ligar = servico === 'parado' || servico === 'pausado';
    const item = ligar
      ? '<button type="button" role="menuitem" data-gesto="menu-desligar" data-dica="O Hefesto volta a cuidar dos controles">Ligar</button>'
      : '<button type="button" role="menuitem" data-gesto="menu-desligar" data-menu="desligar" data-dica="O Hefesto sai da frente e o jogo lê o controle direto">Desligar</button>';
    m.innerHTML = `<button type="button" role="menuitem" data-menu="copiar" ${sel ? '' : 'disabled'}>Copiar</button><hr>
      <button type="button" role="menuitem" data-gesto="menu-atualizar">Atualizar</button>
      ${item}
      <button type="button" role="menuitem" data-gesto="menu-reiniciar">Reiniciar</button>
      <button type="button" role="menuitem" data-gesto="menu-reconectar" data-dica="Desliga e liga de novo todos os controles">Reconectar controles</button><hr>
      <button type="button" role="menuitem" data-gesto="menu-fechar">Fechar</button>`;
    document.body.append(m);
    const r = m.getBoundingClientRect();
    m.style.left = Math.min(e.clientX, innerWidth - r.width - 6) + 'px';
    m.style.top = Math.min(e.clientY, innerHeight - r.height - 6) + 'px';
  });
  document.addEventListener('click', e => {
    const b = e.target.closest && e.target.closest('.menu-hefesto button');
    if (!b) { fechar(); return; }
    if (b.disabled) return;
    if (b.dataset.menu === 'copiar') document.execCommand('copy');
    if (b.dataset.menu === 'desligar') {
      if (!('confirma' in b.dataset)) { setTimeout(() => { b.dataset.confirma = ''; b.textContent = hefesto.t('Confirma?'); }, 0); return; }
    }
    setTimeout(fechar, 0);
  });
  document.addEventListener('click', e => {
    const b = e.target.closest && e.target.closest('.r-exportar[aria-haspopup="menu"]');
    if (!b) return;
    const m = document.createElement('div'); m.className = 'menu-hefesto vivo'; m.id = 'menu-exportar';
    m.setAttribute('role', 'menu'); m.setAttribute('aria-label', 'Exportar o perfil'); m.style.minWidth = '250px';
    m.innerHTML = '<button type="button" role="menuitem" data-gesto="exportar" data-v="meu" data-dica="O arquivo inteiro, como está aqui">Para outro computador meu</button>'
      + '<button type="button" role="menuitem" data-gesto="exportar" data-v="compartilhar" data-dica="Sai sem a identidade dos seus controles; os ajustes seguem o número do jogador">Para compartilhar</button>';
    document.body.append(m);
    const r = b.getBoundingClientRect();
    m.style.right = (innerWidth - r.right) + 'px'; m.style.bottom = (innerHeight - r.top + 8) + 'px';
    b.setAttribute('aria-expanded', 'true');
  });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') fechar(); });
})();
(() => {
  const NATIVO = 'a[href],button,input:not([type=hidden]),select,textarea,summary,[contenteditable=""],[contenteditable="true"]';
  const GESTO = '[data-gesto],[data-hef-gesto]';
  const SEM_PARADA = 'option,optgroup,html,body,:has(> iframe)';
  const aparece = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
  const jaTemParada = el => el.hasAttribute('tabindex') || el.matches(NATIVO)
    || Array.from(el.querySelectorAll(NATIVO)).some(d => !d.disabled && aparece(d));
  const PEDE_PARADA = GESTO + ',[data-dica]';
  const dentroDoBotao = el => !el.matches(GESTO) && !!el.parentElement && !!el.parentElement.closest('button,a[href],[data-gesto][tabindex],[data-hef-gesto][tabindex]');
  const nossas = new WeakSet();
  const marcar = raiz => {
    if (nossas.has(raiz) && !raiz.matches(PEDE_PARADA)) { nossas.delete(raiz); raiz.removeAttribute('tabindex'); }
    const todos = raiz.matches && raiz.matches(PEDE_PARADA) ? [raiz] : [];
    raiz.querySelectorAll && todos.push(...raiz.querySelectorAll(PEDE_PARADA));
    for (const el of todos) if (!el.matches(SEM_PARADA) && !jaTemParada(el) && !dentroDoBotao(el)) { el.setAttribute('tabindex', '0'); nossas.add(el); }
  };
  marcar(document.body);
  new MutationObserver(ms => {
    for (const m of ms) {
      if (m.type === 'attributes') marcar(m.target);
      else for (const n of m.addedNodes) if (n.nodeType === 1) marcar(n);
    }
  }).observe(document.body, {subtree: true, childList: true, attributes: true, attributeFilter: ['data-dica']});
  document.addEventListener('keydown', e => {
    if ((e.key !== 'Enter' && e.key !== ' ') || e.defaultPrevented || e.repeat) return;
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const el = e.target;
    if (!el || !el.matches || !el.matches(GESTO) || el.matches(NATIVO)) return;
    e.preventDefault();
    el.click();
  });
  const caixaDe = tela => tela.querySelector('.tn-cx') || tela.firstElementChild;
  const prepararTelas = () => document.querySelectorAll('.tela-nova').forEach(tela => {
    const caixa = caixaDe(tela);
    if (!caixa) return;
    if (!caixa.hasAttribute('role')) caixa.setAttribute('role', 'dialog');
    if (!caixa.hasAttribute('aria-modal')) caixa.setAttribute('aria-modal', 'true');
    const tit = tela.querySelector('.tn-tit');
    if (tit && !caixa.hasAttribute('aria-label') && !caixa.hasAttribute('aria-labelledby'))
      caixa.setAttribute('aria-label', tit.textContent.replace(/\s+/g, ' ').trim());
  });
  prepararTelas();
  const PARADAS = 'a[href],button:not([disabled]),input:not([type=hidden]):not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';
  const paradasDe = caixa => Array.from(caixa.querySelectorAll(PARADAS)).filter(aparece);
  const aberta = () => { const t = document.querySelector('.tela-nova:target'); return t && aparece(t) ? t : null; };
  let quemAbriu = null, ultimo = null, estavaAberta = false;
  document.addEventListener('focusin', e => { if (!e.target.closest || !e.target.closest('.tela-nova')) ultimo = e.target; });
  document.addEventListener('click', e => {
    const a = e.target.closest && e.target.closest('a[href^="#"]');
    if (a && !a.closest('.tela-nova')) ultimo = a;
  }, true);
  const focarSemDica = window.__hefFocarSemDica = el => {
    window.__hefFocoDoCodigo = el;
    try { el.focus(); } finally { window.__hefFocoDoCodigo = null; }
  };
  const aoMudar = () => {
    const tela = aberta();
    if (tela && !estavaAberta) {
      quemAbriu = ultimo;
      const caixa = caixaDe(tela);
      const alvo = caixa && (caixa.querySelector('[autofocus]') || paradasDe(caixa)[0]);
      if (alvo) focarSemDica(alvo);
      else if (caixa) { caixa.setAttribute('tabindex', '-1'); focarSemDica(caixa); }
    } else if (!tela && estavaAberta && quemAbriu && quemAbriu.isConnected) {
      focarSemDica(quemAbriu); quemAbriu = null;
    }
    estavaAberta = !!tela;
  };
  addEventListener('hashchange', aoMudar);
  new MutationObserver(aoMudar).observe(document.body, {subtree: true, attributes: true, attributeFilter: ['data-hef-real']});
  addEventListener('DOMContentLoaded', aoMudar);
  addEventListener('load', aoMudar);
  aoMudar();
  document.addEventListener('keydown', e => {
    const tela = aberta();
    if (!tela || e.defaultPrevented) return;
    if (e.key === 'Escape') {
      e.preventDefault();
      const x = tela.querySelector('a.tn-x,.fechar,[data-fechar]');
      if (x) x.click(); else location.hash = '';
    } else if (e.key === 'Tab') {
      const caixa = caixaDe(tela), lista = caixa ? paradasDe(caixa) : [];
      if (!lista.length) { e.preventDefault(); return; }
      const dentro = caixa.contains(document.activeElement);
      const fim = e.shiftKey ? lista[0] : lista[lista.length - 1];
      if (!dentro || document.activeElement === fim) { e.preventDefault(); (e.shiftKey ? lista[lista.length - 1] : lista[0]).focus(); }
    }
  });
})();
(() => {
  const NATIVO = 'a[href],button,input:not([type=hidden]),select,textarea,summary';
  const GESTO = '[data-gesto],[data-hef-gesto]';
  const DONO_DO_PAPEL = 'tr,li,output,template,option,optgroup';
  const COM_NOME = GESTO + ',[data-dica],[data-hef-nome]';
  const REGIAO_VIVA = '.ressalva';
  const texto = el => (el.textContent || '').replace(/\s+/g, ' ').trim();
  const LEGIVEL = /[\p{L}\p{N}+−]/u;
  const ajustar = (el, nome, valor) => {
    if (valor === null) { if (el.hasAttribute(nome)) el.removeAttribute(nome); }
    else if (el.getAttribute(nome) !== valor) el.setAttribute(nome, valor);
  };
  const rotuloDoLugar = el => {
    for (let a = el.parentElement, n = 0; a && n < 3; a = a.parentElement, n++) {
      const r = a.querySelector(':scope > [class$="-rot"], :scope > .rot');
      if (r && texto(r)) return texto(r);
    }
    return '';
  };
  const semNome = el => !(el.hasAttribute('aria-label') || el.hasAttribute('aria-labelledby')
    || el.getAttribute('placeholder') || LEGIVEL.test(texto(el)) || (el.labels && el.labels.length));
  const nomear = el => {
    if (el.hasAttribute('data-hef-nome')) { el.removeAttribute('aria-label'); el.removeAttribute('data-hef-nome'); }
    if (!semNome(el)) return;
    const th = el.closest('th'), dica = el.getAttribute('data-dica');
    const [de, nome] = dica ? ['dica', dica]
      : th && texto(th) ? ['coluna', hefesto.t('Ordenar por {coluna}', {coluna: texto(th)})]
      : ['lugar', rotuloDoLugar(el)];
    if (!nome) return;
    el.setAttribute('aria-label', nome);
    el.setAttribute('data-hef-nome', de);
  };
  const alvoDoRotulo = el => {
    const a = el.matches('label[for]') ? document.getElementById(el.getAttribute('for')) : null;
    return a && (a.type === 'radio' || a.type === 'checkbox') ? a : null;
  };
  const proprioRotulo = el => el.matches('label') && (el.hasAttribute('for') || el.querySelector('input,select,textarea'));
  const dar_o_papel = el => {
    if (el.hasAttribute('role') || el.matches(NATIVO + ',' + DONO_DO_PAPEL)) return;
    const a = alvoDoRotulo(el);
    if (a) el.setAttribute('role', a.type);
    else if (!proprioRotulo(el)) el.setAttribute('role', el.classList.contains('nj-tog') ? 'switch' : 'button');
  };
  const marcado = (el, a) => {
    const pilotado = document.querySelector('.hef-pos.on');
    return el.classList.contains('hef-pos') && pilotado ? el.classList.contains('on') : a.checked;
  };
  const LUZES = ['ligado', 'on', 'marcada'];
  const acendem = new WeakSet();
  const estado = el => {
    const papel = el.getAttribute('role'), a = alvoDoRotulo(el);
    if (a && (papel === 'radio' || papel === 'checkbox')) ajustar(el, 'aria-checked', String(marcado(el, a)));
    else if (papel === 'switch') {
      if (LUZES.some(c => el.classList.contains(c))) { acendem.add(el); ajustar(el, 'aria-checked', 'true'); }
      else if (acendem.has(el) || !el.hasAttribute('aria-checked')) ajustar(el, 'aria-checked', 'false');
    }
    else if (papel === 'button' && !el.matches(NATIVO) && el.matches('.degrau,.chip'))
      ajustar(el, 'aria-pressed', String(el.classList.contains('on')));
    else if (el.matches('tr,li')) ajustar(el, 'aria-current', el.classList.contains('ativo') ? 'true' : null);
  };
  const preparar = el => {
    if (el.matches(REGIAO_VIVA) && !el.hasAttribute('role')) el.setAttribute('role', 'status');
    if (!el.matches(COM_NOME) || el.matches('template')) return;
    nomear(el);
    if (!el.matches(GESTO)) {
      if (el.dataset.hefNome && el.tabIndex >= 0 && !el.matches('[role],' + NATIVO)) el.setAttribute('role', 'img');
      return;
    }
    dar_o_papel(el);
    estado(el);
  };
  const varrer = raiz => {
    if (raiz.nodeType !== 1) return;
    preparar(raiz);
    raiz.querySelectorAll(COM_NOME + ',' + REGIAO_VIVA).forEach(preparar);
  };
  varrer(document.body);
  new MutationObserver(ms => {
    for (const m of ms) {
      if (m.type === 'childList') m.addedNodes.forEach(varrer);
      else if (m.target.matches && m.target.matches(COM_NOME)) {
        if (m.attributeName === 'data-dica') preparar(m.target); else if (m.target.matches(GESTO)) estado(m.target);
      }
    }
  }).observe(document.body, {subtree: true, childList: true, attributes: true, attributeFilter: ['class', 'data-dica']});
  document.addEventListener('change', e => {
    if (e.target.matches && e.target.matches('input[type=radio],input[type=checkbox]'))
      document.querySelectorAll('label[role=radio],label[role=checkbox]').forEach(estado);
  });
  document.addEventListener('hefesto-lingua', () => document.querySelectorAll('[data-hef-nome]').forEach(nomear));
})();
(() => {
  const MINIMO = 2.2;
  const GLIFO = 'svg.ds[style*="color"]';
  const cor4 = c => {
    const m = /rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?/.exec(c || '') || /color\(srgb ([\d.]+) ([\d.]+) ([\d.]+)(?: \/ ([\d.]+))?/.exec(c || '');
    if (!m) return null;
    const k = m[0][0] === 'c' ? 255 : 1, a = m[4] === undefined ? 1 : +m[4];
    return a > 0 ? [+m[1] * k, +m[2] * k, +m[3] * k, a] : null;
  };
  const rgb = c => { const x = cor4(c); return x && x.slice(0, 3); };
  const hexa = v => { const h = /^#([\da-f]{3}|[\da-f]{6})$/i.exec((v || '').trim()); if (!h) return rgb(v); const x = h[1].length === 3 ? h[1].replace(/./g, '$&$&') : h[1]; return [0, 2, 4].map(i => parseInt(x.slice(i, i + 2), 16)); };
  const igual = (a, b) => !!a && !!b && a.every((v, i) => Math.abs(v - b[i]) <= 1);
  const luz = c => c.map(v => (v /= 255) <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)).reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
  const razao = (a, b) => { const x = luz(a), y = luz(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const fundo = el => {
    const camadas = [];
    for (let e = el.parentElement; e; e = e.parentElement) { const c = cor4(getComputedStyle(e).backgroundColor); if (c) { camadas.unshift(c); if (c[3] >= 1) break; } }
    return camadas.reduce((b, c) => b.map((v, i) => c[i] * c[3] + v * (1 - c[3])), [255, 255, 255]);
  };
  const contornar = el => {
    const cor = rgb(getComputedStyle(el).color), traco = el.querySelector(':scope > use:not(.contorno)');
    if (!cor || !traco) return;
    const fraco = razao(cor, fundo(el)) < MINIMO, feito = el.querySelector(':scope > use.contorno');
    if (fraco && !feito) { const c = traco.cloneNode(); c.setAttribute('class', 'contorno'); el.insertBefore(c, traco); }
    else if (!fraco && feito) feito.remove();
    el.toggleAttribute('data-contorno', fraco);
  };
  const LADOS = [['Top', 't'], ['Right', 'r'], ['Bottom', 'b'], ['Left', 'l']];
  const marcar = (el, lados) => { if (lados) { if (el.getAttribute('data-contorno') !== lados) el.setAttribute('data-contorno', lados); } else if (el.hasAttribute('data-contorno')) el.removeAttribute('data-contorno'); };
  const sublinhar = (el, s) => {
    const a = s.getPropertyValue('--dono').trim() && getComputedStyle(el, '::before');
    const fraca = !!a && [a.backgroundColor, ...(a.backgroundImage.match(/rgba?\([^)]*\)|color\([^)]*\)/g) || [])]
      .some(c => { const x = rgb(c); return !!x && razao(x, fundo(el)) < MINIMO; });
    if (fraca !== el.hasAttribute('data-contorno-da-linha')) el.toggleAttribute('data-contorno-da-linha', fraca);
  };
  const bordear = el => {
    const s = getComputedStyle(el), p = hexa(s.getPropertyValue('--plastico'));
    sublinhar(el, s);
    if (!p || igual(p, hexa(s.getPropertyValue('--border-forte'))) || razao(p, fundo(el)) >= MINIMO) return marcar(el, '');
    const lados = LADOS.filter(([n]) => parseFloat(s[`border${n}Width`]) > 0 && s[`border${n}Style`] !== 'none' && igual(rgb(s[`border${n}Color`]), p)).map(l => l[1]);
    const letra = !lados.length && !el.childElementCount && el.textContent.trim() && igual(rgb(s.color), p);
    marcar(el, lados.length ? lados.join(' ') : letra ? 'letra' : '');
  };
  const ELEMENTOS = '*:not(svg *, svg, script, style)';
  const raizes = new Set();
  let marcado = false, glifos = false, tudo = false;
  const varrer = () => {
    marcado = false;
    if (glifos || tudo) document.querySelectorAll(GLIFO).forEach(contornar);
    const lista = tudo ? [document.body] : [...raizes].filter(r => r.isConnected && !r.closest('svg, script, style'));
    glifos = tudo = false;
    raizes.clear();
    lista.forEach(r => { bordear(r); r.querySelectorAll(ELEMENTOS).forEach(bordear); });
  };
  const inteiro = () => { tudo = true; varrer(); };
  window.__hefContorno = inteiro;
  const pedir = () => { if (!marcado) { marcado = true; setTimeout(varrer, 120); } };
  inteiro();
  addEventListener('load', inteiro);
  const traz = n => n.nodeType === 1 && (n.matches(GLIFO) || !!n.querySelector(GLIFO));
  const ler = m => {
    if (m.target.nodeName === 'STYLE') tudo = true;
    else if (m.type === 'childList') m.addedNodes.forEach(n => { if (n.nodeType !== 1) return; glifos = glifos || traz(n); raizes.add(n); });
    else if (m.target.matches(GLIFO)) glifos = true;
    else raizes.add(m.target);
  };
  new MutationObserver(ms => { ms.forEach(ler); if (tudo || glifos || raizes.size) pedir(); })
    .observe(document.documentElement, {subtree: true, childList: true, attributes: true, attributeFilter: ['style', 'class']});
})();
