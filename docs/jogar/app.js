// Formulário de ordens e simulador. Nada sai deste aparelho: as ordens só vão embora pelo e-mail do próprio jogador.
import { Posicao, ACOES, empacotar, desempacotar } from './ordens.js';
import { Mapa } from './mapa.js';
import { juiz } from './juiz.js';

const $ = id => document.getElementById(id);
const TIPOS = ['A', 'I', 'K', 'N'];
const nomeReino = r => r ?? 'Neutro';
const num = v => String(Math.round(v * 100) / 100).replace('.', ',');
const copia = o => JSON.parse(JSON.stringify(o));

function h(tag, atr = {}, ...filhos) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(atr)) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (['value', 'checked', 'disabled', 'open', 'selected'].includes(k)) el[k] = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...filhos.flat(3).filter(x => x !== null && x !== undefined && x !== false));
  return el;
}

const guarda = {                                          // só conveniência: se o navegador negar, a página funciona igual
  ler(k, padrao = null) { try { return JSON.parse(localStorage.getItem('dip.' + k)) ?? padrao; } catch { return padrao; } },
  por(k, v) { try { localStorage.setItem('dip.' + k, JSON.stringify(v)); } catch { /* sem espaço ou navegação privada */ } },
};

let relogio;
function dizer(t) { const d = $('dito'); d.textContent = t; d.classList.add('on'); clearTimeout(relogio); relogio = setTimeout(() => d.classList.remove('on'), 3200); }

// copia; se o navegador negar, mostra o texto com um botão, porque um toque novo costuma ser aceito
async function copiar(texto, aviso) {
  try { await navigator.clipboard.writeText(texto); return dizer(aviso); } catch { /* tenta do jeito antigo */ }
  const campo = h('textarea', { readonly: true, rows: 7, id: 'para-copiar', 'aria-label': 'Texto para copiar', value: texto });
  const tentar = () => { campo.focus(); campo.select(); if (!document.execCommand('copy')) return; folha.remove(); dizer(aviso); };
  const folha = h('div', { class: 'folha', role: 'dialog', 'aria-label': 'Copiar o texto' }, h('div', {},
    h('p', {}, 'Toque em Copiar. Se não funcionar, segure o dedo sobre o texto, escolha "Selecionar tudo" e copie.'), campo,
    h('div', { class: 'acoes' }, h('button', { class: 'b forte', type: 'button', onclick: tentar }, 'Copiar'), h('button', { class: 'b', type: 'button', onclick: () => folha.remove() }, 'Fechar'))));
  document.body.append(folha);
  tentar();
}

// ------------------------------------------------------------------ posição e ordens de uma aba
const planoVazio = () => ({ f2: {}, ret: {}, f4: {} });
let T, mapa, atual = { partida: null };

class Mesa {
  constructor(simulador) { this.simulador = simulador; this.plano = planoVazio(); this.reino = ''; this.sel = null; this.conf = null; this.vez = 0; }

  usar(estado) {
    this.e = estado; this.P = new Posicao(T, estado); this.sel = null; this.conf = null;
    if (!this.reinos().includes(this.reino)) this.reino = this.simulador ? this.reinos()[0] || '' : '';
  }
  get M() { return this.P.M; }
  reinos() { return Object.keys(this.M.reinos).filter(r => !this.e.eliminados.includes(r)); }
  unidades(r = this.reino) { return this.e.unidades.filter(u => u.reino === r).sort((a, b) => a.local.localeCompare(b.local)); }
  retiradas(r = this.reino) { return this.e.fase === 'retiradas' ? this.e.retiradas.filter(p => p.reino === r) : []; }
  congelado(r = this.reino) { const f = this.e.onu?.[r]; return !!f && f.congelado_de <= this.e.turno && this.e.turno <= f.congelado_ate; }
  temFase4(r = this.reino) {
    return this.e.fase === 'retiradas' && this.e.estacao === 'Outono' && this.e.turno < (this.e.turnos_total || T.turnos)
      && !this.congelado(r) && !this.e.depostos.includes(r);
  }

  linhas(r = this.reino) {
    const out = [];
    if (this.e.fase === 'ordens') {
      for (const u of this.unidades(r)) { const t = this.P.texto(u, this.plano.f2[u.local]); if (t) out.push({ k: u.local, t }); }
    } else {
      for (const p of this.retiradas(r)) { const t = this.P.textoRetirada(p, this.plano.ret[p.local]); if (t) out.push({ k: p.local, t }); }
      if (this.temFase4(r)) (this.plano.f4[r] || []).forEach((o, i) => { const t = this.P.textoFase4(o); if (t) out.push({ k: 'f4-' + i, t }); });
    }
    return out;
  }
  // Outono, Fases 3 e 4: o Feudo já aparece com quem está no Castelo, porque é assim que o Juiz vai julgar a Fase 4
  donos() { return this.P.donosPrevistos(this.plano.ret); }
  texto(r = this.reino) { return this.linhas(r).map(l => l.t).join('\n'); }

  // pergunta ao Juiz se as ordens valem; a resposta chega depois e redesenha
  conferir() {
    clearTimeout(this._t);
    this._t = setTimeout(async () => {
      const vez = ++this.vez, linhas = this.linhas();
      if (!linhas.length) { this.conf = null; return pintar(this); }
      try {
        const r = await juiz.chamar('conferir', { estado: this.e, reino: this.reino, texto: linhas.map(l => l.t).join('\n'),
          tesouro: this.simulador ? this.e.tesouro[this.reino] : this.tesouro });
        if (vez !== this.vez) return;
        const por = new Map(r.linhas.map(l => [l.ordem, l]));
        this.conf = { por: new Map(linhas.map(l => [l.k, por.get(l.t)])), final: r.tesouro_final };
      } catch (e) { if (vez === this.vez) this.conf = null; if (juiz.situacao === 'pronto') dizer(e.message); }
      pintar(this);
    }, 220);
  }
  mudou() { salvar(); this.conferir(); desenhar(); }
}

const F = new Mesa(false), S = new Mesa(true);
F.tesouro = null; F.pronto = false; F.treino = 0;          // tesouro null: não informado, vale o estimado
S.passado = []; S.res = null; S.editando = false; S.regiao = null;
let aba = 'ordens';
const mesa = () => aba === 'ordens' ? F : S;

function salvar() {
  guarda.por('ordens', { fase: F.treino ? `treino${F.treino}` : atual.etiqueta, reino: F.reino, plano: F.plano, tesouro: F.tesouro, pronto: F.pronto, treino: F.treino });
  if (S.e) guarda.por('simulador', { e: S.e, plano: S.plano, reino: S.reino, passado: S.passado.slice(-6), res: S.res });
}

