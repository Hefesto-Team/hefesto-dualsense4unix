"use strict";
var fs = require("fs");
var path = require("path");

var HTML = path.join(__dirname, "..", "..", "mockup", "mapa-das-portas.html");

var linhas = fs.readFileSync(HTML, "utf8").split("\n");
var ini = linhas.findIndex(function (l) { return l.trim() === "(function () {"; });
var fim = linhas.findIndex(function (l) { return l.indexOf('document.addEventListener("click"') !== -1; });
if (ini === -1 || fim === -1 || fim <= ini) {
  console.error("não achei os limites do motor dentro do mockup");
  process.exit(2);
}
var fonte = linhas.slice(ini, fim).join("\n");

var motor = fonte + "\n" + [
  "  global.__motor = {",
  "    set MAPA(v){ MAPA = v; },",
  "    get MAPA(){ return MAPA; },",
  "    set APARELHOS(v){ APARELHOS = v; },",
  "    get APARELHOS(){ return APARELHOS; },",
  "    set LEITURAS(v){ LEITURAS = v; },",
  "    get LEITURAS(){ return LEITURAS; },",
  "    set leituraAtual(v){ leituraAtual = v; },",
  "    set naMao(v){ naMao = v; },",
  "    set segurando(v){ segurando = v; },",
  "    set CONTROLES(v){ CONTROLES = v; },",
  "    get CONTROLES(){ return CONTROLES; },",
  "    set quantos(v){ quantos = v; },",
  "    set DECLARADO(v){ DECLARADO = v; },",
  "    set ALTURA(v){ ALTURA = v; },",
  "    get ALTURA(){ return ALTURA; },",
  "    VARIANTES: VARIANTES,",
  "    FACES: FACES,",
  "    alocacao: function(){ return alocacaoDerivada(); },",
  "    regiaoDoCaminho: function(c){ return regiaoDoCaminho(c); },",
  "    semEntrada: function(){ return semEntrada().map(function (x) {",
  "      return { id: x.ap.id, caminho: x.caminho, regiao: x.regiao }; }); },",
  "    candidatas: function(r){ return candidatas(r).map(function (p) { return p.n; }); },",
  "    planejar: function(op){ return planejar(op); },",
  "    receita: function(op){ return receita(op); },",
  "    julgar: function(n){ alocacao = alocacaoDerivada(); return julgar(porNum(n)); },",
  "    reexame: function(a, b){ return reexame(a, b).map(function (x) {",
  "      return { id: x.ap.id, antes: x.antes, agora: x.agora,",
  "               entradaAntes: x.entradaAntes, entradaAgora: x.entradaAgora }; }); },",
  "    consequencias: function(op){ return consequencias(op); },",
  "    qualidade: function(op){ return qualidade(op); },",
  "    planoDosControles: function(){ return planoDosControles(); },",
  "    todasPortas: function(){ return todasPortas().map(function (p) { return p.n; }); }",
  "  };",
  "})();",
].join("\n");

global.document = { getElementById: function () { return null; },
                    addEventListener: function () {}, querySelector: function () { return null; } };
eval(motor);
var m = global.__motor;

for (var f = m.FACES.length - 1; f >= 0; f--) {
  if (m.FACES[f].semLugar) m.FACES.splice(f, 1);
}

var copia = function (x) { return JSON.parse(JSON.stringify(x)); };
var APARELHOS_PADRAO = copia(m.APARELHOS);
var MAPA_PADRAO = copia(m.MAPA);
var LEITURAS_PADRAO = copia(m.LEITURAS);
var CONTROLES_PADRAO = copia(m.CONTROLES);
var ALTURA_PADRAO = m.ALTURA;

function reset() {
  m.APARELHOS = copia(APARELHOS_PADRAO);
  m.MAPA = copia(MAPA_PADRAO);
  m.LEITURAS = copia(LEITURAS_PADRAO);
  m.CONTROLES = copia(CONTROLES_PADRAO);
  m.leituraAtual = "agora";
  m.naMao = null;
  m.segurando = null;
  m.quantos = 4;
  m.DECLARADO = {};
  m.ALTURA = ALTURA_PADRAO;
}

