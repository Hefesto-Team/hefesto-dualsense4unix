SCRIPT = r"""<script>
(() => {
  const nav = document.querySelector('.nav2');
  const ps = nav.querySelector('.ps2');
  const PS = [['tocar', nav.querySelector('select[data-campo="acao-ps"]'), ps.querySelector('.t'), 620],
    ['segurar', nav.querySelector('select[data-campo="faz-ps_segurado"]'), ps.querySelector('.s b'), 720]];
  const VOLTA = ['hef-em-voo', 'hef-deu-certo', 'hef-recusou'];
  const feito = lista => lista.options[lista.selectedIndex];
  let l2 = null;
  const novo = (tag, classe, papel, texto) => {
    const e = document.createElement(tag);
    e.className = classe;
    if (tag === 'button') e.type = 'button';
    if (papel) e.setAttribute('role', papel);
    if (texto) e.textContent = texto;
    return e;
  };
  const poe = (e, texto) => { if (e.textContent !== texto) e.textContent = texto; };
  const pintaOPs = () => {
    PS.forEach(([, lista, campo], q) => {
      const o = feito(lista), texto = o ? o.textContent.trim() : '';
      poe(campo, texto);
      if (!l2) return;
      const sec = l2.children[q];
      poe(sec.querySelector('.cab b'), texto);
      sec.querySelectorAll('.op').forEach((b, i) => {
        const da = lista.options[i];
        b.setAttribute('aria-selected', String(!!o && b.value === o.value));
        if (da && da.value === b.value) poe(b, da.textContent.trim());
      });
    });
    const corta = [...ps.children].filter(e => e.scrollWidth > e.clientWidth + 1)
      .map(e => (e.querySelector('b') || e).textContent);
    if (corta.length) ps.dataset.dica = corta.join(', '); else delete ps.dataset.dica;
  };
  const fechaOPs = comFoco => {
    if (!l2) return;
    l2.remove();
    l2 = null;
    ps.setAttribute('aria-expanded', 'false');
    if (comFoco) ps.focus();
  };
  const marcadaDe = sec => sec.querySelector('.op[aria-selected="true"]');
  const abreASecao = q => {
    [...l2.children].forEach((sec, i) => {
      sec.classList.toggle('ab', i === q);
      sec.firstChild.setAttribute('aria-expanded', String(i === q));
      sec.firstChild.setAttribute('aria-disabled', String(i === q));
    });
    l2.style.maxHeight = Math.min(innerHeight - 16, PS[q][3]) + 'px';
    const r = ps.getBoundingClientRect(), a = l2.getBoundingClientRect();
    l2.style.left = Math.max(8, Math.min(r.left, innerWidth - a.width - 8)) + 'px';
    l2.style.top = Math.max(8, Math.min(r.bottom + 3, innerHeight - a.height - 8)) + 'px';
    const rol = l2.children[q].lastChild, marcada = marcadaDe(rol);
    if (marcada) rol.scrollTop = marcada.offsetTop - rol.offsetTop - rol.clientHeight / 2;
  };
  const opcoesDoPs = (nome, lista) => {
    const rol = novo('div', 'rol', 'listbox');
    rol.setAttribute('aria-label', nome);
    [...lista.children].forEach(g => {
      let onde = rol;
      if (g.tagName === 'OPTGROUP') {
        onde = novo('div', '', 'group');
        onde.setAttribute('aria-label', g.label);
        onde.append(novo('div', 'gr', 'presentation', g.label));
        rol.append(onde);
      }
      (g.tagName === 'OPTGROUP' ? [...g.children] : [g]).forEach(o => {
        const b = novo('button', 'op', 'option', o.textContent.trim());
        b.value = o.value;
        b.tabIndex = -1;
        b.addEventListener('click', () => {
          if (b.value === lista.value && b.value !== 'script') return;
          lista.value = b.value;
          lista.dispatchEvent(new Event('change', {bubbles: true}));
          pintaOPs();
        });
        onde.append(b);
      });
    });
    return rol;
  };
  const abreOPs = () => {
    l2 = novo('div', 'l2', 'dialog');
    l2.setAttribute('aria-label', 'PS');
    l2.style.minWidth = ps.getBoundingClientRect().width + 'px';
    const nomes = [hefesto.t('Tocar'), hefesto.t('Segurar')];
    PS.forEach(([id, lista], q) => {
      const nome = nomes[q], sec = novo('div', 'sec'), cab = novo('button', 'cab', '', nome + ' '), seta = novo('span', 'set', '', '▾');
      cab.id = 'ps2-' + id;
      seta.setAttribute('aria-hidden', 'true');
      cab.append(document.createElement('b'), seta);
      cab.addEventListener('click', () => { abreASecao(q); cab.focus({preventScroll: true}); });
      sec.append(cab, opcoesDoPs(nome, lista));
      l2.append(sec);
    });
    l2.addEventListener('keydown', teclaDoPs);
    l2.addEventListener('focusout', e => { if (l2 && e.relatedTarget && !l2.contains(e.relatedTarget)) fechaOPs(); });
    document.body.append(l2);
    ps.setAttribute('aria-expanded', 'true');
    pintaOPs();
    abreASecao(0);
    (marcadaDe(l2.firstChild) || l2.querySelector('.cab')).focus({preventScroll: true});
    requestAnimationFrame(() => { if (l2) l2.classList.add('on'); });
  };
  const semAcento = t => t.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
  const teclaDoPs = e => {
    const paradas = [...l2.querySelectorAll('.cab,.sec.ab .op')], aqui = paradas.indexOf(document.activeElement);
    const anda = {ArrowDown: aqui + 1, ArrowUp: aqui - 1, Home: 0, End: paradas.length - 1}[e.key];
    let alvo = null;
    if (e.key === 'Tab') { fechaOPs(true); return; }
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); fechaOPs(true); return; }
    if (anda !== undefined) alvo = paradas[Math.max(0, Math.min(paradas.length - 1, anda))];
    else if (/^[\p{L}\p{N}]$/u.test(e.key) && !e.ctrlKey && !e.altKey && !e.metaKey)
      alvo = [...paradas.slice(aqui + 1), ...paradas.slice(0, aqui + 1)]
        .find(b => b.matches('.op') && semAcento(b.textContent).startsWith(semAcento(e.key)));
    else return;
    e.preventDefault();
    if (alvo) alvo.focus();
  };
  ps.addEventListener('click', () => { if (l2) fechaOPs(true); else abreOPs(); });
  ps.addEventListener('keydown', e => {
    if (l2 || (e.key !== 'ArrowDown' && e.key !== 'ArrowUp')) return;
    e.preventDefault();
    abreOPs();
  });
  document.addEventListener('mousedown', e => { if (l2 && !e.target.closest('.l2,.ps2')) fechaOPs(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') fechaOPs(true); });
  addEventListener('resize', () => { fechaOPs(); pintaOPs(); });
  document.addEventListener('change', pintaOPs);
  const voltaDoPs = new MutationObserver(() => VOLTA.forEach(c =>
    ps.classList.toggle(c, PS.some(([, lista]) => lista.classList.contains(c)))));
  PS.forEach(([, lista]) => voltaDoPs.observe(lista, {attributes: true, attributeFilter: ['class']}));
  document.fonts.ready.then(pintaOPs);
  window.addEventListener('load', () => { pintaOPs(); setInterval(pintaOPs, 500); });
})();
</script>"""

