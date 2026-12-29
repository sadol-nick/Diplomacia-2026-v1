// Fala com o Juiz (juiz_worker.js). Carrega na primeira vez que alguém precisa e responde por promessa.
// DIP_DENTRO existe só na versão em um arquivo (ferramentas/pagina_unica.py): traz tudo o que a página normalmente busca.
const DENTRO = window.DIP_DENTRO;
const FONTES = window.DIP_PYODIDE || ['https://cdn.jsdelivr.net/npm/pyodide@0.27.8/', 'https://unpkg.com/pyodide@0.27.8/', 'https://cdn.jsdelivr.net/pyodide/v0.27.8/full/'];

let obra = null, pronta = null, n = 0, naPagina = false;
const espera = new Map();

function mandar(msg) {
  return new Promise((ok, no) => { const id = ++n; espera.set(id, { ok, no }); obra.postMessage({ ...msg, id }); });
}

// Versão em um arquivo: o Python vem junto (gzip em base64), porque leitores de arquivo do celular costumam bloquear a internet.
let aberto = null;
function abrirPython() {
  return aberto ??= Promise.all(Object.entries(DENTRO.pyodide).map(async ([nome, b64]) => {
    const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
    return [nome, await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()];
  })).then(l => {
    const a = Object.fromEntries(l), texto = nome => new TextDecoder().decode(a[nome]);
    const codigo = texto('pyodide.js') + '\n' + texto('pyodide.asm.js') + '\n';
    delete a['pyodide.js']; delete a['pyodide.asm.js'];
    return { codigo, arquivos: a };
  });
}
// onde o aparelho não deixa criar um Worker, o Juiz roda na própria página: a tela para por uns segundos, mas funciona
function obraNaPagina(codigo) {
  const canal = { postMessage: data => ouvir({ data }), get loadPyodide() { return window.loadPyodide; } };
  if (!window.loadPyodide) { const s = document.createElement('script'); s.textContent = codigo; document.head.append(s); }
  new Function('self', DENTRO['juiz_worker.js'])(canal);
  return { postMessage: data => canal.onmessage({ data }), terminate() {} };
}
const ouvir = ({ data }) => { const p = espera.get(data.id); espera.delete(data.id); if (p) 'erro' in data ? p.no(new Error(data.erro)) : p.ok(data.ok); };
const caiu = msg => { for (const p of espera.values()) p.no(new Error(msg)); espera.clear(); };

async function comecar() {
  let extra = {};
  if (DENTRO) {
    const { codigo, arquivos } = await abrirPython();
    extra = { arquivos };
    obra = naPagina ? obraNaPagina(codigo) : new Worker(URL.createObjectURL(new Blob([codigo, DENTRO['juiz_worker.js']], { type: 'text/javascript' })));
  } else obra = new Worker(new URL('juiz_worker.js', import.meta.url));
  if (!naPagina) { obra.onmessage = ouvir; obra.onerror = e => caiu(e.message || 'o Juiz parou'); }
  await mandar({ iniciar: true, fontes: FONTES, pacote: DENTRO ? DENTRO['juiz.json'] : new URL('juiz.json', import.meta.url).href, ...extra });
}
function noPrazo(p) {
  let t; const limite = new Promise((_, no) => { t = setTimeout(() => no(new Error('demorou demais')), 90000); });
  return Promise.race([p, limite]).finally(() => clearTimeout(t));
}

export const juiz = {
  situacao: 'parado',                                   // parado | carregando | pronto | erro
  avisar: () => {},
  ligar() {
    if (pronta) return pronta;
    this.situacao = 'carregando'; this.avisar();
    pronta = noPrazo(comecar())
      .catch(e => { if (!DENTRO || naPagina) throw e; obra?.terminate(); naPagina = true; return noPrazo(comecar()); })
      .then(() => { this.situacao = 'pronto'; this.avisar(); })
      .catch(e => { obra?.terminate(); pronta = null; this.situacao = 'erro'; this.erro = e.message; this.avisar(); throw e; });
    return pronta;
  },
  async chamar(nome, dados) {
    await this.ligar();
    const r = JSON.parse(await mandar({ nome, dados: JSON.stringify(dados) }));
    if ('erro' in r) throw new Error(r.erro);
    return r.ok;
  },
};
