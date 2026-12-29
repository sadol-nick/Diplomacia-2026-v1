// O Juiz: o mesmo programa em Python que resolve a partida, rodando no aparelho do jogador (Pyodide), fora da tela.
let chamar = null;

async function baixar(url) {
  const r = await fetch(url, { cache: 'no-cache' });
  if (!r.ok) throw new Error('juiz.json ' + r.status);
  return r.json();
}

const TIPOS = { wasm: 'application/wasm', json: 'application/json' };

async function iniciar(fontes, pacote, arquivos) {
  let erro;
  if (arquivos) {                                       // versão em um arquivo: nada é buscado na internet
    const original = globalThis.fetch;
    globalThis.fetch = (url, ...r) => {
      const nome = String(url?.url || url).split('/').pop(), dados = arquivos[nome];
      return dados ? Promise.resolve(new Response(dados, { headers: { 'Content-Type': TIPOS[nome.split('.').pop()] || 'application/octet-stream' } })) : original(url, ...r);
    };
    fontes = ['https://dentro.invalid/'];
  }
  for (const base of fontes) {
    try {
      if (!arquivos) importScripts(base + 'pyodide.js');
      const py = await self.loadPyodide({ indexURL: base });
      const textos = typeof pacote === 'string' ? await baixar(pacote) : pacote;
      for (const [nome, texto] of Object.entries(textos)) {
        const c = '/jogo/' + nome;
        py.FS.mkdirTree(c.slice(0, c.lastIndexOf('/')));
        py.FS.writeFile(c, texto);
      }
      py.runPython("import sys\nsys.path.insert(0, '/jogo')");
      chamar = py.pyimport('motor.navegador').chamar;
      return;
    } catch (e) { erro = e; }
  }
  throw erro;
}

self.onmessage = async ({ data }) => {
  try {
    if (data.iniciar) { await iniciar(data.fontes, data.pacote, data.arquivos); self.postMessage({ id: data.id, ok: true }); return; }
    self.postMessage({ id: data.id, ok: chamar(data.nome, data.dados) });
  } catch (e) { self.postMessage({ id: data.id, erro: String(e?.message || e) }); }
};
