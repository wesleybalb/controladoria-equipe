// Visão da equipe da controladoria. Só lê: quem decide o que cada conta vê é o
// banco (RLS); esta página só usa a chave publicável e o token de quem entrou.
"use strict";

// A página não pode rodar dentro de outra (clickjacking): o GitHub Pages não deixa mandar o
// cabeçalho frame-ancestors, então a checagem é aqui.
if (window.top !== window.self) {
  document.documentElement.textContent = "";
  throw new Error("página dentro de outra: bloqueada");
}

const CFG = window.CONTROLADORIA;
const SESSAO_MAXIMA_MS = 8 * 60 * 60 * 1000;  // RV9: a sessão expira em 8 horas
const LEITURA_PARADA_MIN = 60;                 // sem leitura há mais de 1 hora, aviso
const CHAVE_ENTRADA = "controladoria-entrou-em";
const CHAVE_LEMBRADO = "controladoria-lembrado";        // este computador foi lembrado
const CHAVE_LEMBRAR_PEDIDO = "controladoria-lembrar";   // pedido feito antes da entrada
const FAIXAS = {no_prazo: "no prazo", atencao: "atenção", atrasada: "atrasada"};
const ENCERRAMENTO = {saiu_da_fila: "saiu da fila", fora_do_monitoramento: "fora do monitoramento"};

const db = window.supabase.createClient(CFG.supabaseUrl, CFG.chavePublicavel, {
  auth: {flowType: "pkce", persistSession: true, autoRefreshToken: true, detectSessionInUrl: true},
});

const $ = (id) => document.getElementById(id);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[c]);
const num = (n) => Number(n || 0).toLocaleString("pt-BR");
const horas = (h) => `${Number(h || 0).toLocaleString("pt-BR", {maximumFractionDigits: 1})} h`;
const dataHora = (iso) => iso ? new Date(iso).toLocaleString("pt-BR", {dateStyle: "short", timeStyle: "short"}) : "—";
const diaBR = (dia) => dia.split("-").reverse().slice(0, 2).join("/");
let pessoas = [];
let aberta = null;
let prefixoFluig = "";  // vem do banco depois da entrada; não fica no código público

function mostrar(tela) {
  for (const t of ["tela-entrar", "tela-negado", "tela-dados"]) $(t).hidden = t !== tela;
  $("sair").hidden = tela === "tela-entrar";
}

function linkFluig(numero) {
  const n = String(numero ?? "");
  if (!/^\d+$/.test(n) || !prefixoFluig.startsWith("https://")) return esc(n);
  return `<a href="${esc(prefixoFluig + n)}" target="_blank" rel="noopener noreferrer">${esc(n)}</a>`;
}

async function ler(consulta) {
  const {data, error} = await consulta;
  if (error) throw error;
  return data || [];
}

// ---------------------------------------------------------------- entrada (RV1, RV8, RV9)
function guardarPedidoDeLembrar() {
  if ($("lembrar").checked) localStorage.setItem(CHAVE_LEMBRAR_PEDIDO, "1");
  else localStorage.removeItem(CHAVE_LEMBRAR_PEDIDO);
}

// Resumo do navegador para a lista de computadores do painel (sem nada que identifique a pessoa).
function navegadorResumo() {
  const ua = navigator.userAgent;
  const nav = /Edg\//.test(ua) ? "Edge" : /Firefox\//.test(ua) ? "Firefox"
    : /Chrome\//.test(ua) ? "Chrome" : /Safari\//.test(ua) ? "Safari" : "navegador";
  const so = /Windows/.test(ua) ? "Windows" : /iPhone|iPad/.test(ua) ? "iPhone ou iPad"
    : /Android/.test(ua) ? "Android" : /Mac OS X/.test(ua) ? "Mac" : /Linux/.test(ua) ? "Linux" : "outro sistema";
  return `${nav} no ${so}`;
}

