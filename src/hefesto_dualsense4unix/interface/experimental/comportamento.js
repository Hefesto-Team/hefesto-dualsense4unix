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
  function oMenuNoLugar(m){
    if (getComputedStyle(m).position !== 'fixed') return;
    var c = (m.closest('.ext') || m.parentElement).getBoundingClientRect();
    var mais = m.parentElement.querySelector('.ext-mais');
    var direita = mais ? mais.getBoundingClientRect().right : c.right;
    var w = m.offsetWidth, h = m.offsetHeight;
    var x = Math.max(8, Math.min(direita - w, innerWidth - w - 8));
    var y = c.bottom + 4;
    if (y + h > innerHeight - 8) y = Math.max(8, c.top - 4 - h);
    m.style.left = Math.round(x) + 'px';
    m.style.top = Math.round(y) + 'px';
  }
  document.querySelectorAll('.ext-lista').forEach(function(lista){
    new MutationObserver(function(){ oMenuAVista(lista); }).observe(lista,
      {childList:true, subtree:true, attributes:true, attributeFilter:['class']});
  });
  function osMenusNoLugar(){
    document.querySelectorAll('.ext-lista .ext-pop.aberto').forEach(oMenuNoLugar);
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