var SEM_HUB_APARELHOS = [
  { id: "wifi",    tipo: "Wi-Fi",   nome: "Archer T3U",       cor: "#ff5555", classe: "wifi",    usb: 3, mA: 504 },
  { id: "teclado", tipo: "Teclado", nome: "Receptor 2,4 GHz", cor: "#ffb86c", classe: "teclado", usb: 2, mA: 100 },
  { id: "mouse",   tipo: "Mouse",   nome: "Receptor 2,4 GHz", cor: "#f1fa8c", classe: "mouse",   usb: 2, mA:  98 },
];
var SEM_HUB_LEITURA = { "teclado": "1-3", "mouse": "1-6", "wifi": "4-4" };

var out = {};

reset();
out["alocacao/agora"] = m.alocacao();
m.leituraAtual = "antes";
out["alocacao/antes"] = m.alocacao();

reset();
["3-1.2", "3-1.1.1", "4-1.1.2", "4-2", "1-3", "1-6", "1-4", "3-1", null]
  .forEach(function (c) { out["regiao/" + c] = m.regiaoDoCaminho(c); });

out["semEntrada/agora"] = m.semEntrada();
m.leituraAtual = "antes";
out["semEntrada/antes"] = m.semEntrada();

reset();
out["candidatas/pc"] = m.candidatas("pc");
out["candidatas/hub"] = m.candidatas("hub");
out["todasPortas"] = m.todasPortas();

m.VARIANTES.forEach(function (v) {
  reset();
  out["planejar/" + v.id] = m.planejar(v.op);
  out["receita/" + v.id] = m.receita(v.op);
  out["consequencias/" + v.id] = m.consequencias(v.op);
  out["qualidade/" + v.id] = m.qualidade(v.op);
});

reset();
out["receita/sem-bonus-parado"] = m.receita({ bonusParado: 0 });
out["planejar/sem-bonus-parado"] = m.planejar({ bonusParado: 0 });

m.VARIANTES.forEach(function (v) {
  reset();
  var plano = m.planejar(v.op).plano;
  var leitura = LEITURAS_PADRAO.agora.caminho;
  var novoMapa = {};
  Object.keys(plano).forEach(function (n) { novoMapa[n] = leitura[plano[n]]; });
  m.MAPA = novoMapa;
  out["ponto-fixo/" + v.id] = m.receita(v.op);
});

["1", "2", "3", "7", "9", "10", "13", "15", "15a"].forEach(function (n) {
  ["bt", "wifi", "teclado", "mouse", "webcam", null].forEach(function (mao) {
    reset();
    m.naMao = mao;
    out["julgar/" + n + "/" + mao] = m.julgar(n);
  });
});

reset();
m.segurando = "bt-c";
m.naMao = "bt";
["1", "2", "10", "15a"].forEach(function (n) { out["julgar-segurando/bt-c/" + n] = m.julgar(n); });

["15", "15a"].forEach(function (n) {
  ["bt", "wifi", "teclado", "mouse", "webcam", null].forEach(function (mao) {
    reset();
    var mapa = copia(MAPA_PADRAO);
    delete mapa["15a"];
    m.MAPA = mapa;
    m.naMao = mao;
    out["julgar-ponta-livre/" + n + "/" + mao] = m.julgar(n);
  });
});

var NOMES = { "9": { nome: "Atrás" }, "15a": { nome: "Ponta" }, "13": { nome: "Alto" }, "5": { nome: "Meio" } };
m.VARIANTES.forEach(function (v) {
  reset();
  m.DECLARADO = copia(NOMES);
  out["nomes/receita/" + v.id] = m.receita(v.op);
});
["1", "2", "10", "15a"].forEach(function (n) {
  ["bt", "teclado", "mouse"].forEach(function (mao) {
    reset();
    m.DECLARADO = copia(NOMES);
    m.naMao = mao;
    out["nomes/julgar/" + n + "/" + mao] = m.julgar(n);
  });
});
reset();
m.DECLARADO = copia(NOMES);
out["nomes/controles/padrao"] = m.planoDosControles();

reset();
out["reexame/antes-agora"] = m.reexame("antes", "agora");
out["reexame/agora-agora"] = m.reexame("agora", "agora");