async function entrarMicrosoft() {
  guardarPedidoDeLembrar();
  const {error} = await db.auth.signInWithOAuth({
    provider: "azure",
    options: {scopes: "openid email profile", redirectTo: location.origin + location.pathname},
  });
  if (error) $("entrar-msg").textContent = `Não foi possível entrar: ${error.message}`;
}

async function pedirCodigo(evento) {
  evento.preventDefault();
  guardarPedidoDeLembrar();
  const email = $("email").value.trim();
  await db.auth.signInWithOtp({email, options: {shouldCreateUser: false}});
  // Mesma resposta para e-mail liberado ou não: a página não pode revelar quem tem acesso.
  $("entrar-msg").textContent = "Se este e-mail tiver acesso liberado, o código chega em instantes.";
  $("entrar-codigo").hidden = false;
}

async function confirmarCodigo(evento) {
  evento.preventDefault();
  guardarPedidoDeLembrar();
  const {error} = await db.auth.verifyOtp({email: $("email").value.trim(), token: $("codigo").value.trim(), type: "email"});
  if (error) $("entrar-msg").textContent = "Código inválido ou vencido.";
  else iniciar();
}

async function sair() {
  localStorage.removeItem(CHAVE_ENTRADA);
  localStorage.removeItem(CHAVE_LEMBRADO);
  localStorage.removeItem(CHAVE_LEMBRAR_PEDIDO);
  await db.auth.signOut();
  pessoas = []; aberta = null; prefixoFluig = "";
  location.replace(location.origin + location.pathname);
}

function sessaoVencida() {
  if (localStorage.getItem(CHAVE_LEMBRADO) === "1") return false;  // lembrado: sem prazo
  const entrou = Number(localStorage.getItem(CHAVE_ENTRADA) || 0);
  if (!entrou) { localStorage.setItem(CHAVE_ENTRADA, String(Date.now())); return false; }
  return Date.now() - entrou > SESSAO_MAXIMA_MS;
}

async function iniciar() {
  const {data: {session}} = await db.auth.getSession();
  if (!session) {
    mostrar("tela-entrar");
    $("entrar-microsoft-caixa").hidden = CFG.login !== "azure";
    $("entrar-email").hidden = CFG.login !== "email";
    return;
  }
  if (sessaoVencida()) { await sair(); return; }
  $("quem").textContent = session.user.email || "";
  const {data: liberado, error} = await db.rpc("controladoria_entrar");
  if (error || liberado !== true) {
    if (localStorage.getItem(CHAVE_LEMBRADO) === "1") { await sair(); return; }  // desconectado no painel
    mostrar("tela-negado");
    return;
  }
  if (localStorage.getItem(CHAVE_LEMBRAR_PEDIDO) === "1") {
    const {data: lembrado} = await db.rpc("controladoria_lembrar", {p_navegador: navegadorResumo()});
    if (lembrado === true) localStorage.setItem(CHAVE_LEMBRADO, "1");
    localStorage.removeItem(CHAVE_LEMBRAR_PEDIDO);
  }
  const {data: link} = await db.rpc("controladoria_link_fluig");
  prefixoFluig = typeof link === "string" ? link : "";
  mostrar("tela-dados");
  await carregar();
}

// ---------------------------------------------------------------- dados (RV3)
function barra(p) {
  const total = Number(p.abertas) || 0;
  if (!total) return "";
  let x = 0;
  const parte = (n, classe) => {
    const largura = Math.max(0, 100 * Number(n || 0) / total);
    const ret = `<rect class="${classe}" x="${x.toFixed(2)}" y="0" width="${largura.toFixed(2)}" height="10"></rect>`;
    x += largura;
    return ret;
  };
  return `<svg class="barra" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">${parte(total - p.em_atencao - p.atrasadas, "c-ok")}${parte(p.em_atencao, "c-atencao")}${parte(p.atrasadas, "c-falha")}</svg>`;
}

