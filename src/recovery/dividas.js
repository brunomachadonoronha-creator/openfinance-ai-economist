"use strict";
const $ = (id) => document.getElementById(id);
const brl = (n) => n == null ? "não informado" : n.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const pct = (n) => n.toLocaleString("pt-BR", { maximumFractionDigits: 2 }) + "%";
const TIPOS = { cartao: "Cartão de crédito", cheque_especial: "Cheque especial", consignado: "Consignado", pessoal: "Empréstimo pessoal", veiculo: "Financiamento de veículo", imovel: "Financiamento de imóvel", capital_giro: "Capital de giro", imposto: "Imposto", conta_essencial: "Água, luz, aluguel ou condomínio", fornecedor: "Fornecedor", outro: "Outra" };
const B = ["cartao", "cheque_especial", "consignado", "pessoal", "veiculo", "imovel", "capital_giro"];
const PARCELADO = ["consignado", "pessoal", "veiculo", "imovel", "capital_giro", "outro"];
// nome, rótulo, tipo do número, em quais dívidas aparece
const PRINCIPAIS = [["saldo", "Quanto falta pagar", "R$"], ["parcela", "Quanto paga por mês", "R$"], ["taxa_mes", "Juros ao mês (%)", "%"], ["dias_atraso", "Dias de atraso", "n"],
  ["valor_original", "Valor da fatura que não foi paga", "R$", ["cartao"]]];
const DETALHES = [["valor_liberado", "Quanto você recebeu", "R$", PARCELADO], ["parcelas_total", "Total de parcelas", "n", PARCELADO], ["parcelas_restantes", "Parcelas que faltam", "n", PARCELADO],
  ["valor_quitacao", "Valor pedido para quitar hoje", "R$"], ["taxa_media_mes", "Média do Banco Central (% ao mês)", "%", B],
  ["seguro", "Seguro cobrado", "R$", B], ["tarifa_abertura", "Tarifa de abertura ou carnê (TAC, TEC)", "R$", B], ["tarifa_cadastro", "Tarifa de cadastro", "R$", B], ["avaliacao_registro", "Avaliação do bem ou registro", "R$", ["veiculo", "imovel"]],
  ["parcela_atrasada", "Valor da parcela atrasada", "R$"], ["multa", "Multa cobrada", "R$"], ["juros_atraso", "Juros de atraso cobrados", "R$"], ["comissao_permanencia", "Comissão de permanência", "R$", B]];

