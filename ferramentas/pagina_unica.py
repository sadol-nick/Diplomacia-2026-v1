"""Junta o simulador em um só arquivo .html, que abre no navegador sem precisar do site (celular ou computador).

    python ferramentas/pagina_unica.py [saida.html]

Abre em modo de treino, com as posições iniciais. O Python (Pyodide) vai junto, então funciona sem internet. Ele é lido da pasta
do pacote npm pyodide 0.27.8, indicada em DIP_PYODIDE_PASTA; se faltar, é baixado do registro do npm e conferido.
"""
import base64
import gzip
import hashlib
import io
import json
import os
import re
import sys
import tarfile
import tempfile
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from motor import site                                      # noqa: E402
from motor.dados import carregar_regras                      # noqa: E402


def _ler(pasta, nome, modo='r'):
    with open(os.path.join(pasta, nome), modo, **({} if 'b' in modo else {'encoding': 'utf-8'})) as fh:
        return fh.read()


def _modulo(fonte):
    """Módulo vira função que devolve o que ele exporta, para um não esbarrar nos nomes do outro."""
    nomes = re.findall(r'^export (?:async )?(?:const|class|function) (\w+)', fonte, flags=re.M)
    corpo = re.sub(r'^export ', '', fonte, flags=re.M).replace('import.meta.url', 'location.href')
    return f'const {{ {", ".join(nomes)} }} = (() => {{\n{corpo}\nreturn {{ {", ".join(nomes)} }};\n}})();\n'


VERSAO = '0.27.8'
PYTHON = ('pyodide.js', 'pyodide.asm.js', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json')


def _python():
    """Arquivos do Pyodide comprimidos, em base64. Baixados, só entram se o resumo bater com o publicado pelo npm."""
    pasta = os.environ.get('DIP_PYODIDE_PASTA')
    if pasta:
        dados = {n: _ler(pasta, n, 'rb') for n in PYTHON}
    else:
        with urllib.request.urlopen(f'https://registry.npmjs.org/pyodide/{VERSAO}') as r:
            dist = json.load(r)['dist']
        with urllib.request.urlopen(dist['tarball']) as r:
            pacote = r.read()
        algoritmo, resumo = dist['integrity'].split('-', 1)
        if base64.b64encode(hashlib.new(algoritmo, pacote).digest()).decode() != resumo:
            raise SystemExit('o pacote do Pyodide baixado não confere com o publicado')
        with tarfile.open(fileobj=io.BytesIO(pacote)) as t:
            dados = {n: t.extractfile('package/' + n).read() for n in PYTHON}
    return {n: base64.b64encode(gzip.compress(d, 9, mtime=0)).decode() for n, d in dados.items()}


def montar(python=None):
    with tempfile.TemporaryDirectory() as tmp:
        antes, site.DOCS = site.DOCS, tmp
        try:
            site.publicar_aguardando(carregar_regras())
        finally:
            site.DOCS = antes
        d = os.path.join(tmp, 'jogar')
        dentro = {n: json.loads(_ler(d, n)) for n in sorted(os.listdir(d)) if n.endswith('.json')}
        dentro.update({n: 'data:image/webp;base64,' + base64.b64encode(_ler(d, n, 'rb')).decode()
                       for n in sorted(os.listdir(d)) if n.endswith('.webp')})
        dentro['juiz_worker.js'] = _ler(d, 'juiz_worker.js')
        dentro['pyodide'] = _python() if python is None else python
        app = re.sub(r'^import .*\n', '', _ler(d, 'app.js'), flags=re.M)
        codigo = ''.join(_modulo(_ler(d, n)) for n in ('ordens.js', 'mapa.js', 'juiz.js')) + app
        h = _ler(d, 'index.html')
        css = _ler(d, 'app.css')
    dados = json.dumps(dentro, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    h = re.sub(r'  <a class="volta".*?</a>\n', '', h, flags=re.S).replace('<title>Ordens e simulador · Diplomacia</title>', '<title>Simulador de Diplomacia</title>')
    h = h.replace('<link rel="stylesheet" href="app.css">', f'<style>\n{css}</style>')
    h = h.replace('<script type="module" src="app.js"></script>',
                  f'<script>window.DIP_DENTRO = {dados};</script>\n<script type="module">\n{codigo.replace("</script", "<\\/script")}</script>')
    assert 'app.js"' not in h and 'app.css"' not in h and 'DIP_DENTRO = {' in h
    return h


if __name__ == '__main__':
    saida = sys.argv[1] if len(sys.argv) > 1 else 'Simulador de Diplomacia.html'
    with open(saida, 'w', encoding='utf-8') as fh:
        fh.write(montar())
    print(saida, os.path.getsize(saida) // 1024, 'KB')