reset();
out["controles/padrao"] = m.planoDosControles();
[1, 2, 3, 4].forEach(function (q) {
  reset();
  m.quantos = q;
  out["controles/quantos=" + q] = m.planoDosControles();
});
reset();
m.CONTROLES = CONTROLES_PADRAO.map(function (c) { return Object.assign({}, c, { mic: false }); });
out["controles/sem-mic"] = m.planoDosControles();
reset();
m.CONTROLES = CONTROLES_PADRAO.map(function (c) { return Object.assign({}, c, { onde: "bt-a" }); });
out["controles/todos-no-bt-a"] = m.planoDosControles();
reset();
m.CONTROLES = CONTROLES_PADRAO.map(function (c) { return Object.assign({}, c, { onde: "sumiu" }); });
out["controles/adaptador-sumiu"] = m.planoDosControles();

reset();
m.MAPA = {};
out["mapa-vazio/alocacao"] = m.alocacao();
out["mapa-vazio/planejar"] = m.planejar({});
out["mapa-vazio/receita"] = m.receita({});
out["mapa-vazio/candidatas-pc"] = m.candidatas("pc");
reset();
m.MAPA = { "99": "9-9" };
out["mapa-inexistente/alocacao"] = m.alocacao();
out["mapa-inexistente/receita"] = m.receita({});

reset();
m.APARELHOS = copia(SEM_HUB_APARELHOS);
m.LEITURAS = { agora: { rotulo: "02h36 — sem o hub", caminho: copia(SEM_HUB_LEITURA) },
               antes: { rotulo: "02h36 — sem o hub", caminho: copia(SEM_HUB_LEITURA) } };
out["sem-hub/alocacao"] = m.alocacao();
out["sem-hub/regiao-1-3"] = m.regiaoDoCaminho("1-3");
out["sem-hub/regiao-4-4"] = m.regiaoDoCaminho("4-4");
out["sem-hub/semEntrada"] = m.semEntrada();
out["sem-hub/planejar"] = m.planejar({});
out["sem-hub/receita"] = m.receita({});
out["sem-hub/consequencias"] = m.consequencias({});
out["sem-hub/controles"] = m.planoDosControles();

["acima", "abaixo", null].forEach(function (altura) {
  reset();
  m.ALTURA = altura;
  out["altura/" + altura + "/planejar"] = m.planejar({});
  out["altura/" + altura + "/receita"] = m.receita({});
  out["altura/" + altura + "/consequencias"] = m.consequencias({});
  ["3", "5", "11", "13"].forEach(function (n) {
    reset();
    m.ALTURA = altura;
    m.naMao = "bt";
    out["altura/" + altura + "/julgar/" + n] = m.julgar(n);
  });
});

var FACES_PADRAO = copia(m.FACES);

function restaurarFaces() {
  m.FACES.length = 0;
  copia(FACES_PADRAO).forEach(function (f) { m.FACES.push(f); });
}

function noHubSemSuperSpeed(como) {
  if (como === "wifi-usb2") {
    m.APARELHOS.filter(function (a) { return a.id === "wifi"; })[0].usb = 2;
    return;
  }
  if (como === "wifi-sem-usb") {
    delete m.APARELHOS.filter(function (a) { return a.id === "wifi"; })[0].usb;
    return;
  }
  m.FACES.forEach(function (f) {
    f.portas.forEach(function (p) {
      if (p.onde !== "hub") return;
      p.usb = 2;
      if (p.filho) p.filho.usb = 2;
    });
  });
}

["wifi-usb2", "hub-usb2", "wifi-sem-usb"].forEach(function (como) {
  ["agora", "antes"].forEach(function (leitura) {
    var prefixo = como + "/" + leitura;
    reset(); restaurarFaces(); noHubSemSuperSpeed(como);
    m.leituraAtual = leitura;
    out[prefixo + "/planejar"] = m.planejar({});
    out[prefixo + "/receita"] = m.receita({});
    out[prefixo + "/consequencias"] = m.consequencias({});
    ["3", "10", "11", "12", "13", "14"].forEach(function (n) {
      ["wifi", "bt", "mouse"].forEach(function (mao) {
        reset(); restaurarFaces(); noHubSemSuperSpeed(como);
        m.leituraAtual = leitura;
        m.naMao = mao;
        out[prefixo + "/julgar/" + n + "/" + mao] = m.julgar(n);
      });
    });
  });
});
reset(); restaurarFaces();

function serializar(_k, v) {
  if (v === Infinity) return "Infinity";
  if (v === -Infinity) return "-Infinity";
  return v;
}
process.stdout.write(JSON.stringify(out, serializar, 1) + "\n");
