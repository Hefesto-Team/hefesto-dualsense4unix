(function(){
  var alvo = document.body.dataset.abre;
  if (alvo && location.href.indexOf('#') < 0) location.replace('#' + alvo);
  function fmt(v, casas){ return casas ? v.toFixed(casas).replace('.', ',') : String(Math.round(v)); }
  document.addEventListener('click', function(e){
    var b = e.target.closest('.seg button');
    if (b){ b.parentElement.querySelectorAll('button').forEach(function(x){ x.classList.toggle('on', x === b); });
            var v = b.dataset.valor, cx = b.closest('.tn-cx');
            if (v && cx){
              cx.querySelectorAll('input[type=hidden][data-escolha]').forEach(function(h){ h.value = v; });
              cx.querySelectorAll('[data-por-escolha]').forEach(function(el){
                var s = el.dataset[v]; if (s === undefined) return;
                if (el.tagName === 'INPUT') el.placeholder = s; else el.textContent = s; });
            }
            b.dispatchEvent(new CustomEvent('escolha', {bubbles:true})); }
    var t = e.target.closest('.nj-tog[data-on]');
    if (t){ t.classList.toggle('ligado'); t.querySelector('.txt').textContent = t.classList.contains('ligado') ? t.dataset.on : t.dataset.off; }
    var p = e.target.closest('.bignum .passo');
    if (p){ var bn = p.closest('.bignum'), el = bn.querySelector('b'); var txt = el.textContent.trim();
            var casas = (txt.split(',')[1] || '').length; var v = parseFloat(txt.replace(',', '.'));
            var d = parseFloat(bn.dataset.passo || '1') * (p.textContent.trim() === '+' ? 1 : -1);
            v = Math.min(parseFloat(bn.dataset.max || '100'), Math.max(parseFloat(bn.dataset.min || '0'), v + d));
            el.textContent = fmt(v, casas); }
    var o = e.target.closest('.ja-op');
    if (o){ o.parentElement.querySelectorAll('.ja-op').forEach(function(x){ x.classList.toggle('on', x === o); }); }
    var c = e.target.closest('.ja-chips .chip, .ac-chips .chip');
    if (c){ c.classList.toggle('on'); }
  });
  function oMenuAVista(lista){
    var m = lista.querySelector('.ext-pop.aberto');
    if (!m) return;
    var c = m.closest('.ext') || m.parentElement;
    var a = c.getBoundingClientRect(), b = lista.getBoundingClientRect();
    if (a.bottom > b.bottom) lista.scrollTop += Math.ceil(a.bottom - b.bottom);
    else if (a.top < b.top) lista.scrollTop -= Math.ceil(b.top - a.top);
    oMenuNoLugar(m);
  }
  function oMaisDo(m){ return m.parentElement ? m.parentElement.querySelector('.ext-mais') : null; }
  function naVista(v, tam, limite){ return Math.max(8, Math.min(v, limite - tam - 8)); }
  function oMenuNoLugar(m){
    if (getComputedStyle(m).position !== 'fixed') return;
    var cartao = m.closest('.ext');
    var c = (cartao || m.parentElement).getBoundingClientRect();
    var mais = oMaisDo(m);
    var b = mais ? mais.getBoundingClientRect() : c;
    m.style.maxHeight = Math.max(0, innerHeight - 16) + 'px';
    var w = m.offsetWidth, h = m.offsetHeight, x, y;
    if (!cartao){ x = naVista(b.left - 6 - w, w, innerWidth); y = naVista(c.top + 6, h, innerHeight); }
    else if (c.bottom + 4 + h <= innerHeight - 8){ x = naVista(b.right - w, w, innerWidth); y = c.bottom + 4; }
    else if (c.top - 4 - h >= 8){ x = naVista(b.right - w, w, innerWidth); y = c.top - 4 - h; }
    else {
      y = naVista(c.top, h, innerHeight);
      x = b.left - 6 - w;
      if (x < 8) x = Math.min(b.right + 6, innerWidth - w - 8);
    }
    m.style.left = Math.round(x) + 'px';
    m.style.top = Math.round(y) + 'px';
  }
  function oMenuAberto(){ return document.querySelector('.ext-pop.aberto'); }
  function fecharOMenu(m){
    var canal = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.hefesto;
    var mais = oMaisDo(m), fecha = m.dataset.fecha;
    if (canal && fecha && mais && mais.dataset.gesto){
      var o = {gesto: mais.dataset.gesto, v: fecha, pagina: location.pathname.split('/').pop()};
      if (m.dataset.onde) o.onde = m.dataset.onde;
      canal.postMessage(JSON.stringify(o));
    } else m.classList.remove('aberto');
    var f = document.activeElement;
    if (f && f !== document.body && m.parentElement && m.parentElement.contains(f)) f.blur();
  }
  document.addEventListener('click', function(e){
    var m = oMenuAberto();
    if (!m || !e.target || !e.target.closest) return;
    var mais = oMaisDo(m);
    if (m.contains(e.target) || (mais && mais.contains(e.target))) return;
    fecharOMenu(m);
  }, true);
  addEventListener('keydown', function(e){
    if (e.key !== 'Escape' || e.defaultPrevented) return;
    var m = oMenuAberto(), tela = document.querySelector('.tela-nova:target');
    if (!m || (tela && tela.getClientRects().length && !tela.contains(m))) return;
    e.preventDefault();
    fecharOMenu(m);
  }, true);
  document.querySelectorAll('.ext-lista, #lanc-janela').forEach(function(lista){
    new MutationObserver(function(){ oMenuAVista(lista); }).observe(lista,
      {childList:true, subtree:true, attributes:true, attributeFilter:['class']});
  });
  function osMenusNoLugar(){
    document.querySelectorAll('.ext-lista .ext-pop.aberto, #lanc-janela .ext-pop.aberto').forEach(oMenuNoLugar);
  }
  document.addEventListener('scroll', osMenusNoLugar, true);
  addEventListener('resize', osMenusNoLugar);
  var livres = {};
  function oLivre(v){ return livres[v] || (livres[v] = {trecho: [], ultimo: [], laco: null}); }
  function aBarra(v){
    var l = document.querySelectorAll('.mj-trilho input[type=range]');
    for (var i = 0; i < l.length; i++) if (l[i].dataset.v === v) return l[i];
    return null;
  }
  function mostrar(r, valor){
    r.value = String(valor);
    r.parentNode.style.setProperty('--v', r.value);
    if (r.nextElementSibling) r.nextElementSibling.textContent = r.value;
  }
  function pararOLaco(e){ if (e.laco){ clearInterval(e.laco); e.laco = null; } }
  function oModo(r){
    var f = r.closest('.mj-faixa'), b = f && f.querySelector('.mj-modos button.on');
    return b ? b.dataset.modo : '';
  }
  function aoSoltar(v, modo){
    var e = oLivre(v), r = aBarra(v);
    pararOLaco(e);
    if (!r || !modo) return;
    if (modo === 'soltar'){ mostrar(r, 0); return; }
    var t = e.ultimo, n = t.length;
    if (modo !== 'repetir' || n < 2 || t[n - 1][0] - t[0][0] < 100) return;
    var inicio = t[0][0], periodo = t[n - 1][0] - inicio, desde = performance.now();
    e.laco = setInterval(function(){
      var b = aBarra(v);
      if (!b){ pararOLaco(e); return; }
      var x = inicio + (performance.now() - desde) % periodo, valor = t[0][1];
      for (var i = 0; i < n && t[i][0] <= x; i++) valor = t[i][1];
      mostrar(b, valor);
    }, 50);
  }
  function aBarraDo(ev){ return ev.target.closest ? ev.target.closest('.mj-trilho input[type=range]') : null; }
  document.addEventListener('input', function(ev){
    var r = aBarraDo(ev);
    if (!r) return;
    var e = oLivre(r.dataset.v);
    if (e.laco){ pararOLaco(e); e.trecho = []; }
    e.trecho.push([performance.now(), Number(r.value)]);
  });
  document.addEventListener('change', function(ev){
    var r = aBarraDo(ev);
    if (!r) return;
    var e = oLivre(r.dataset.v);
    e.trecho.push([performance.now(), Number(r.value)]);
    e.ultimo = e.trecho;
    e.trecho = [];
    aoSoltar(r.dataset.v, oModo(r));
  });
  var busca = {chave: '', texto: ''};
  function semAcento(t){ return String(t).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim(); }
  function aChaveDaBusca(caixa){
    var t = caixa.querySelector('.tn-tit');
    return t ? t.textContent : '';
  }
  function filtrarOsJogos(caixa){
    var campo = caixa.querySelector('.cj-busca');
    if (!campo) return;
    var q = semAcento(campo.value);
    caixa.querySelectorAll('.cj-lista li').forEach(function(li){
      var n = li.querySelector('.cj-nome');
      var casa = !q || semAcento(n ? n.textContent : li.textContent).indexOf(q) >= 0;
      var quer = casa ? '' : 'none';
      if (li.style.display !== quer) li.style.display = quer;
    });
  }
  function aBuscaNoLugar(caixa){
    var campo = caixa.querySelector('.cj-busca');
    if (!campo) return;
    var chave = aChaveDaBusca(caixa);
    if (busca.chave !== chave) busca = {chave: chave, texto: ''};
    if (campo.value !== busca.texto && campo !== document.activeElement) campo.value = busca.texto;
    filtrarOsJogos(caixa);
  }
  document.addEventListener('input', function(ev){
    var c = ev.target.closest ? ev.target.closest('.cj-busca') : null;
    if (!c) return;
    var caixa = c.closest('#lanc-escolha') || c.closest('.tn-cx') || document;
    busca = {chave: aChaveDaBusca(caixa), texto: c.value};
    filtrarOsJogos(caixa);
  });
  document.querySelectorAll('#lanc-escolha').forEach(function(caixa){
    new MutationObserver(function(){ aBuscaNoLugar(caixa); }).observe(caixa, {childList:true, subtree:true});
  });
  addEventListener('hashchange', function(){
    if (location.hash !== '#escolher-jogo') busca = {chave: '', texto: ''};
  });
  var abertas = {};
  function asEscolhasNoLugar(){
    var vistas = {};
    document.querySelectorAll('.cx-com-escolhas[data-cx]').forEach(function(c){
      var k = c.dataset.cx, a = !!abertas[k];
      vistas[k] = true;
      if (c.classList.contains('aberta') !== a) c.classList.toggle('aberta', a);
      var b = c.querySelector('.cx-escolhido');
      if (b && b.getAttribute('aria-expanded') !== String(a)) b.setAttribute('aria-expanded', String(a));
    });
    Object.keys(abertas).forEach(function(k){ if (!vistas[k]) delete abertas[k]; });
  }
  document.addEventListener('click', function(ev){
    if (!ev.target.closest) return;
    var b = ev.target.closest('.cx-escolhido');
    var e = !b && ev.target.closest('.cx-com-escolhas .cx-escolha');
    var c = (b || e) && (b || e).closest('.cx-com-escolhas[data-cx]');
    if (!c) return;
    abertas[c.dataset.cx] = !!b && !abertas[c.dataset.cx];
    asEscolhasNoLugar();
  });
  document.querySelectorAll('#mod-janela').forEach(function(j){
    new MutationObserver(asEscolhasNoLugar).observe(j, {childList:true, subtree:true});
  });
  document.addEventListener('click', function(ev){
    var b = ev.target.closest('.mj-modos button[data-modo]');
    var r = b && b.closest('.mj-faixa') && b.closest('.mj-faixa').querySelector('.mj-trilho input[type=range]');
    if (r) aoSoltar(r.dataset.v, b.dataset.modo);
  });
  document.addEventListener('keydown', function(ev){
    var campo = document.querySelector('#mod-janela [data-espera="tecla"]');
    if (!campo) return;
    ev.preventDefault();
    if (ev.repeat || !ev.code) return;
    campo.dataset.tecla = ev.code;
    campo.dispatchEvent(new Event('change', {bubbles: true}));
  }, true);
  var contasDoAlvo = {};
  function contaDoAlvo(v){ return contasDoAlvo[v] || (contasDoAlvo[v] = {n: 0, t: [], pontos: []}); }
  function pintarOAlvo(){
    document.querySelectorAll('#mod-janela .mj-ao-vivo').forEach(function(faixa){
      var alvo = faixa.querySelector('.mj-av-alvo');
      if (!alvo) return;
      var c = contaDoAlvo(alvo.dataset.v);
      var agora = performance.now();
      var porSegundo = c.t.filter(function(t){ return agora - t <= 1000; }).length;
      var topo = Math.max(parseFloat(faixa.dataset.topo) || 1, Math.max.apply(null, c.pontos.concat([0])));
      var conta = faixa.querySelector('.mj-av-conta');
      if (conta.textContent !== String(c.n)) conta.textContent = String(c.n);
      var dito = porSegundo + ' /s';
      var saida = faixa.querySelector('.mj-av-agora');
      if (saida.textContent !== dito) saida.textContent = dito;
      var passo = 100 / 39;
      var pontos = c.pontos.map(function(v, i){
        return (i * passo).toFixed(2) + ',' + (32 - 30 * v / topo).toFixed(2);
      }).join(' ');
      var curva = faixa.querySelector('.mj-av-curva');
      if (curva.getAttribute('points') !== pontos) curva.setAttribute('points', pontos);
      var y = (32 - 30 * (parseFloat(faixa.dataset.teto) || 0) / topo).toFixed(2);
      var linha = faixa.querySelector('.mj-av-linha-teto');
      if (linha.getAttribute('y1') !== y) { linha.setAttribute('y1', y); linha.setAttribute('y2', y); }
    });
  }
  document.addEventListener('click', function(ev){
    var alvo = ev.target.closest && ev.target.closest('#mod-janela .mj-av-alvo');
    if (alvo) { var c = contaDoAlvo(alvo.dataset.v); c.n += 1; c.t.push(performance.now()); pintarOAlvo(); return; }
    var zerar = ev.target.closest && ev.target.closest('#mod-janela .mj-av-zerar');
    if (zerar) { contasDoAlvo[zerar.dataset.v] = {n: 0, t: [], pontos: []}; pintarOAlvo(); }
  }, true);
  setInterval(function(){
    var faixas = document.querySelectorAll('#mod-janela .mj-ao-vivo:not(.parada) .mj-av-alvo');
    var agora = performance.now();
    faixas.forEach(function(alvo){
      var c = contaDoAlvo(alvo.dataset.v);
      c.t = c.t.filter(function(t){ return agora - t <= 1000; });
      c.pontos.push(c.t.length);
      if (c.pontos.length > 40) c.pontos.shift();
    });
    if (document.querySelector('#mod-janela .mj-ao-vivo')) pintarOAlvo();
  }, 250);
  new MutationObserver(function(){
    if (document.querySelector('#mod-janela .mj-ao-vivo')) pintarOAlvo();
  }).observe(document.documentElement, {childList: true, subtree: true});
  function aVitrineNoLugar(){
    var lista = document.getElementById('vitrine-lista');
    var vazia = !lista.firstElementChild;
    document.querySelectorAll('.vit-abre').forEach(function(b){ b.hidden = vazia; });
    if (vazia && location.hash === '#vitrine') location.hash = '';
  }
  if (document.getElementById('vitrine-lista')) {
    aVitrineNoLugar();
    new MutationObserver(aVitrineNoLugar).observe(document.getElementById('vitrine-lista'), {childList:true});
  }
})();
(function(){
  var arrasto = null;
  function campo(c, p){ return c.querySelector('.mj-cv-in[data-papel="' + p + '"]'); }
  function numero(i){
    var v = Number(i.value), n = Number(i.dataset.degraus || 0), u = i.dataset.unidade || '';
    if (n > 0){
      var lo = Number(i.min), hi = Number(i.max), f = Math.min(1, Math.max(0, (v - lo) / (hi - lo)));
      var k = f <= 0 ? (lo > 0 ? 1 : 0) : Math.min(n, Math.max(1, Math.ceil(Number((f * n).toFixed(6)))));
      return k + '/' + n;
    }
    return String(Number(i.value)) + (u ? ' ' + u : '');
  }
  function por(i, v){
    var lo = Number(i.min), hi = Number(i.max), st = Number(i.step) || 1;
    v = Math.min(hi, Math.max(lo, lo + Math.round((v - lo) / st) * st));
    i.value = String(Number(v.toFixed(6)));
  }
  function lugar(el, x, y){ el.style.left = x + '%'; el.style.top = y + '%'; }
  function pintar(c){
    var ini = campo(c, 'inicio'), teto = campo(c, 'teto'), x = campo(c, 'x');
    if (!ini || !teto || !x) return;
    var topo = Number(teto.max), tempo = c.dataset.eixo === 'tempo';
    var y = function(v){ return Math.round((100 - Math.min(1, Math.max(0, Number(v) / topo)) * 100) * 100) / 100; };
    var x0 = tempo ? 0 : Math.round(Number(x.min) / Number(x.max) * 10000) / 100;
    var x1 = Math.round(Math.min(1, Number(x.value) / Number(x.max)) * 10000) / 100;
    var pts = x0 + ',' + y(ini.value) + ' ' + x1 + ',' + y(teto.value) + ' 100,' + y(teto.value);
    c.querySelector('.mj-cv-linha').setAttribute('points', pts);
    c.querySelector('.mj-cv-area').setAttribute('points', x0 + ',100 ' + pts + ' 100,100');
    c.querySelectorAll('[data-papel="inicio"]:not(input)').forEach(function(e){ lugar(e, x0, y(ini.value)); });
    c.querySelectorAll('[data-papel="teto"]:not(input)').forEach(function(e){ lugar(e, x1, y(teto.value)); });
    c.querySelector('.mj-cv-num[data-papel="inicio"]').textContent = numero(ini);
    c.querySelector('.mj-cv-num[data-papel="teto"]').textContent = numero(teto) + ' · ' + numero(x);
    var agora = c.querySelector('.mj-cv-agora');
    if (agora) agora.hidden = true;
  }
  function apagarOsRitmos(c){
    var sec = c.closest('.mj-curva-sec');
    if (sec) sec.querySelectorAll('.mj-chips button.on').forEach(function(b){
      b.classList.remove('on'); b.setAttribute('aria-pressed', 'false');
    });
  }
  document.addEventListener('pointerdown', function(e){
    var p = e.target.closest && e.target.closest('#mod-janela .mj-pega');
    if (!p) return;
    var c = p.closest('.mj-curva');
    e.preventDefault();
    if (p.setPointerCapture) { try { p.setPointerCapture(e.pointerId); } catch (_) {} }
    var antes = {};
    c.querySelectorAll('.mj-cv-in').forEach(function(i){ antes[i.dataset.papel] = i.value; });
    arrasto = {pega: p, curva: c, antes: antes};
  });
  document.addEventListener('pointermove', function(e){
    if (!arrasto) return;
    var c = arrasto.curva, caixa = c.querySelector('.mj-cv-plot').getBoundingClientRect();
    var fx = (e.clientX - caixa.left) / caixa.width, fy = 1 - (e.clientY - caixa.top) / caixa.height;
    var ini = campo(c, 'inicio'), teto = campo(c, 'teto'), x = campo(c, 'x');
    var topo = Number(teto.max);
    if (arrasto.pega.dataset.papel === 'inicio'){
      por(ini, fy * topo);
      if (Number(ini.value) > Number(teto.value)) por(teto, Number(ini.value));
    } else {
      por(teto, fy * topo);
      por(x, fx * Number(x.max));
      if (Number(teto.value) < Number(ini.value)) por(ini, Number(teto.value));
    }
    apagarOsRitmos(c);
    pintar(c);
  });
  document.addEventListener('pointerup', function(){
    if (!arrasto) return;
    var feito = arrasto;
    arrasto = null;
    ['inicio', 'teto', 'x'].forEach(function(p){
      var i = campo(feito.curva, p);
      if (i && i.value !== feito.antes[p]) i.dispatchEvent(new Event('change', {bubbles: true}));
    });
  });
  ['focusin', 'focusout'].forEach(function(tipo){
    document.addEventListener(tipo, function(e){
      var i = e.target.closest && e.target.closest('#mod-janela .mj-cv-in');
      var p = i && i.closest('.mj-curva').querySelector('.mj-pega[data-papel="'
        + (i.dataset.papel === 'inicio' ? 'inicio' : 'teto') + '"]');
      if (p) p.classList.toggle('foco', tipo === 'focusin');
    });
  });
  document.addEventListener('input', function(e){
    var i = e.target.closest && e.target.closest('#mod-janela .mj-cv-in');
    if (!i) return;
    apagarOsRitmos(i.closest('.mj-curva'));
    pintar(i.closest('.mj-curva'));
  });
})();