function el(tag, texto, classe) { const e = document.createElement(tag); if (texto != null) e.textContent = texto; if (classe) e.className = classe; return e; }
function campo(nome, rotulo, tipo, valor) { const l = el("label", rotulo), i = el("input"); i.name = nome; i.dataset.tipo = tipo; i.inputMode = tipo === "n" ? "numeric" : "decimal"; i.autocomplete = "off"; if (valor != null) i.value = String(valor).replace(".", ","); l.append(i); return l; }
function numero(i) {
  const t = i.value.replace(/[R$\s%]/g, ""); if (!t) return null;
  // 1.234,56 e 1234,56; ponto sozinho com 3 casas é milhar, senão é decimal (1.5)
  const n = Number(t.includes(",") || /^\d{1,3}(\.\d{3})+$/.test(t) ? t.replace(/\./g, "").replace(",", ".") : t);
  if (!Number.isFinite(n) || n < 0 || (i.dataset.tipo === "n" && !Number.isInteger(n))) { i.setAttribute("aria-invalid", "true"); i.focus(); throw Error("Confira o número em “" + i.parentElement.firstChild.textContent + "”."); }
  i.removeAttribute("aria-invalid"); return n;
}
function novaDivida(v = {}) {
  const c = el("div", null, "cartao"), topo = el("div", null, "topo"), tirar = el("button", "Remover", "texto"); tirar.type = "button";
  tirar.onclick = () => { c.remove(); numerar(); }; topo.append(el("h3"), tirar);
  const g = el("div", null, "grade"), credor = el("label", "Para quem você deve"), ci = el("input"); ci.name = "credor"; ci.maxLength = 80; ci.autocomplete = "off"; ci.value = v.credor || ""; credor.append(ci);
  const tipo = el("label", "Tipo"), s = el("select"); s.name = "tipo"; Object.entries(TIPOS).forEach(([k, t]) => { const o = el("option", t); o.value = k; s.append(o); }); s.value = v.tipo || "cartao"; tipo.append(s);
  g.append(credor, tipo); const d = el("details"); d.append(el("summary", "Tenho o contrato ou a fatura em mãos"), el("p", "Quanto mais você preencher, mais erros conseguimos encontrar. Deixe em branco o que não souber.", "ajuda"));
  const gd = el("div", null, "grade"); d.append(gd);
  const todos = [[g, PRINCIPAIS], [gd, DETALHES]].flatMap(([onde, lista]) => lista.map(([n, r, t, so]) => { const f = campo(n, r, t, v[n]); onde.append(f); return [f, so]; }));
  const ajustar = () => todos.forEach(([f, so]) => { f.hidden = !!so && !so.includes(s.value); f.style.display = f.hidden ? "none" : ""; });
  s.onchange = ajustar; ajustar(); if (DETALHES.some(([n]) => v[n] != null)) d.open = true;
  c.append(topo, g, d); $("dividas").append(c); numerar(); return ci;
}
function numerar() { [...$("dividas").children].forEach((c, i) => { c.querySelector("h3").textContent = "Dívida " + (i + 1); c.querySelector(".texto").setAttribute("aria-label", "Remover dívida " + (i + 1)); }); }
function novoGasto(v = {}) {
  const l = el("div", null, "gasto"), nome = el("label", "Gasto"), ni = el("input"); ni.name = "nome"; ni.maxLength = 80; ni.autocomplete = "off"; ni.value = v.nome || ""; nome.append(ni);
  const tirar = el("button", "Remover", "texto"); tirar.type = "button"; tirar.onclick = () => l.remove();
  l.append(nome, campo("valor", "Por mês", "R$", v.valor), campo("posso_baixar_para", "Pode baixar para", "R$", v.posso_baixar_para), tirar); $("gastos").append(l); return ni;
}
function ler(caixa) { const o = {}; caixa.querySelectorAll("input,select").forEach((i) => { if (i.parentElement.hidden) return; if (!i.dataset.tipo) { if (i.value.trim()) o[i.name] = i.value.trim(); } else { const n = numero(i); if (n != null) o[i.name] = n; } }); return o; }
function montar() {
  const dividas = [...$("dividas").children].map((c, i) => { const d = ler(c); ["taxa_mes", "taxa_media_mes", "parcelas_total", "parcelas_restantes"].forEach((k) => { if (!d[k]) delete d[k]; });
    if (!d.credor) d.credor = TIPOS[d.tipo]; if (!d.saldo) { c.querySelector("[name=saldo]").focus(); throw Error("Informe quanto falta pagar na dívida " + (i + 1) + "."); } return d; });
  if (!dividas.length) throw Error("Adicione pelo menos uma dívida.");
  const gastos = [...$("gastos").children].map(ler).filter((g) => g.valor).map((g) => ({ nome: "Gasto", ...g }));
  const renda = numero($("renda")); if (renda == null) { $("renda").focus(); throw Error("Informe quanto entra por mês."); }
  return { perfil: $("perfil").value, renda_mensal: renda, gastos, dividas };
}
function avisar(t, erro) { $("msg").textContent = t; $("msg").className = erro ? "erro" : ""; }
function tempo(m) { const a = Math.floor(m / 12), r = m % 12; return [a && a + (a > 1 ? " anos" : " ano"), r && r + (r > 1 ? " meses" : " mês")].filter(Boolean).join(" e "); }
function mostrar(d) {
  const r = $("resultado"), s = d.resumo, q = el("div", null, "numeros"); r.replaceChildren(el("h2", "Resultado"));
  const n = (t, v, c) => { const b = el("div"); b.append(el("span", t), el("strong", v, c)); q.append(b); };
  n("Você deve", brl(s.total_devido)); n("Para contestar", brl(s.a_contestar), s.a_contestar ? "contestar" : ""); if (s.a_contestar_por_mes) n("Para contestar por mês", brl(s.a_contestar_por_mes), "contestar");
  n("Para conferir no contrato", brl(s.a_conferir)); n("Parcelas na sua renda", s.parcelas_da_renda_pct == null ? "sem renda" : pct(s.parcelas_da_renda_pct));
  n(s.sobra_com_cortes < 0 ? "Falta por mês" : "Sobra por mês", brl(Math.abs(s.sobra_com_cortes)), s.sobra_com_cortes < 0 ? "contestar" : ""); r.append(q);
  if (s.economia_mes) r.append(el("p", "A conta do mês já considera os " + brl(s.economia_mes) + " que você disse que pode cortar."));

  r.append(el("h2", "O que encontramos"));
  d.dividas.forEach((v) => {
    const c = el("div", null, "cartao"); c.append(el("h3", v.credor + " · " + brl(v.saldo)));
    if (v.taxa_mes != null) c.append(el("p", (v.taxa_calculada ? "Juros calculados pelas parcelas: " : "Juros: ") + pct(v.taxa_mes) + " ao mês, cerca de " + brl(v.juros_por_mes) + " por mês.", "muted"));
    if (v.cresce_mesmo_pagando) c.append(el("p", "O que você paga não cobre nem os juros. Essa dívida cresce todo mês.", "contestar"));
    v.achados.forEach((a) => { const b = el("div", null, "achado"), t = el("div", null, "topo"); t.style.marginBottom = 0; t.append(el("h3", a.titulo)); if (a.valor) t.append(el("span", brl(a.valor) + (a.por_mes ? " por mês" : ""), "valor"));
      b.append(el("span", a.grau === "contestar" ? "Contestar" : "Conferir", "grau " + a.grau), t, el("p", a.explicacao + " " + a.o_que_fazer), el("p", "Base: " + a.base + ".", "ajuda")); c.append(b); });
    if (!v.achados.length) c.append(el("p", "Nada errado com os dados informados. Preencha os dados do contrato para uma conferência completa.", "muted"));
    if (v.carta) { const k = el("details"), copiar = el("button", "Copiar pedido", "leve"); copiar.type = "button"; copiar.onclick = async () => { try { await navigator.clipboard.writeText(v.carta); copiar.textContent = "Copiado"; } catch { copiar.textContent = "Selecione o texto e copie"; } };
      k.append(el("summary", "Pedido pronto para o credor"), el("pre", v.carta), copiar); c.append(k); }
    r.append(c);
  });

  r.append(el("h2", "Qual pagar primeiro")); const p = d.prazo, ol = el("ol");
  d.urgencias.forEach((u) => r.append(el("p", "Antes de tudo, coloque em dia: " + u.credor + (u.atrasado ? " (" + brl(u.atrasado) + " em atraso)" : "") + ". Você pode perder o bem ou o serviço.", "contestar")));
  r.append(el("p", "Pague a parcela de todas e use a sobra do mês nesta ordem:"));
  d.ordem.forEach((o) => { const li = el("li"); li.append(el("strong", o.credor), document.createTextNode(". " + o.motivo + "." + (o.termina_no_mes ? " Termina em " + tempo(o.termina_no_mes) + "." : ""))); ol.append(li); }); r.append(ol);
  const parcial = p.taxas_faltando.length ? " Faltam os juros de " + p.taxas_faltando.join(", ") + ", então o prazo real pode ser maior." : "";
  if (p.com_plano) { const e = p.como_hoje ? p.como_hoje.juros - p.com_plano.juros : 0;
    r.append(el("p", "Usando a sobra do mês nessa ordem, você termina em " + tempo(p.com_plano.meses) + "." + (!p.como_hoje ? " Pagando como hoje, a dívida não acaba." : p.como_hoje.meses > p.com_plano.meses ? " Pagando como hoje, levaria " + tempo(p.como_hoje.meses) + (e > 0 ? " e custaria " + brl(e) + " a mais de juros." : ".") : "") + parcial));
  } else if (s.sobra_com_cortes < 0) r.append(el("p", "O mês não fecha. Para caber na sua renda, as parcelas somadas precisam ficar em até " + brl(p.maximo_para_parcelas) + ". Hoje elas somam " + brl(s.parcelas_mes) + "."));
  else r.append(el("p", "Mesmo usando toda a sobra, a dívida não acaba. É preciso renegociar juros ou prazo."));
  if (d.ajuda.length) { r.append(el("h2", "Onde buscar ajuda")); d.ajuda.forEach((a) => r.append(el("h3", a.titulo), el("p", a.texto), el("p", "Base: " + a.base + ".", "ajuda"))); }
  const u = el("ul", null, "ajuda"); d.avisos.forEach((a) => u.append(el("li", a))); r.append(u);
  const imp = el("button", "Imprimir ou salvar em PDF", "leve"), ac = el("div", null, "acoes"); imp.type = "button"; imp.onclick = () => print(); ac.append(imp); r.append(ac);
  r.hidden = false; r.focus({ preventScroll: true }); r.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
}
async function enviar() {
  let corpo; try { corpo = montar(); } catch (e) { avisar(e.message, true); return; }
  $("enviar").disabled = true; avisar("Revisando…");
  try {
    const x = await fetch("/dividas/analisar", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
    if (!x.ok) throw Error(x.status === 429 ? "Muitas consultas seguidas. Espere um minuto." : x.status === 422 ? "Algum valor está fora do esperado. Confira os números." : "Não foi possível revisar agora. Tente de novo em instantes.");
    mostrar(await x.json()); avisar("Revisão pronta.");
  } catch (e) { avisar(e instanceof TypeError ? "Sem conexão. Tente de novo." : e.message, true); } finally { $("enviar").disabled = false; }
}
$("form").onsubmit = (e) => { e.preventDefault(); enviar(); };
$("perfil").onchange = () => { $("rotulo-renda").textContent = $("perfil").value === "PF" ? "Quanto entra por mês" : "Faturamento por mês"; };
$("mais-divida").onclick = () => novaDivida().focus(); $("mais-gasto").onclick = () => novoGasto().focus();
$("exemplo").onclick = () => {
  $("dividas").replaceChildren(); $("gastos").replaceChildren(); $("perfil").value = "PF"; $("perfil").onchange(); $("renda").value = "5.200,00";
  [{ credor: "Cartão (exemplo)", tipo: "cartao", saldo: 5400, parcela: 620, taxa_mes: 11.5, valor_original: 2300 },
   { credor: "Financeira do carro (exemplo)", tipo: "veiculo", saldo: 21800, parcela: 1090, taxa_mes: 1.9, dias_atraso: 35, valor_liberado: 30000, parcelas_total: 48, parcelas_restantes: 26, seguro: 1450, tarifa_abertura: 690, parcela_atrasada: 1090, multa: 109 },
   { credor: "Cheque especial (exemplo)", tipo: "cheque_especial", saldo: 1200, parcela: 150, taxa_mes: 9.2 }].forEach(novaDivida);
  [{ nome: "Aluguel e contas", valor: 1900 }, { nome: "Mercado", valor: 1100 }, { nome: "Assinaturas", valor: 190, posso_baixar_para: 40 }].forEach(novoGasto); enviar();
};
novaDivida(); novoGasto();
