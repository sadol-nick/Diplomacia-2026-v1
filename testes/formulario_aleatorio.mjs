// Usado por test_formulario.py: para cada posição recebida, escolhe ao acaso ordens entre as que o formulário oferece
// e devolve o texto de cada Reino, do jeito que iria no e-mail.
import { readFileSync } from 'node:fs';
import { Posicao, empacotar, desempacotar } from '../pagina/jogar/ordens.js';

let s = 1;
const sorte = n => { s = (s * 1103515245 + 12345) % 2147483648; return Math.floor(s / 65536) % n; };
const um = v => v[sorte(v.length)];
const { tabelas, casos } = JSON.parse(readFileSync(0, 'utf-8'));
const saida = [];
for (const [i, e] of casos.entries()) {
  s = i + 7;
  const P = new Posicao(tabelas, e), textos = {}, conta = {};
  const por = (r, t) => { if (!t) throw new Error('ordem incompleta'); (textos[r] ||= []).push(t); };
  if (e.fase === 'ordens') {
    for (const u of e.unidades) {
      if (!P.obedece(u)) continue;
      const a = um(P.acoes(u)), o = { acao: a, cancelar: sorte(2) === 1 };
      if (a === 'M') {
        const d = P.destinos(u), todos = [...d.perto, ...d.longe];
        if (!todos.length) continue;
        o.destino = um(todos);
        o.passagem = sorte(6) === 0;
        const v = P.viaC(u, o.destino);
        if (v.length && sorte(2)) o.viaC = um(v);
      } else if (a !== 'E') {
        const c = um(a === 'S' ? P.suportes(u) : P.comboios(u));
        o.alvo = c.u.local;
        o.alvoDestino = um(c.acoes);
      }
      conta[a] = (conta[a] || 0) + 1;
      por(u.reino, P.texto(u, o));
    }
  } else {
    for (const p of e.retiradas) por(p.reino, P.textoRetirada(p, sorte(4) ? { acao: 'M', destino: um(p.opcoes) } : { acao: 'D' }));
    if (e.estacao === 'Outono') for (const r of Object.keys(P.M.reinos)) {
      if (e.eliminados.includes(r) || e.depostos.includes(r)) continue;
      const livres = P.castelosLivres(r), elev = P.feudosElevaveis(r), suas = e.unidades.filter(u => u.reino === r);
      if (livres.length) { const l = um(livres), t = P.costeiro(l) ? 'ANIK' : 'AIK'; por(r, P.textoFase4({ acao: 'CRIAR', tipo: um([...t]), merc: !sorte(3), local: l })); }
      if (elev.length) por(r, P.textoFase4({ acao: 'ETN', feudo: um(elev) }));
      if (suas.length && !sorte(3)) por(r, P.textoFase4({ acao: 'D', local: um(suas).local }));
      const outros = Object.keys(P.M.reinos).filter(x => x !== r && !e.eliminados.includes(x) && !e.depostos.includes(x));
      if (outros.length) por(r, P.textoFase4({ acao: 'TRANSF', valor: um(['1', '2,5', 3]), reino: um(outros) }));
    }
  }
  const volta = await desempacotar(await empacotar(e));
  const recursos = Object.fromEntries(Object.keys(P.M.reinos).map(r => [r, P.recursos(r)]));
  saida.push({ textos, conta, recursos, donos: P.donosPrevistos({}), pilhados: P.pilhados(P.donosPrevistos({})), link: JSON.stringify(volta) === JSON.stringify(e) });
}
process.stdout.write(JSON.stringify(saida));