CSS = """
.ps-linha { display:flex;align-items:center;gap:12px }
.ps-linha > span:last-child { display:flex;flex:1;min-width:0 }
.ps-linha .gls { flex:none;margin-top:-4px }
.nav2 .tab.bt2 .ps2 { display:flex;flex-direction:column;justify-content:center;flex:1;min-width:0;height:auto;min-height:32px;padding-block:2px;line-height:1.16;text-align:left;transition:border-color .15s,opacity .15s }
.ps2 span { display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis }
.ps2 i { display:inline-block;font-style:normal;color:var(--purple);margin-right:.5em }
.ps2 b { font-weight:inherit }
.ps2[aria-expanded="true"] { border-color:var(--purple) }
.l2 { position:fixed;z-index:90;display:flex;flex-direction:column;background:var(--elevated);border:1px solid var(--border-forte);border-radius:7px;box-shadow:0 12px 30px rgba(0,0,0,.5);font-size:var(--letra-1);color:var(--fg);opacity:0;transition:opacity .15s;overflow:hidden }
.l2.on { opacity:1 }
.l2 .sec { display:flex;flex-direction:column;min-height:0;flex:none }
.l2 .sec.ab { flex:0 1 auto }
.l2 .sec + .sec { border-top:1px solid var(--border-forte) }
.l2 .rol { display:none;overflow-y:auto;min-height:0;padding:4px 0;scrollbar-width:thin;scrollbar-color:var(--border-forte) transparent }
.l2 .sec.ab .rol { display:block }
.l2 button { width:100%;border:0;background:none;color:inherit;font-family:inherit;font-size:inherit;text-align:left;cursor:pointer }
.l2 .gr,.l2 .op { min-height:1.86em!important;display:flex;align-items:center;white-space:nowrap;padding:0 .9em 0 1.9em }
.l2 .gr { padding-left:.9em;color:var(--texto-suave);font-weight:600 }
.l2 .op { gap:1.2em }
.l2 .op:hover { background:rgba(189,147,249,.1) }
.l2 .op[aria-selected="true"] { background:rgba(189,147,249,.22) }
.l2 .op[aria-selected="true"]::after { content:'✓';margin-left:auto;color:var(--purple) }
.l2 .cab { flex:none;min-height:2.3em!important;display:flex;align-items:center;gap:.6em;padding:0 .9em;background:var(--panel);font-weight:600;color:var(--purple);white-space:nowrap }
.l2 .cab b { font-weight:400;color:var(--fg) }
.l2 .cab .set { margin-left:auto;color:var(--texto-suave);transition:transform .15s }
.l2 .cab[aria-expanded="true"] .set { transform:rotate(180deg) }
.l2 button:focus-visible { outline:2px solid var(--cyan,#8be9fd);outline-offset:-2px }
"""