async function carregar() {
  const [coletas, carga] = await Promise.all([
    ler(db.from("controladoria_coletas").select("coletada_em,falhas").order("coletada_em", {ascending: false}).limit(1)),
    ler(db.from("controladoria_carga").select("*").or("monitorada.eq.true,pool.eq.true").order("ordem").limit(200)),
  ]);
  pessoas = carga;
  const ultima = coletas[0];
  const minutos = ultima ? (Date.now() - new Date(ultima.coletada_em)) / 60000 : Infinity;
  $("ultima").textContent = ultima ? `${dataHora(ultima.coletada_em)} · ${ultima.falhas} falha(s)` : "nenhuma leitura ainda";
  $("parada").hidden = !(minutos > LEITURA_PARADA_MIN);
  const soma = (c) => carga.reduce((t, p) => t + Number(p[c] || 0), 0);
  $("abertas").textContent = num(soma("abertas"));
  $("no-prazo").textContent = num(soma("abertas") - soma("em_atencao") - soma("atrasadas"));
  $("atencao").textContent = num(soma("em_atencao"));
  $("atrasadas").textContent = num(soma("atrasadas"));
  $("t-pessoas").innerHTML = carga.length ? carga.map((p) => `
    <tr class="clicavel" data-matricula="${esc(p.matricula)}">
      <td>${esc(p.nome || p.matricula)}${p.pool ? ' <span class="nota">(ninguém assumiu)</span>' : ""}</td>
      <td class="num">${num(p.abertas)}</td><td class="num atencao">${num(p.em_atencao)}</td>
      <td class="num falha">${num(p.atrasadas)}</td><td class="num">${num(p.prazo_fluig_vencido)}</td>
      <td class="num">${p.maior_espera_horas_uteis == null ? "—" : horas(p.maior_espera_horas_uteis)}</td>
      <td>${barra(p)}</td></tr>`).join("")
    : `<tr><td colspan="7" class="vazio">Nenhuma leitura gravada ainda.</td></tr>`;
  await evolucao(null);
  if (aberta) await abrirPessoa(aberta);
}

async function abrirPessoa(matricula) {
  aberta = matricula;
  $("detalhe").hidden = false;
  $("historico").hidden = true;
  $("detalhe-nome").textContent = pessoas.find((p) => p.matricula === matricula)?.nome || "—";
  const tarefas = await ler(db.from("controladoria_tarefas").select("*").eq("responsavel", matricula).order("horas_uteis", {ascending: false}).limit(500));
  $("t-tarefas").innerHTML = tarefas.length ? tarefas.map((t) => `
    <tr class="clicavel" data-numero="${esc(t.numero)}">
      <td>${linkFluig(t.numero)}</td><td>${esc(t.processo || "—")}</td>
      <td>${esc(t.etapa_nome || t.etapa || "—")}</td><td>${dataHora(t.atribuida_em)}</td>
      <td class="num">${horas(t.horas_uteis)}</td>
      <td><span class="faixa ${esc(t.faixa)}">${esc(FAIXAS[t.faixa] || t.faixa)}</span></td>
      <td>${t.prazo ? dataHora(t.prazo) + (t.prazo_vencido ? " (vencido)" : "") : "—"}</td></tr>`).join("")
    : `<tr><td colspan="7" class="vazio">Fila vazia na última leitura.</td></tr>`;
  await evolucao(matricula);
}

async function historico(numero) {
  const passagens = await ler(db.from("controladoria_passagens")
    .select("responsavel,etapa,etapa_nome,vista_primeiro_em,vista_por_ultimo_em,aberta,encerramento")
    .eq("numero", numero).order("vista_primeiro_em").limit(100));
  const nome = (m) => pessoas.find((p) => p.matricula === m)?.nome || "—";
  $("historico").hidden = false;
  $("historico-numero").innerHTML = linkFluig(numero);
  $("t-passagens").innerHTML = passagens.map((p) => `
    <tr><td>${esc(nome(p.responsavel))}</td><td>${esc(p.etapa_nome || p.etapa || "—")}</td>
      <td>${dataHora(p.vista_primeiro_em)}</td><td>${dataHora(p.vista_por_ultimo_em)}</td>
      <td>${p.aberta ? "na fila" : esc(ENCERRAMENTO[p.encerramento] || p.encerramento)}</td></tr>`).join("");
}