// ------------------------------------------------------------------ um cenário vindo de fora pode estar quebrado
function sanear(e) {
  const m = T.mapas[e?.mapa || 'mapa'];
  if (!m) throw new Error('mapa desconhecido');
  const reg = r => r in m.territorios || r in m.mares, reino = r => r === null || r in m.reinos, vistos = new Set();
  const lista = v => (Array.isArray(v) ? v : []).filter(r => r in m.reinos);
  const uns = (Array.isArray(e.unidades) ? e.unidades : []).filter(u => u && TIPOS.includes(u.tipo) && reg(u.local) && reino(u.reino) && !vistos.has(u.local) && vistos.add(u.local));
  const retiradas = (Array.isArray(e.retiradas) ? e.retiradas : []).filter(p => p && TIPOS.includes(p.tipo) && reg(p.local) && p.reino in m.reinos)
    .map(p => ({ reino: p.reino, tipo: p.tipo, local: p.local, merc: !!p.merc, atacante_de: reg(p.atacante_de) ? p.atacante_de : '', opcoes: (p.opcoes || []).filter(reg) }));
  return {
    turno: Math.max(1, Math.trunc(+e.turno) || 1), estacao: e.estacao === 'Outono' ? 'Outono' : 'Primavera', ano: Math.trunc(+e.ano) || 1187,
    fase: ['ordens', 'retiradas', 'encerrada'].includes(e.fase) ? e.fase : 'ordens', mapa: e.mapa || 'mapa',
    unidades: uns.map(u => ({ reino: u.reino, tipo: u.tipo, local: u.local, merc: !!u.merc, passagem: !!u.passagem })), retiradas,
    donos: Object.fromEntries(Object.keys(m.feudos).map(f => [f, e.donos?.[f] in m.reinos ? e.donos[f] : null])),
    niveis: Object.fromEntries(Object.keys(m.feudos).map(f => [f, Math.min(Math.max(Math.trunc(+e.niveis?.[f]) || 0, 0), T.niveis.length - 1)])),
    tesouro: Object.fromEntries(Object.keys(m.reinos).map(r => [r, +e.tesouro?.[r] || 0])),
    pilhados: Object.fromEntries(Object.entries(e.pilhados || {}).filter(([t, r]) => t in m.territorios && (r === null || r in m.reinos))),
    regioes_empate: (Array.isArray(e.regioes_empate) ? e.regioes_empate : []).filter(reg), elevado_neste_turno: [],
    depostos: lista(e.depostos), eliminados: lista(e.eliminados), sem_jogador: lista(e.sem_jogador),
    turnos_total: Math.trunc(+e.turnos_total) || 0, onu: e.onu && typeof e.onu === 'object' && !Array.isArray(e.onu) ? e.onu : {}, prazo: '',
  };
}
function sanearPlano(p, e) {
  const reg = r => r in T.mapas[e.mapa].territorios || r in T.mapas[e.mapa].mares, out = planoVazio();
  const limpa = o => ({ acao: String(o.acao || ''), destino: reg(o.destino) ? o.destino : '', passagem: !!o.passagem, viaC: o.viaC in T.mapas[e.mapa].reinos ? o.viaC : '',
    alvo: reg(o.alvo) ? o.alvo : '', alvoDestino: reg(o.alvoDestino) || o.alvoDestino === '' ? o.alvoDestino : null, cancelar: !!o.cancelar });
  for (const k of ['f2', 'ret']) for (const [l, o] of Object.entries(p?.[k] || {})) if (reg(l) && o) out[k][l] = limpa(o);
  for (const [r, v] of Object.entries(p?.f4 || {})) if (r in T.mapas[e.mapa].reinos && Array.isArray(v)) out.f4[r] = v.filter(o => o && typeof o === 'object').slice(0, 40);
  return out;
}

// ------------------------------------------------------------------ peças da tela
function seletor(id, rotulo, valor, opcoes, mudar, extra = {}) {
  const s = h('select', { id, onchange: ev => mudar(ev.target.value), ...extra.atr });
  const por = (pai, o) => pai.append(h('option', { value: o.v }, o.t));
  for (const o of opcoes) if (o.itens) { if (o.itens.length) { const g = h('optgroup', { label: o.grupo }); o.itens.forEach(i => por(g, i)); s.append(g); } } else por(s, o);
  s.value = valor ?? '';
  if (s.selectedIndex < 0) s.selectedIndex = 0;
  return h('label', { class: extra.class }, h('span', {}, rotulo), s);
}
const marcador = (id, rotulo, ligado, mudar) => h('label', { class: 'marca' }, h('input', { type: 'checkbox', id, checked: ligado, onchange: ev => mudar(ev.target.checked) }), h('span', {}, rotulo));
const figura = (m, u) => h('img', { alt: '', width: 34, height: 34,
  src: 'data:image/svg+xml,' + encodeURIComponent(T.pecas[u.tipo].replaceAll('{F}', u.reino === null ? T.neutro : m.M.reinos[u.reino].cor).replaceAll('{K}', '#2b2118')) });
const nomeUnidade = u => T.unidades[u.tipo].nome + (u.merc ? (u.tipo === 'A' ? ' mercenário' : ' mercenária') : '');
const onde = (m, r) => `${m.P.nome(r)} (${r})`;
const bandeira = (m, r) => h('span', { class: 'cor', style: `background:${m.M.reinos[r]?.cor || T.neutro}` });

const SITUACAO = { valida: ['✓ vale', 'valida'], depende: ['depende', 'depende'], 'sem efeito': ['sem efeito', 'sem'], anulada: ['não vale', 'anulada'] };
// lugares onde a conferência do Juiz aparece; pintar() os preenche quando a resposta chega
const veredito = k => [h('span', { class: 'st', 'data-st': k }), h('p', { class: 'aviso', 'data-av': k })];
function pintar(m) {
  if (m !== mesa()) return;
  // o veredito antigo continua à vista enquanto a ordem for a mesma; ordem mudada espera a resposta nova
  const agora = new Map(m.conf ? m.linhas().map(l => [l.k, l.t]) : []), vale = k => { const l = m.conf?.por.get(k); return l && l.ordem === agora.get(k) ? l : null; };
  for (const el of $('painel').querySelectorAll('[data-st]')) {
    const l = vale(el.dataset.st), [t, c] = l ? SITUACAO[l.situacao] : ['', ''], av = $('painel').querySelector(`[data-av="${el.dataset.st}"]`);
    el.textContent = t; el.className = 'st ' + c;
    av.className = 'aviso ' + c; av.textContent = l?.motivo ? l.motivo[0].toUpperCase() + l.motivo.slice(1) + '.' : ''; av.hidden = !l?.motivo;
  }
  const n = [...agora.keys()].filter(k => ['anulada', 'sem efeito'].includes(vale(k)?.situacao)).length, ruins = $('ruins'), final = $('final'), j = $('juiz');
  if (ruins) { ruins.hidden = !n; ruins.textContent = n === 1 ? 'Uma das ordens não vale do jeito que está. Veja o motivo acima antes de mandar.' : `${n} ordens não valem do jeito que estão. Veja os motivos acima antes de mandar.`; }
  if (final) { final.hidden = m.conf?.final === undefined; final.textContent = `Tesouro depois destas ordens: ${num(m.conf?.final ?? 0)} Coroas, sem contar Transferências que ${m.simulador ? 'o Reino' : 'você'} receba.`; }
  if (j) {
    j.hidden = !['carregando', 'erro'].includes(juiz.situacao);
    j.firstChild.textContent = juiz.situacao === 'erro' ? `O Juiz não carregou; as ordens continuam funcionando, sem a conferência na hora. (Motivo: ${String(juiz.erro || 'desconhecido').slice(0, 140)})` : window.DIP_DENTRO ? 'Ligando o Juiz para conferir as ordens…' : 'Carregando o Juiz para conferir as ordens (cerca de 6 MB, só na primeira vez)…';
    j.lastChild.hidden = juiz.situacao !== 'erro';
  }
}

