// O que cada unidade pode fazer e como a ordem é escrita. Só dados, sem tela: o teste testes/test_formulario.py
// roda este arquivo no Node e confere com o Juiz que toda ordem oferecida pelo formulário é aceita pelas regras.

export const ACOES = { E: 'Ficar onde está', M: 'Mover ou atacar', S: 'Dar Suporte', C: 'Oferecer comboio' };

export class Posicao {
  // T: tabelas.json; e: estado público (ou simulado)
  constructor(T, e) {
    this.T = T;
    this.e = e;
    this.M = T.mapas[e.mapa || 'mapa'];
    this.em = new Map(e.unidades.map(u => [u.local, u]));
  }

  meio(u) { return this.T.unidades[u.tipo].meio; }
  ehMar(r) { return r in this.M.mares; }
  costeiro(r) { return !!this.M.territorios[r]?.costeiro; }
  feudoDe(r) { return this.M.territorios[r]?.feudo; }
  vizinhos(u) { return (this.meio(u) === 'mar' ? this.M.nau : this.M.exercito)[u.local] || []; }
  // unidade que recebe ordens: tem dono, e o dono não foi deposto
  obedece(u) { return u.reino !== null && !this.e.depostos.includes(u.reino); }

  nome(r) {
    const t = this.M.territorios[r];
    return t ? `${this.M.feudos[t.feudo].nome} ${t.numero}` : (this.M.mares[r] || r);
  }

  // mares com Nau que pode oferecer comboio
  frota() {
    this._frota ||= new Set(this.e.unidades.filter(u => u.tipo === 'N' && this.ehMar(u.local) && this.obedece(u)).map(u => u.local));
    return this._frota;
  }

  // mares da frota alcançados a partir de uma região, seguindo as correntes
  _mares(origem, frota = this.frota()) {
    const vistos = new Set((this.M.nau[origem] || []).filter(m => frota.has(m)));
    const fila = [...vistos];
    while (fila.length) for (const v of this.M.nau[fila.pop()] || []) if (frota.has(v) && !vistos.has(v)) { vistos.add(v); fila.push(v); }
    return vistos;
  }

  // costas aonde a unidade só chega (ou também chega) por comboio, com as Naus que estão no mar agora
  porComboio(u) {
    if (this.meio(u) !== 'terra' || !this.costeiro(u.local) || !this.obedece(u)) return [];
    const out = new Set();
    for (const m of this._mares(u.local)) for (const r of this.M.nau[m] || []) if (this.costeiro(r) && r !== u.local) out.add(r);
    return [...out].sort();
  }

  destinos(u) {
    const perto = [...this.vizinhos(u)].sort(), longe = this.porComboio(u).filter(r => !perto.includes(r));
    return { perto, longe };
  }

  // Reinos de outros jogadores cujas Naus podem levar a unidade a um destino que também se alcança por terra
  viaC(u, destino) {
    if (this.meio(u) !== 'terra' || !this.vizinhos(u).includes(destino) || !this.porComboio(u).includes(destino)) return [];
    const donos = new Set([...this._mares(u.local)].map(m => this.em.get(m).reino).filter(r => r !== u.reino));
    return [...donos].sort();
  }

  // [{u, acoes: ['' (manter) ou destino]}]: o que a unidade pode apoiar
  suportes(s) {
    const alcance = new Set(this.vizinhos(s)), out = [];
    for (const u of this.e.unidades) {
      if (u === s || u.local === s.local) continue;
      const acoes = alcance.has(u.local) ? [''] : [];
      if (this.obedece(u)) {
        const d = this.destinos(u);
        for (const r of [...d.perto, ...d.longe]) if (alcance.has(r) && r !== s.local) acoes.push(r);
      }
      if (acoes.length) out.push({ u, acoes });
    }
    return out;
  }

  // [{u, acoes: [destino]}]: quem a Nau pode ajudar a levar, e para onde
  comboios(n) {
    if (n.tipo !== 'N' || !this.ehMar(n.local) || !this.obedece(n)) return [];
    const depois = new Set([n.local]), fila = [n.local], frota = this.frota();
    while (fila.length) for (const v of this.M.nau[fila.pop()] || []) if (frota.has(v) && !depois.has(v)) { depois.add(v); fila.push(v); }
    const costas = new Set();
    for (const m of depois) for (const r of this.M.nau[m] || []) if (this.costeiro(r)) costas.add(r);
    const out = [];
    for (const u of this.e.unidades) {
      if (this.meio(u) !== 'terra' || !this.costeiro(u.local) || !this.obedece(u) || !this._mares(u.local).has(n.local)) continue;
      const acoes = [...costas].filter(r => r !== u.local).sort();
      if (acoes.length) out.push({ u, acoes });
    }
    return out;
  }