async function evolucao(matricula) {
  const desde = new Date(Date.now() - 29 * 86400000).toLocaleDateString("sv-SE");
  let consulta = db.from("controladoria_carga_diaria").select("dia,responsavel,abertas,atrasadas").gte("dia", desde);
  if (matricula) consulta = consulta.eq("responsavel", matricula);
  const linhas = await ler(consulta.order("dia").limit(5000));
  // Uma passada só pelas linhas (até 5 mil), somando por dia.
  const porDia = new Map();
  for (const l of linhas) {
    const t = porDia.get(l.dia) || {abertas: 0, atrasadas: 0};
    t.abertas += Number(l.abertas || 0);
    t.atrasadas += Number(l.atrasadas || 0);
    porDia.set(l.dia, t);
  }
  const dias = [...porDia.keys()];
  $(matricula ? "g-pessoa" : "g-equipe").innerHTML = grafico(dias.map(diaBR), [
    {nome: "abertas", cor: "c-azul", valores: dias.map((d) => porDia.get(d).abertas)},
    {nome: "atrasadas", cor: "c-falha", valores: dias.map((d) => porDia.get(d).atrasadas)},
  ]);
}

// Gráfico de linhas em SVG, sem biblioteca externa.
function grafico(rotulos, series) {
  if (!rotulos.length) return '<p class="nota">Sem leituras no período.</p>';
  const L = 800, A = 220, m = {e: 40, d: 10, t: 10, b: 30};
  const maximo = Math.max(1, ...series.flatMap((s) => s.valores));
  const x = (i) => m.e + (rotulos.length === 1 ? 0 : i * (L - m.e - m.d) / (rotulos.length - 1));
  const y = (v) => A - m.b - v * (A - m.t - m.b) / maximo;
  const passo = Math.max(1, Math.ceil(rotulos.length / 10));
  const eixoX = rotulos.map((r, i) => i % passo ? "" : `<text x="${x(i)}" y="${A - 10}" text-anchor="middle">${esc(r)}</text>`).join("");
  const eixoY = [0, maximo / 2, maximo].map((v) => `<text x="${m.e - 6}" y="${y(v) + 4}" text-anchor="end">${num(Math.round(v))}</text>`).join("");
  const linhas = series.map((s) => `<polyline class="linha ${s.cor}" points="${s.valores.map((v, i) => `${x(i)},${y(v)}`).join(" ")}"><title>${esc(s.nome)}</title></polyline>`).join("");
  const legenda = series.map((s, i) => `<text x="${m.e + 10 + i * 90}" y="${m.t + 10}" class="${s.cor}">● ${esc(s.nome)}</text>`).join("");
  return `<svg viewBox="0 0 ${L} ${A}" role="img" aria-label="${esc(series.map((s) => s.nome).join(" e "))} por dia">${eixoY}${eixoX}${linhas}${legenda}</svg>`;
}

// ---------------------------------------------------------------- eventos
$("entrar-microsoft").addEventListener("click", entrarMicrosoft);
$("entrar-email").addEventListener("submit", pedirCodigo);
$("entrar-codigo").addEventListener("submit", confirmarCodigo);
$("sair").addEventListener("click", sair);
$("t-pessoas").addEventListener("click", (e) => {
  const linha = e.target.closest("tr[data-matricula]");
  if (linha) abrirPessoa(linha.dataset.matricula).catch(falhou);
});
$("t-tarefas").addEventListener("click", (e) => {
  if (e.target.closest("a")) return;
  const linha = e.target.closest("tr[data-numero]");
  if (linha) historico(linha.dataset.numero).catch(falhou);
});
setInterval(() => { if (sessaoVencida()) sair(); }, 60000);
setInterval(() => { if (!$("tela-dados").hidden) carregar().catch(falhou); }, 5 * 60000);

function falhou(erro) {
  $("ultima").textContent = `Erro ao ler: ${erro.message || erro}`;
}

iniciar().catch(falhou);