function escolherUnidade(m, local, rolar) {
  m.sel = m.sel === local ? null : local;
  desenhar();
  if (m.sel) { mapa.trazer(local); if (rolar) document.querySelector(`[data-carta="${local}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); }
}

// uma unidade e a sua ordem de movimento
function cartaOrdem(m, u) {
  const o = m.plano.f2[u.local] || {}, P = m.P, i = u.local;
  const por = n => { m.plano.f2[i] = { ...o, ...n }; m.sel = i; m.mudou(); };
  const campos = [seletor('ac-' + i, 'Ordem', o.acao || '', [{ v: '', t: 'Sem ordem (fica parada)' }, ...P.acoes(u).map(a => ({ v: a, t: ACOES[a] }))], a => {
    if (a) m.plano.f2[i] = { acao: a, cancelar: o.cancelar }; else delete m.plano.f2[i];
    m.sel = i; m.mudou();
  }, { class: o.acao === 'S' || o.acao === 'C' ? 'larga' : '' })];
  if (o.acao === 'M') {
    const d = P.destinos(u), item = r => { const v = P.em.get(r); return { v: r, t: `${onde(m, r)}${v ? ' · ' + v.tipo + ' ' + nomeReino(v.reino) : ''}` }; };
    campos.push(seletor('de-' + i, 'Para onde', o.destino, [{ v: '', t: 'Escolha…' }, { grupo: 'Fronteira', itens: d.perto.map(item) }, { grupo: 'Por comboio', itens: d.longe.map(item) }],
      v => por({ destino: v, viaC: '', passagem: P.ehMar(v) ? false : o.passagem })));
    const vias = P.viaC(u, o.destino);
    if (vias.length) campos.push(seletor('via-' + i, 'Caminho', o.viaC, [{ v: '', t: 'Por terra' }, ...vias.map(r => ({ v: r, t: 'Pelo comboio de ' + r }))], v => por({ viaC: v }), { class: 'larga' }));
    if (o.destino && !P.ehMar(o.destino)) campos.push(h('div', { class: 'larga' }, marcador('pa-' + i, 'de Passagem (não ataca, não pilha, não conquista)', o.passagem, v => por({ passagem: v }))));
  }
  if (o.acao === 'S' || o.acao === 'C') {
    const lista = o.acao === 'S' ? P.suportes(u) : P.comboios(u), achada = lista.find(x => x.u.local === o.alvo);
    const grupos = [u.reino, ...m.reinos().filter(r => r !== u.reino), null].map(r => ({ grupo: r === u.reino ? 'Suas unidades' : nomeReino(r),
      itens: lista.filter(x => x.u.reino === r).map(x => ({ v: x.u.local, t: `${nomeUnidade(x.u)} em ${onde(m, x.u.local)}` })) }));
    campos.push(seletor('al-' + i, o.acao === 'S' ? 'A quem' : 'Levar quem', o.alvo, [{ v: '', t: 'Escolha…' }, ...grupos], v => apoiar(m, u, v), { class: 'larga' }));
    if (achada) campos.push(seletor('ad-' + i, o.acao === 'S' ? 'Para quê' : 'Até onde', o.alvoDestino ?? '?', [...(typeof o.alvoDestino === 'string' ? [] : [{ v: '?', t: 'Escolha…' }]),
      ...achada.acoes.map(r => ({ v: r, t: r ? (o.acao === 'S' ? 'Entrar em ' : '') + onde(m, r) : `Manter-se em ${onde(m, o.alvo)}` }))],
      v => por({ alvoDestino: v === '?' ? null : v }), { class: 'larga' }));
  }
  if (u.passagem && o.acao && o.acao !== 'M') campos.push(h('div', { class: 'larga' }, marcador('ca-' + i, 'Cancelar a Passagem (passa a ocupar o território)', o.cancelar, v => por({ cancelar: v }))));
  const [selo, aviso] = veredito(i), dono = m.M.territorios[i];
  return h('section', { class: 'carta' + (m.sel === i ? ' sel' : ''), 'data-carta': i },
    h('button', { class: 'cab', type: 'button', id: 'cab-' + i, onclick: () => escolherUnidade(m, i) }, figura(m, u),
      h('span', { class: 'quem' }, h('b', {}, nomeUnidade(u)), h('br'), onde(m, i), dono?.castelo ? ' · Castelo' : '', u.passagem ? ' · de Passagem' : ''), selo),
    h('div', { class: 'campos' }, campos), aviso);
}

// escolhe a unidade apoiada (ou comboiada) e já propõe o que combina com a ordem dela, se houver
function apoiar(m, u, alvo) {
  const o = m.plano.f2[u.local], lista = o.acao === 'S' ? m.P.suportes(u) : m.P.comboios(u), x = lista.find(k => k.u.local === alvo);
  const dela = m.plano.f2[alvo], quer = dela?.acao === 'M' ? dela.destino : '';
  const natural = quer && x?.acoes.includes(quer) ? quer : x?.acoes.includes('') && !quer ? '' : x?.acoes.length === 1 ? x.acoes[0] : null;
  m.plano.f2[u.local] = { ...o, alvo, alvoDestino: natural };
  m.sel = u.local; m.mudou();
}

function cartaRetirada(m, p) {
  const o = m.plano.ret[p.local] || {}, por = n => { m.plano.ret[p.local] = n; m.sel = p.local; m.mudou(); };
  const [selo, aviso] = veredito(p.local);
  return h('section', { class: 'carta' + (m.sel === p.local ? ' sel' : ''), 'data-carta': p.local },
    h('button', { class: 'cab', type: 'button', id: 'cab-' + p.local, onclick: () => escolherUnidade(m, p.local) }, figura(m, p),
      h('span', { class: 'quem' }, h('b', {}, nomeUnidade(p)), h('br'), `desalojada de ${onde(m, p.local)}${p.atacante_de ? ', por ataque vindo de ' + p.atacante_de : ''}`), selo),
    h('div', { class: 'campos' },
      seletor('re-' + p.local, 'Retirada', o.acao === 'D' ? 'D' : o.destino || '', [{ v: '', t: 'Sem ordem (é dispensada)' }, ...p.opcoes.map(r => ({ v: r, t: 'Ir para ' + onde(m, r) })), { v: 'D', t: 'Dispensar a unidade' }],
        v => por(v === 'D' ? { acao: 'D' } : v ? { acao: 'M', destino: v, passagem: o.passagem } : null), { class: 'larga' }),
      o.acao === 'M' && !m.P.ehMar(o.destino) ? h('div', { class: 'larga' }, marcador('rp-' + p.local, 'de Passagem', o.passagem, v => por({ ...o, passagem: v }))) : null), aviso);
}

function blocoRecursos(m) {
  const r = m.reino, x = m.P.recursos(r, m.plano.ret, m.plano.f4[r]), nomes = fs => fs.map(f => m.M.feudos[f].nome).join(', '), livre = x.recrutamento - x.usado;
  const quadro = (t, v, ruim) => h('div', { class: ruim ? 'ruim' : '' }, h('span', {}, t), h('b', {}, v));
  const abertas = m.e.retiradas.some(p => p.reino !== r && p.opcoes.some(o => m.M.territorios[o]?.castelo));
  return h('div', { class: 'recursos', id: 'recursos' },
    x.ganhos.length ? h('p', {}, h('b', {}, `Conquistado neste Outono: ${nomes(x.ganhos)}.`), ' Já conta nos números abaixo.') : null,
    x.perdidos.length ? h('p', {}, h('b', {}, `Perdido neste Outono: ${nomes(x.perdidos)}.`)) : null,
    h('div', { class: 'quadros' }, quadro('Recrutamento livre', `${num(livre)} de ${num(x.recrutamento)}`, livre < 0), quadro('Infantarias', `${x.I} de ${x.limI}`, x.I > x.limI),
      quadro('Cavalarias', `${x.K} de ${x.limK}`, x.K > x.limK), quadro('TN', num(x.tn))),
    livre < 0 || x.I > x.limI || x.K > x.limK ? h('p', {}, 'Acima do limite: dispense unidades ou tire criações. Se nada mudar, o Juiz escolhe pela regra.') : null,
    !x.feudos ? h('p', {}, 'Sem nenhum Feudo, o Reino ressurge num Feudo neutro, se houver, e pode criar unidades nele.') : null,
    h('p', { class: 'fraca' }, x.ganhos.length ? 'As Coroas dos Feudos novos entram na próxima Primavera. ' : '', abertas ? 'Previsão: a retirada de outro Reino ainda pode mudar um Castelo.' : ''));
}

function blocoFase4(m) {
  const r = m.reino, L = m.plano.f4[r] ||= [], P = m.P;
  const trocar = (i, n) => { L[i] = { ...L[i], ...n }; m.mudou(); }, somar = o => { L.push(o); m.mudou(); };
  const saindo = L.filter(o => o.acao === 'D').map(o => o.local);
  const usados = i => L.filter((o, j) => j !== i && o.acao === 'CRIAR').map(o => o.local);
  const livres = i => [...new Set([...P.castelosLivres(r, Object.values(m.plano.ret).map(o => o?.destino)),
    ...saindo.filter(l => m.M.territorios[l]?.castelo && P.donoNaFase4(P.feudoDe(l)) === r)])].filter(c => !usados(i).includes(c)).sort();
  const elevaveis = i => P.feudosElevaveis(r, m.plano.ret).filter(f => !L.some((o, j) => j !== i && o.acao === 'ETN' && o.feudo === f));
  const dispensaveis = i => m.unidades(r).filter(u => !L.some((o, j) => j !== i && o.acao === 'D' && o.local === u.local));
  const outros = m.reinos().filter(x => x !== r && !m.e.depostos.includes(x));
  const linha = (o, i) => {
    const id = 'f4-' + i, [selo, aviso] = veredito(id); let campos;
    if (o.acao === 'CRIAR') campos = [
      seletor(id + 'l', 'Criar no Castelo', o.local, livres(i).map(c => ({ v: c, t: onde(m, c) })), v => trocar(i, { local: v, tipo: o.tipo === 'N' && !P.costeiro(v) ? 'A' : o.tipo })),
      seletor(id + 't', 'Unidade (Recrut.)', o.tipo, TIPOS.filter(t => t !== 'N' || P.costeiro(o.local)).map(t => ({ v: t, t: `${T.unidades[t].nome} (${num(T.unidades[t].custo)})` })), v => trocar(i, { tipo: v })),
      h('div', { class: 'larga' }, marcador(id + 'm', `Mercenária: ${num(T.unidades[o.tipo].custo_merc)} Coroas por Ano, sem usar Recrutamento`, o.merc, v => trocar(i, { merc: v })))];
    if (o.acao === 'ETN') campos = seletor(id + 'f', 'Elevar o Título do Feudo', o.feudo, elevaveis(i).map(f => ({ v: f, t: `${m.M.feudos[f].nome}: ${T.niveis[m.e.niveis[f] + 1].castelo} (${num(T.niveis[m.e.niveis[f] + 1].custo)} Coroas)` })), v => trocar(i, { feudo: v }), { class: 'larga' });
    if (o.acao === 'D') campos = seletor(id + 'd', 'Dispensar', o.local, dispensaveis(i).map(u => ({ v: u.local, t: `${nomeUnidade(u)} em ${onde(m, u.local)}` })), v => trocar(i, { local: v }), { class: 'larga' });
    if (o.acao === 'TRANSF') campos = [
      h('label', {}, h('span', {}, 'Transferir (Coroas)'), h('input', { type: 'text', inputmode: 'decimal', id: id + 'v', value: o.valor ?? '', onchange: ev => trocar(i, { valor: ev.target.value.trim() }) })),
      seletor(id + 'r', 'Para', o.reino, outros.map(x => ({ v: x, t: x })), v => trocar(i, { reino: v }))];
    return h('div', { class: 'linha' }, h('div', { class: 'campos' }, campos), h('button', { class: 'x', type: 'button', 'aria-label': 'Tirar esta ordem', onclick: () => { L.splice(i, 1); m.mudou(); } }, '✕'), h('div', { class: 'larga' }, selo, aviso));
  };
  const castelo = livres(-1)[0], feudo = elevaveis(-1)[0], sair = dispensaveis(-1)[0];
  const tesouro = m.simulador ? m.e.tesouro[r] : m.tesouro, estimado = m.e.tesouro_estimado?.[r] ?? m.e.tesouro[r];
  return [h('h2', {}, 'Fase 4 · Atualização dos Feudos'), blocoRecursos(m),
    h('div', { class: 'topo' }, h('label', {}, h('span', {}, m.simulador ? `Tesouro de ${r} (Coroas)` : 'Seu Tesouro, do último extrato (fica só neste aparelho)'),
      h('input', { type: 'text', inputmode: 'decimal', id: 'tesouro', value: tesouro === null ? '' : num(tesouro), placeholder: `em branco, vale o estimado: ${num(estimado)}`, onchange: ev => {
        const v = parseFloat(ev.target.value.replace(',', '.')), ok = Number.isFinite(v) ? Math.max(-999, Math.min(9999, v)) : null;
        if (m.simulador) m.e.tesouro[r] = ok ?? 0; else m.tesouro = ok;
        m.mudou();
      } }))),
    L.map(linha),
    L.length ? h('p', { class: 'fraca', id: 'final' }) : null,
    h('div', { class: 'acoes' },
      h('button', { class: 'b leve', type: 'button', disabled: !castelo, onclick: () => somar({ acao: 'CRIAR', tipo: 'A', merc: false, local: castelo }) }, '+ Criar unidade'),
      h('button', { class: 'b leve', type: 'button', disabled: !feudo, onclick: () => somar({ acao: 'ETN', feudo }) }, '+ Elevar Título'),
      h('button', { class: 'b leve', type: 'button', disabled: !outros.length, onclick: () => somar({ acao: 'TRANSF', valor: '', reino: outros[0] }) }, '+ Transferir Coroas'),
      h('button', { class: 'b leve', type: 'button', disabled: !sair, onclick: () => somar({ acao: 'D', local: sair.local }) }, '+ Dispensar unidade'))];
}

const situacaoDoJuiz = m => h('p', { class: 'juiz', id: 'juiz' }, h('span', {}), h('button', { type: 'button', onclick: () => m.conferir() }, 'Tentar de novo'));

const rotuloFase = e => e.fase === 'encerrada' ? 'partida encerrada' : e.fase === 'ordens' ? 'Fase 2, ordens de movimento' : e.estacao === 'Outono' ? 'Fases 3 e 4, retiradas e atualização' : 'Fase 3, retiradas';
const rotuloTurno = e => `Turno ${e.turno} · ${e.estacao} de ${e.ano}`;

function blocoDeOrdens(m) {
  const e = m.e, out = [];
  if (e.fase === 'encerrada') return [h('p', { class: 'nota' }, 'A partida terminou.')];
  if (e.depostos.includes(m.reino)) return [h('p', { class: 'nota' }, `${m.reino} sofreu Deposição Real: as unidades ficam estacionárias até o fim.`)];
  if (e.fase === 'ordens') {
    if (m.congelado()) return [h('p', { class: 'nota perigo' }, `${m.reino} está congelado pela ONU neste turno: todas as unidades ficam estacionárias e nenhuma ordem vale.`)];
    const us = m.unidades(), n = us.filter(u => m.P.texto(u, m.plano.f2[u.local])).length;
    out.push(h('h2', {}, `Ordens de movimento · ${n} de ${us.length}`));
    if (!us.length) out.push(h('p', {}, 'Este Reino não tem unidades no mapa.'));
    else if (!n) out.push(h('p', { class: 'fraca' }, 'Toque numa unidade sua no mapa e depois no destino, ou escolha a ordem abaixo.'));
    out.push(us.map(u => cartaOrdem(m, u)));
  } else {
    const ps = m.retiradas();
    if (ps.length) out.push(h('h2', {}, 'Fase 3 · Retiradas'), ps.map(p => cartaRetirada(m, p)));
    else if (!m.temFase4()) out.push(h('p', { class: 'nota' }, `${m.reino} não tem unidades em retirada: não precisa mandar nada nesta fase.`));
    if (m.congelado() && e.estacao === 'Outono') out.push(h('p', { class: 'nota perigo' }, `${m.reino} está congelado pela ONU: só valem as retiradas, e nenhuma ordem da Fase 4.`));
    if (m.temFase4()) out.push(blocoFase4(m));
  }
  return out;
}

// ------------------------------------------------------------------ aba Ordens
function painelOrdens() {
  const e = F.e, treino = !atual.partida || F.treino, linhas = F.reino ? F.linhas() : [];
  const out = [h('div', { class: 'topo' },
    seletor('reino', treino ? 'Reino' : 'Seu Reino', F.reino, [{ v: '', t: 'Escolha…' }, ...F.reinos().map(r => ({ v: r, t: r }))], v => { F.reino = v; F.sel = null; F.conf = null; guarda.por('reino', v); salvar(); F.conferir(); desenhar(); if (v) enquadrarReino(F); }),
    treino && !atual.partida ? seletor('treino', 'Posição inicial', F.treino, jogadores(), v => { F.treino = +v; F.plano = planoVazio(); F.reino = ''; trocarPosicao(F, copia(T.inicios[v])); }) : null),
  h('p', { class: 'fase' }, h('b', {}, rotuloTurno(e)), ' · ' + rotuloFase(e)),
  !treino && atual.prazo && !atual.encerrada ? h('p', { class: 'fase' }, 'Prazo: ', h('b', {}, atual.prazo)) : null,
  treino ? h('p', { class: 'nota' }, 'Não há partida em andamento. Este é um treino com a posição inicial: monte ordens à vontade, nada é enviado.') : null];
  if (!F.reino) return [...out, h('p', {}, 'Escolha o seu Reino para ver as suas unidades. A escolha fica só neste aparelho.')];
  out.push(blocoDeOrdens(F));
  const corpo = corpoDoEmail(linhas);
  if (!treino && !atual.encerrada && (linhas.length || F.pronto)) out.push(blocoDeEnvio(linhas, corpo));
  else if (linhas.length) out.push(h('h2', {}, 'Texto das ordens'), h('textarea', { id: 'texto', readonly: true, rows: Math.min(linhas.length + 1, 12), value: corpo }),
    h('div', { class: 'acoes' }, h('button', { class: 'b', type: 'button', onclick: () => copiar(corpo, 'Texto copiado') }, 'Copiar')));
  else if (!treino && !atual.encerrada && podeMandar(F)) out.push(h('h2', {}, 'Mandar as ordens'), marcaPronto(),
    h('p', { class: 'fraca' }, 'Quando houver ordens, o botão para mandar o e-mail aparece aqui.'));
  out.push(situacaoDoJuiz(F));
  if (linhas.length && !treino) out.push(h('div', { class: 'acoes' },
    h('button', { class: 'b leve', type: 'button', onclick: () => { S.passado = []; S.res = null; S.plano = copia(F.plano); trocarPosicao(S, { ...copia(e) }); S.reino = F.reino; irPara('simulador'); } }, 'Testar estas ordens no simulador'),
    h('button', { class: 'b leve', type: 'button', onclick: () => { F.plano = planoVazio(); F.pronto = false; F.sel = null; F.mudou(); } }, 'Apagar tudo')));
  return out;
}
const podeMandar = m => m.e.fase === 'ordens' ? !m.congelado() && m.unidades().length : m.retiradas().length || m.temFase4();
const marcaPronto = () => marcador('pronto', 'Estou PRONTO: se todos os Reinos marcarem, a fase é resolvida sem esperar o prazo', F.pronto, v => { F.pronto = v; salvar(); desenhar(); });
const corpoDoEmail = linhas => [...linhas.map(l => l.t), ...(F.pronto ? ['PRONTO'] : [])].join('\n');

function blocoDeEnvio(linhas, corpo) {
  const assunto = `[Diplomacia] Ordens de ${F.reino} [${atual.etiqueta}]`, q = encodeURIComponent, para = atual.endereco || '';
  const completo = `${corpo}\n\n# Montado no formulário para o ${atual.rotulo}. Não mude o assunto.`;
  const sem = F.e.fase === 'ordens' ? F.unidades().length - linhas.length : F.retiradas().filter(p => !F.plano.ret[p.local]?.acao).length;
  return [h('h2', {}, 'Mandar as ordens'),
    h('textarea', { id: 'texto', readonly: true, rows: Math.min(corpo.split('\n').length + 1, 12), value: corpo, 'aria-label': 'Texto das ordens' }),
    h('p', { class: 'nota perigo', id: 'ruins' }),
    sem ? h('p', { class: 'fraca' }, F.e.fase === 'ordens' ? (sem === 1 ? 'Uma unidade está sem ordem e fica parada.' : `${sem} unidades estão sem ordem e ficam paradas.`) : (sem === 1 ? 'Uma unidade em retirada está sem ordem e será dispensada.' : `${sem} unidades em retirada estão sem ordem e serão dispensadas.`)) : null,
    marcaPronto(),
    h('div', { class: 'acoes' },
      para ? h('a', { class: 'b forte', href: `mailto:${para}?subject=${q(assunto)}&body=${q(completo).replaceAll('%0A', '%0D%0A')}` }, 'Abrir o e-mail pronto') : null,
      h('button', { class: 'b', type: 'button', onclick: () => copiar(completo, 'Ordens copiadas') }, 'Copiar as ordens')),
    para ? h('p', {}, 'Computador: ', h('a', { href: `https://mail.google.com/mail/?view=cm&fs=1&to=${q(para)}&su=${q(assunto)}&body=${q(completo)}`, target: '_blank', rel: 'noopener' }, 'abrir direto no Gmail'), '.') : null,
    h('p', { class: 'nota' }, h('b', {}, 'Antes de enviar, confira o remetente: '), `tem de ser o Gmail do Reino, e não o seu pessoal.${para ? ' O destino é ' + para + '.' : ''} A conferência oficial chega por e-mail em até uma hora. Para mudar as ordens, mande outra mensagem: vale a última recebida até o prazo.`)];
}

// ------------------------------------------------------------------ aba Simulador
const jogadores = () => Object.keys(T.inicios).sort().reverse().map(n => ({ v: n, t: `${n} jogadores` }));

function painelSimulador() {
  const e = S.e, out = [];
  out.push(h('div', { class: 'topo' }, seletor('origem', 'Começar de', '', [{ v: '', t: 'Posição em jogo no simulador' }, ...(atual.partida ? [{ v: 'atual', t: `Partida atual: ${atual.rotulo}` }] : []),
    ...jogadores().map(o => ({ v: o.v, t: `Início com ${o.t}` }))], v => { if (v) recomecar(v); })),
  h('p', { class: 'fase' }, h('b', {}, rotuloTurno(e)), ' · ' + rotuloFase(e)));
  if (S.editando) return [...out, blocoEditar()];
  if (S.res) out.push(blocoResultado(S.res));
  if (e.fase !== 'encerrada') {
    out.push(h('div', { class: 'topo' }, seletor('reino', 'Dar ordens a', S.reino, S.reinos().map(r => { const n = S.linhas(r).length; return { v: r, t: r + (n ? ` (${n})` : '') }; }), v => { S.reino = v; S.sel = null; S.conf = null; S.conferir(); desenhar(); enquadrarReino(S); })));
    out.push(blocoDeOrdens(S));
    out.push(h('div', { class: 'acoes' }, h('button', { class: 'b forte', type: 'button', id: 'resolver', disabled: S.ocupado, onclick: resolver }, S.ocupado ? 'Resolvendo…' : e.fase === 'ordens' ? 'Resolver os movimentos' : e.estacao === 'Outono' ? 'Resolver retiradas e Fase 4' : 'Resolver as retiradas')));
  }
  out.push(situacaoDoJuiz(S), h('div', { class: 'acoes' },
    h('button', { class: 'b leve', type: 'button', disabled: !S.passado.length, onclick: desfazer }, 'Voltar uma fase'),
    h('button', { class: 'b leve', type: 'button', onclick: () => { S.editando = true; S.regiao = null; S.sel = null; desenhar(); $('painel').scrollTop = 0; } }, 'Editar a posição'),
    h('button', { class: 'b leve', type: 'button', onclick: compartilhar }, 'Compartilhar'),
    h('button', { class: 'b leve', type: 'button', onclick: () => { S.plano = planoVazio(); S.sel = null; S.mudou(); } }, 'Apagar as ordens')),
  blocoReinos(), blocoAbrir(),
  h('p', { class: 'nota' }, 'O simulador roda só neste aparelho e não mexe na partida. Ninguém vê o que você testa aqui, a não ser quem receber o seu link.',
    atual.partida ? ' O Tesouro dos outros Reinos é sigiloso: o valor usado é o estimado, e pode ser corrigido na Fase 4.' : ''));
  return out;
}

function recomecar(v) {
  S.passado = []; S.res = null; S.plano = planoVazio(); S.editando = false;
  trocarPosicao(S, copia(v === 'atual' ? atual.partida : T.inicios[v]));
  mapa.abrirVista(S.e.unidades.map(u => u.local));
}

async function resolver() {
  const textos = {};
  for (const r of S.reinos()) { const t = S.texto(r); if (t) textos[r] = t; }
  S.ocupado = true; desenhar();
  try {
    const r = await juiz.chamar('resolver', { estado: S.e, textos });
    S.passado.push({ e: S.e, plano: S.plano, res: S.res });
    if (S.passado.length > 40) S.passado.shift();
    const antes = new Map(S.e.unidades.map(u => [u.local, u.reino]));
    S.res = { turno: rotuloTurno(S.e), fase2: r.fase2, fase3: r.fase3, extratos: r.extratos, donos: Object.fromEntries(antes) };
    S.plano = planoVazio(); S.ocupado = false;
    const reino = S.reino;
    trocarPosicao(S, sanear(r.estado));
    const fila = S.e.retiradas.map(p => p.reino);                       // quem tem retirada a fazer vem primeiro
    S.reino = fila.length && !fila.includes(reino) ? fila[0] : S.reinos().includes(reino) ? reino : S.reino;
    salvar(); desenhar(); $('painel').scrollTop = 0;
  } catch (e) { S.ocupado = false; desenhar(); dizer(juiz.situacao === 'erro' ? window.DIP_DENTRO ? 'O Juiz não carregou. O motivo está escrito abaixo do botão.' : 'O Juiz não carregou. Confira a internet e tente de novo.' : e.message); }
}

function desfazer() {
  const p = S.passado.pop();
  if (!p) return;
  S.plano = p.plano; S.res = p.res; trocarPosicao(S, p.e);
}

const CLASSE = { executada: 'r-executada', impedida: 'r-impedida', anulada: 'r-anulada', 'sem efeito': 'r-sem' };
function blocoResultado(res) {
  const partes = [], fato = t => h('li', { class: 'r-fato' }, t), f2 = res.fase2, f3 = res.fase3;
  const u = (r, tipo, l) => `${nomeReino(r)}: ${T.unidades[tipo].nome} de ${l}`;
  if (f2) {
    const por = {};
    for (const o of f2.ordens) (por[o.reino] ||= []).push(o);
    for (const [r, os] of Object.entries(por)) partes.push(h('h3', {}, bandeira(S, r), r), h('ul', { class: 'res' }, os.map(o => h('li', { class: CLASSE[o.status] || 'r-fato' }, h('code', {}, o.ordem), o.motivo ? ' · ' + o.motivo : ''))));
    const parados = (f2.sem_ordens || []).filter(r => S.reinos().includes(r) && !(S.e.sem_jogador || []).includes(r));
    if (f2.ordens.length && parados.length) partes.push(h('p', {}, `Sem ordens, todas as unidades paradas: ${parados.join(', ')}.`));
    const fatos = [...f2.retiradas_pendentes.map(p => fato(`${u(p.reino, p.tipo, p.local)} foi desalojada e pode ir para ${p.opcoes.join(', ')}`)), ...f2.dispensas_automaticas.map(a => fato(`${a.unidade}: dispensada, ${a.motivo}`)),
      ...(f2.regioes_empate.length ? [fato(`Empate, ninguém entra: ${f2.regioes_empate.join(', ')}`)] : [])];
    if (fatos.length) partes.push(h('h3', {}, 'Desalojamentos'), h('ul', { class: 'res' }, fatos));
    if (!f2.ordens.length) partes.push(h('p', {}, 'Nenhuma ordem: todas as unidades ficaram paradas.'));
  }
  if (f3) {
    const fatos = [...f3.retiradas.map(fato), ...(f3.conquistas || []).map(c => fato(`${c.para} conquista ${S.M.feudos[c.feudo]?.nome || c.feudo}${c.de ? ', que era de ' + c.de : ''}`)), ...(f3.renascimentos || []).map(fato), ...(f3.fase4 || []).map(fato)];
    const n = Object.keys(f3.pilhados || {}).length;
    if (n) fatos.push(fato(`${n} território(s) pilhado(s), hachurado(s) no mapa`));
    if (fatos.length) partes.push(h('h3', {}, 'Fim do turno'), h('ul', { class: 'res' }, fatos));
    const priv = Object.entries(res.extratos || {}).map(([r, l]) => [r, l.filter(x => x.startsWith('Ordem') || x.startsWith('Transfer') || x.startsWith('Recebidas'))]).filter(([, l]) => l.length);
    if (priv.length) partes.push(h('h3', {}, 'Extratos (na partida, só o próprio Reino vê)'), priv.map(([r, l]) => h('ul', { class: 'res' }, l.map(x => fato(`${r}: ${x}`)))));
    if (f3.placar) partes.push(h('h3', {}, 'Classificação final'), h('ul', { class: 'res' }, Object.entries(f3.placar).map(([r, d]) => fato(`${d.posicao ? d.posicao + 'º' : 'fora da disputa'} ${r}: ${num(d.pv)} Pontos de Vitória`))));
  }
  return h('details', { open: true, id: 'resultado' }, h('summary', {}, `Resultado · ${res.turno}`), h('div', {}, partes));
}

function blocoReinos() {
  const corpo = h('div', {}, h('p', { class: 'fraca' }, 'Calculando…'));
  return h('details', { id: 'tabela', ontoggle: async ev => {
    if (!ev.target.open) return;
    try {
      const { reinos } = await juiz.chamar('indicadores', { estado: { ...S.e, donos: S.donos() } });
      const cab = ['Reino', 'Feudos', 'Terr.', 'TN', 'Recr. usado', 'Lim. I/K', 'Merc.', 'Prod./Ano', 'Tesouro'];
      corpo.replaceChildren(h('div', { class: 'rolar' }, h('table', {}, h('thead', {}, h('tr', {}, cab.map(c => h('th', {}, c)))), h('tbody', {}, Object.entries(reinos).filter(([r]) => !S.e.eliminados.includes(r)).map(([r, d]) =>
        h('tr', {}, h('td', {}, bandeira(S, r), r), [d.feudos, d.territorios, num(d.tn), `${num(d.custo_unidades)}/${num(d.recrutamento)}`, `${d.limite_I}/${d.limite_K}`, d.mercenarios, num(d.producao_anual), num(S.e.tesouro[r])].map(c => h('td', {}, String(c)))))))));
    } catch (e) { corpo.replaceChildren(h('p', {}, 'Não consegui calcular: ' + e.message)); }
  } }, h('summary', {}, 'Tabela dos Reinos'), corpo);
}

// ------------------------------------------------------------------ editar a posição
function blocoEditar() {
  const e = S.e, r = S.regiao, M = S.M, mudar = () => { S.usar(e); S.regiao = r; salvar(); desenhar(); };
  const out = [h('h2', {}, 'Editar a posição'), h('p', { class: 'fraca' }, 'Toque numa região do mapa para pôr, trocar ou tirar uma unidade, mudar o dono do Feudo ou o Castelo.')];
  if (r) {
    const u = S.P.em.get(r), t = M.territorios[r], reinos = [{ v: '-', t: 'Nenhuma' }, ...S.reinos().map(x => ({ v: x, t: x })), { v: '', t: 'Neutra' }];
    const tipos = TIPOS.filter(x => T.unidades[x].meio === 'mar' ? !t || t.costeiro : t);
    const por = n => { const i = e.unidades.findIndex(x => x.local === r), v = { reino: S.reino, tipo: tipos[0], local: r, merc: false, passagem: false, ...u, ...n }; if (i >= 0) e.unidades[i] = v; else e.unidades.push(v); mudar(); };
    out.push(h('section', { class: 'carta sel' }, h('b', {}, onde(S, r)), h('div', { class: 'campos' },
      seletor('ed-dono', 'Unidade de', u ? u.reino ?? '' : '-', reinos, v => { if (v === '-') { e.unidades = e.unidades.filter(x => x.local !== r); mudar(); } else por({ reino: v || null, ...(v ? {} : { merc: false, passagem: false }) }); }),
      u ? seletor('ed-tipo', 'Tipo', u.tipo, tipos.map(x => ({ v: x, t: T.unidades[x].nome })), v => por({ tipo: v })) : null,
      u && u.reino !== null ? h('div', { class: 'larga' }, marcador('ed-merc', 'Mercenária', u.merc, v => por({ merc: v }))) : null,
      u && u.reino !== null && t ? h('div', { class: 'larga' }, marcador('ed-pas', 'de Passagem', u.passagem, v => por({ passagem: v }))) : null,
      t ? seletor('ed-feudo', `Feudo ${M.feudos[t.feudo].nome} é de`, e.donos[t.feudo] ?? '', [{ v: '', t: 'Neutro' }, ...S.reinos().map(x => ({ v: x, t: x }))], v => { e.donos[t.feudo] = v || null; mudar(); }) : null,
      t ? seletor('ed-nivel', 'Castelo do Feudo', e.niveis[t.feudo], T.niveis.map((n, i) => ({ v: i, t: n.castelo })), v => { e.niveis[t.feudo] = +v; mudar(); }) : null)));
  }
  out.push(h('div', { class: 'topo' },
    h('label', {}, h('span', {}, 'Turno'), h('input', { type: 'number', id: 'ed-turno', min: 1, max: 60, value: e.turno, onchange: ev => { e.turno = Math.min(60, Math.max(1, Math.trunc(+ev.target.value) || 1)); e.estacao = e.turno % 2 ? 'Primavera' : 'Outono'; e.ano = T.inicios[6].ano + Math.floor((e.turno - 1) / 2); recomecarFase(e); mudar(); } }))),
  h('h3', {}, 'Tesouro de cada Reino (Coroas)'), h('div', { class: 'campos' }, S.reinos().map(x => h('label', {}, h('span', {}, x), h('input', { type: 'text', inputmode: 'decimal', id: 'ed-t-' + x, value: num(e.tesouro[x]), onchange: ev => { e.tesouro[x] = parseFloat(ev.target.value.replace(',', '.')) || 0; mudar(); } })))),
  h('div', { class: 'acoes' }, h('button', { class: 'b forte', type: 'button', onclick: () => { S.editando = false; S.regiao = null; S.res = null; S.plano = planoVazio(); recomecarFase(e); S.usar(e); salvar(); desenhar(); } }, 'Pronto, dar ordens')));
  return out;
}
function recomecarFase(e) { e.fase = 'ordens'; e.retiradas = []; e.regioes_empate = []; e.pilhados = {}; if (e.turnos_total && e.turno > e.turnos_total) e.turnos_total = 0; }

// ------------------------------------------------------------------ compartilhar um cenário
async function compartilhar() {
  const codigo = await empacotar({ v: 1, e: S.e, p: S.plano, r: S.reino });
  // dentro de outra página, ou aberto de um arquivo, o endereço não serve para mais ninguém: vai só o código
  if (window.self !== window.top || !location.protocol.startsWith('http')) return copiar(codigo, 'Código do cenário copiado');
  const link = location.href.split('#')[0] + '#s=' + codigo;
  if (navigator.share) { try { await navigator.share({ title: 'Cenário de Diplomacia', url: link }); return; } catch (e) { if (e.name === 'AbortError') return; } }
  copiar(link, 'Link do cenário copiado');
}
function blocoAbrir() {
  const campo = h('input', { type: 'text', id: 'codigo', placeholder: 'Cole aqui o link recebido', autocomplete: 'off' });
  return h('details', { id: 'abrir' }, h('summary', {}, 'Abrir um cenário recebido'), h('div', {}, h('label', {}, h('span', {}, 'Link ou código'), campo),
    h('div', { class: 'acoes' }, h('button', { class: 'b', type: 'button', onclick: () => abrirCenario(campo.value) }, 'Abrir'))));
}
async function abrirCenario(txt) {
  try {
    const d = await desempacotar(txt.trim().split('#s=').pop()), e = sanear(d.e);
    S.passado = []; S.res = null; S.editando = false; S.plano = sanearPlano(d.p, e);
    trocarPosicao(S, e);
    if (S.reinos().includes(d.r)) S.reino = d.r;
    irPara('simulador'); mapa.abrirVista(e.unidades.map(u => u.local)); dizer('Cenário aberto');
    return true;
  } catch { dizer('Não consegui abrir: o link parece cortado.'); return false; }
}

// ------------------------------------------------------------------ mapa e toque
function setas(m) {
  const out = [], e = m.e;
  if (m === S && S.res && !Object.keys(S.plano.f2).length && !Object.keys(S.plano.ret).length) {
    for (const x of S.res.fase2?.movimentos || []) out.push({ tipo: 'M', de: x.de, para: x.para, reino: S.res.donos[x.de] ?? null });
    for (const x of S.res.fase2?.tentativas || []) out.push({ tipo: 'M', de: x.de, para: x.para, reino: x.reino, falhou: true });
    return out;
  }
  if (e.fase === 'ordens') for (const u of e.unidades) {
    const o = m.plano.f2[u.local];
    if (!o || u.reino === null || (m === F && u.reino !== F.reino)) continue;
    if (o.acao === 'M' && o.destino) out.push({ tipo: 'M', de: u.local, para: o.destino, reino: u.reino });
    if ((o.acao === 'S' || o.acao === 'C') && o.alvo && typeof o.alvoDestino === 'string') out.push({ tipo: o.acao, de: u.local, para: o.alvoDestino || o.alvo, reino: u.reino, entre: o.alvoDestino ? [o.alvo, o.alvoDestino] : null });
  }
  for (const p of e.fase === 'retiradas' ? e.retiradas : []) { const o = m.plano.ret[p.local]; if (o?.acao === 'M' && o.destino && (m === S || p.reino === F.reino)) out.push({ tipo: 'M', de: p.local, para: o.destino, reino: p.reino }); }
  return out;
}

function destinosDoToque(m) {
  const u = m.sel && m.e.fase === 'ordens' ? m.P.em.get(m.sel) : null, out = new Set();
  if (m.e.fase === 'retiradas' && m.sel) for (const r of m.e.retiradas.find(p => p.local === m.sel)?.opcoes || []) out.add(r);
  if (!u) return out;
  const o = m.plano.f2[m.sel] || {};
  if (!o.acao || (o.acao === 'M' && !o.destino)) { const d = m.P.destinos(u); for (const r of [...d.perto, ...d.longe]) out.add(r); }
  if (o.acao === 'S' || o.acao === 'C') {
    const lista = o.acao === 'S' ? m.P.suportes(u) : m.P.comboios(u), x = lista.find(k => k.u.local === o.alvo);
    if (!x) for (const k of lista) out.add(k.u.local); else if (x.acoes.length > 1) for (const r of x.acoes) out.add(r || o.alvo);
  }
  return out;
}

function tocar(r) {
  const m = mesa();
  if (!m.e) return;
  m.info = r;
  if (m === S && S.editando) { S.regiao = r; return desenhar(); }
  if (!r) { m.sel = null; return desenhar(); }
  if (m.e.fase === 'retiradas') {
    if (m.sel && destinosDoToque(m).has(r)) { m.plano.ret[m.sel] = { acao: 'M', destino: r }; return m.mudou(); }
    const p = m.e.retiradas.find(k => k.local === r && (m === S || k.reino === m.reino));
    if (p) { if (m.reino !== p.reino) { m.reino = p.reino; m.conf = null; m.conferir(); } return escolherUnidade(m, r, true); }
    m.sel = null; return desenhar();
  }
  const alvo = m.P.em.get(r), minha = alvo && m.P.obedece(alvo) && (m === S ? !m.e.eliminados.includes(alvo.reino) : alvo.reino === m.reino);
  const u = m.sel ? m.P.em.get(m.sel) : null, op = destinosDoToque(m), o = u ? m.plano.f2[m.sel] || {} : null;
  if (u && r !== m.sel && op.has(r)) {
    if (o.acao === 'S' || o.acao === 'C') {
      if (o.alvo) { m.plano.f2[m.sel] = { ...o, alvoDestino: r === o.alvo ? '' : r }; return m.mudou(); }
      return apoiar(m, u, r);
    }
    // região vizinha com outra unidade do mesmo Reino: o toque quer dizer "agora esta aqui", não "entrar nela"
    if (!(alvo && alvo.reino === u.reino && !o.acao)) { m.plano.f2[m.sel] = { acao: 'M', destino: r }; return m.mudou(); }
  }
  if (minha && !(m === F && !F.reino)) {
    if (m.reino !== alvo.reino) { m.reino = alvo.reino; m.conf = null; m.conferir(); }
    return escolherUnidade(m, r, true);
  }
  m.sel = null; desenhar();
}

function legenda(m) {
  if (m.sel && destinosDoToque(m).size) {
    const o = m.plano.f2[m.sel] || {};
    return m.e.fase === 'retiradas' ? `${m.sel}: toque para onde a unidade se retira` : o.acao === 'S' ? (o.alvo ? `${m.sel}: toque no que ela apoia` : `${m.sel}: toque em quem recebe o Suporte`) : o.acao === 'C' ? (o.alvo ? `${m.sel}: toque no destino do comboio` : `${m.sel}: toque em quem vai no comboio`) : `${m.sel}: toque no destino`;
  }
  const r = m.info;
  if (!r || !(r in m.M.territorios || r in m.M.mares)) return '';
  const u = m.P.em.get(r), t = m.M.territorios[r], dono = t && m.donos()[t.feudo], p = m.e.fase === 'retiradas' && m.e.retiradas.find(k => k.local === r);
  return [onde(m, r), t ? `${t.castelo ? T.niveis[m.e.niveis[t.feudo]].castelo + ', ' : ''}${dono ? 'de ' + dono : 'neutro'}` : '', u ? `${nomeUnidade(u)} ${u.reino ? 'de ' + u.reino : 'neutra'}` : '', p ? `${nomeUnidade(p)} de ${p.reino} em retirada` : ''].filter(Boolean).join(' · ');
}

function enquadrarReino(m) {
  const r = m.reino;
  mapa.enquadrar([...m.unidades(r).map(u => u.local), ...Object.entries(m.M.feudos).filter(([f]) => m.donos()[f] === r).map(([, d]) => d.castelo)]);
}

async function trocarPosicao(m, estado) {
  m.usar(estado);
  salvar();
  desenhar();
}

// ------------------------------------------------------------------ desenhar tudo
let abrindo = '';
async function garantirMapa(pasta) {
  if (mapa.pasta === pasta || abrindo === pasta) return;
  abrindo = pasta; $('carregando').hidden = false; $('carregando').textContent = 'Abrindo o mapa…';
  try {
    await mapa.abrir(pasta);
    if (abrindo !== pasta) return;
    $('carregando').hidden = true; abrindo = '';
    const m = mesa();
    if (m.reino && m === F) enquadrarReino(m); else mapa.abrirVista(m.e.unidades.map(u => u.local));
    desenhar();
  } catch { abrindo = ''; $('carregando').textContent = 'O mapa não abriu. Confira a internet e recarregue a página; as ordens abaixo funcionam sem ele.'; }
}

function desenhar() {
  const m = mesa();
  if (!m.e) return;
  garantirMapa(m.e.mapa || 'mapa');
  const ativo = document.activeElement, digitando = ativo?.id && ativo.matches('input[type=text],input[type=number]') ? { v: ativo.value, a: ativo.selectionStart } : null;
  const painel = $('painel'), rola = painel.scrollTop, foco = ativo?.id, abertos = [...painel.querySelectorAll('details[open]')].map(d => d.id);
  painel.replaceChildren(...(aba === 'ordens' ? painelOrdens() : painelSimulador()).flat(4).filter(Boolean));
  painel.setAttribute('aria-labelledby', 'aba-' + aba);
  for (const id of abertos) if (id && id !== 'resultado') { const d = $(id); if (d) d.open = true; }
  painel.scrollTop = rola;
  pintar(m);
  if (foco && foco !== 'painel') {
    const el = $(foco);
    el?.focus({ preventScroll: true });
    if (el && digitando) { el.value = digitando.v; try { el.setSelectionRange(digitando.a, digitando.a); } catch { /* campo de número */ } }
  }
  for (const a of ['ordens', 'simulador']) $('aba-' + a).setAttribute('aria-selected', String(a === aba));
  $('legenda').textContent = legenda(m);
  const donos = m === S && S.editando ? m.e.donos : m.donos();
  if (mapa.pasta === (m.e.mapa || 'mapa')) mapa.mostrar({ estado: { ...m.e, donos }, setas: setas(m), opcoes: m === S && S.editando ? new Set() : destinosDoToque(m), selecao: m === S && S.editando ? S.regiao : m.sel, pilhados: m.P.pilhados(donos), desalojadas: m.e.fase === 'retiradas' ? m.e.retiradas : [] });
}

function irPara(nova, semHistorico) {
  if (nova === 'simulador' && !S.e) recomecar(atual.partida ? 'atual' : '6');
  aba = nova;
  if (!semHistorico) try { history.replaceState(null, '', '#' + nova); } catch { /* página incorporada */ }
  desenhar();
  $('painel').scrollTop = 0;
}

async function comecar() {
  const pegar = async (arq, modo) => { const d = window.DIP_DENTRO?.[arq]; if (d) return d; const r = await fetch(arq, { cache: modo }); if (!r.ok) throw new Error(arq); return r.json(); };
  try {
    T = await pegar('tabelas.json', 'no-cache');
  } catch { $('painel').replaceChildren(h('p', { class: 'nota perigo' }, 'A página não carregou. Confira a internet e recarregue.')); return; }
  atual = await pegar('atual.json', 'no-cache').catch(() => atual);
  mapa = new Mapa($('mapa'), T, tocar);
  juiz.avisar = () => pintar(mesa());
  $('z-mais').onclick = () => mapa.ampliar(1.5);
  $('z-menos').onclick = () => mapa.ampliar(1 / 1.5);
  $('z-tudo').onclick = () => mapa.enquadrar();
  $('z-alto').onclick = () => $('area-mapa').classList.toggle('alto');
  $('aba-ordens').onclick = () => irPara('ordens');
  $('aba-simulador').onclick = () => irPara('simulador');

  // formulário: retoma o rascunho só se ainda for da mesma fase
  const r = guarda.ler('ordens') || {};
  F.treino = atual.partida ? 0 : (r.treino in T.inicios ? r.treino : 6);
  const fase = F.treino ? `treino${F.treino}` : atual.etiqueta;
  F.reino = r.reino || guarda.ler('reino') || '';
  F.usar(copia(atual.partida || T.inicios[F.treino]));
  if (r.fase === fase) { F.plano = sanearPlano(r.plano, F.e); F.tesouro = Number.isFinite(r.tesouro) ? r.tesouro : null; F.pronto = !!r.pronto && !F.treino; }
  if (F.reino && F.linhas().length) F.conferir();

  const s = guarda.ler('simulador');
  if (s?.e) try {
    const e = sanear(s.e);
    S.plano = sanearPlano(s.plano, e); S.passado = Array.isArray(s.passado) ? s.passado : []; S.res = s.res || null; S.reino = s.reino || ''; S.usar(e);
  } catch { S.e = null; }

  const rota = () => { const t = location.hash; if (t.startsWith('#s=')) abrirCenario(t).then(ok => ok || irPara('simulador')); else irPara(t === '#simulador' ? 'simulador' : 'ordens', true); };
  window.addEventListener('hashchange', rota);
  rota();
}
comecar();