  acoes(u) {
    const out = ['E', 'M'];
    if (this.suportes(u).length) out.push('S');
    if (this.comboios(u).length) out.push('C');
    return out;
  }

  // ---------------------------------------------------------------- texto da ordem
  _alvo(u, reino, destino) {
    const dono = u.reino === reino ? '' : `${u.reino || 'Neutro'} `;
    return `${u.tipo}${u.merc ? ' M' : ''} ${dono}${u.local}${destino ? '-' + destino : ''}`;
  }

  // o: {acao, destino, passagem, viaC, alvo, alvoDestino, cancelar}; devolve '' se a ordem está incompleta
  // alvoDestino: região aonde vai a unidade apoiada, '' para ela se manter, null se ainda não foi escolhido
  texto(u, o) {
    if (!o || !o.acao) return '';
    const quem = `${u.tipo}${u.merc ? ' M' : ''} ${u.local}`;
    const canc = o.cancelar && u.passagem ? ' (Cancelar Passagem)' : '';
    if (o.acao === 'E') return `${quem} E${canc}`;
    if (o.acao === 'M') return o.destino ? `${quem}-${o.destino}${o.passagem ? ' (Passagem)' : ''}${o.viaC ? ' Via C ' + o.viaC : ''}` : '';
    const alvo = this.em.get(o.alvo);
    if (!alvo) return '';
    if (o.acao === 'S') return typeof o.alvoDestino === 'string' ? `${quem} S ${this._alvo(alvo, u.reino, o.alvoDestino)}${canc}` : '';
    if (o.acao === 'C') return o.alvoDestino ? `${quem} C ${this._alvo(alvo, u.reino, o.alvoDestino)}${canc}` : '';
    return '';
  }

  // retirada: o = {acao: 'M'|'D', destino, passagem}
  textoRetirada(p, o) {
    if (!o || !o.acao) return '';
    const quem = `${p.tipo}${p.merc ? ' M' : ''} ${p.local}`;
    if (o.acao === 'D') return `${quem} D`;
    return o.destino ? `${quem}-${o.destino}${o.passagem ? ' (Passagem)' : ''}` : '';
  }

  // Fase 4: o = {acao: 'CRIAR', tipo, merc, local} | {acao: 'ETN', feudo} | {acao: 'D', local} | {acao: 'TRANSF', valor, reino}
  textoFase4(o) {
    if (o.acao === 'CRIAR') return o.tipo && o.local ? `${o.tipo}${o.merc ? ' M' : ''} ${o.local}` : '';
    if (o.acao === 'ETN') return o.feudo ? `ETN ${o.feudo}` : '';
    if (o.acao === 'D') { const u = this.em.get(o.local); return u ? `${u.tipo}${u.merc ? ' M' : ''} ${u.local} D` : ''; }
    if (o.acao === 'TRANSF') {
      const v = Number(String(o.valor).replace(',', '.'));
      return v > 0 && o.reino ? `Transferir ${String(v).replace('.', ',')} Coroas a ${o.reino}` : '';
    }
    return '';
  }

  // o Feudo de um Castelo que muda de mãos nesta mesma Fase 4 já conta: quem termina a Fase 3 no Castelo é o novo dono
  donoNaFase4(f) {
    const u = this.em.get(this.M.feudos[f].castelo);
    return u && u.reino && !u.passagem ? u.reino : this.e.donos[f];
  }

  castelosLivres(reino, retiradas = []) {
    return Object.entries(this.M.feudos).filter(([f, d]) => this.donoNaFase4(f) === reino && !this.em.has(d.castelo)
      && !retiradas.includes(d.castelo)).map(([, d]) => d.castelo).sort();
  }

  feudosElevaveis(reino) {
    return Object.keys(this.M.feudos).filter(f => this.donoNaFase4(f) === reino && this.e.niveis[f] + 1 < this.T.niveis.length).sort();
  }
}

// ------------------------------------------------------------------ cenário em link
const paraB64 = b => btoa(Array.from(b, x => String.fromCharCode(x)).join('')).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const deB64 = s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
const passar = async (dados, fluxo) => new Uint8Array(await new Response(new Blob([dados]).stream().pipeThrough(fluxo)).arrayBuffer());

export async function empacotar(obj) {
  const dados = new TextEncoder().encode(JSON.stringify(obj));
  try {
    return 'z' + paraB64(await passar(dados, new CompressionStream('deflate-raw')));
  } catch {
    return 'j' + paraB64(dados);                       // navegador antigo: sem compressão, link mais longo
  }
}

export async function desempacotar(txt) {
  const dados = deB64(txt.slice(1));
  const cru = txt[0] === 'z' ? await passar(dados, new DecompressionStream('deflate-raw')) : dados;
  if (cru.length > 400000) throw new Error('cenário grande demais');
  return JSON.parse(new TextDecoder().decode(cru));
}
