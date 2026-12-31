"""Página pública da partida (GitHub Pages, pasta docs/). Só usa dados públicos.

docs/ é toda gerada: o que é fixo (formulário de ordens, simulador, regras em PDF) vem de pagina/, e o que muda
vem do estado da partida. As tabelas e o Juiz que rodam no celular são regravados a cada publicação.
"""
import csv
import html
import json
import os
import re
import shutil
from datetime import datetime

from PIL import Image

from . import calendario, conferencia, economia, navegador
from .dados import RAIZ, conta, num

DOCS = os.path.join(RAIZ, 'docs')
PAGINA = os.path.join(RAIZ, 'pagina')
RELS = os.path.join(RAIZ, 'partida', 'relatorios')
ETAPA = {'inicio_mapa': 0, 'fase2_mapa': 1, 'mapa_final': 2}
PADRAO_MAPA = re.compile(r'^T(\d+)_(\w+?)_(\d+)_(inicio_mapa|fase2_mapa|mapa_final)\.jpg$')
FASE = {'ordens': 'Fase 2 · ordens de movimento', 'retiradas': 'Fase 3 · retiradas', 'encerrada': 'partida encerrada'}


def reduzir(origem, destino, largura=2200, qualidade=82):
    im = Image.open(origem)
    if im.width > largura:
        im = im.resize((largura, round(im.height * largura / im.width)), Image.LANCZOS)
    im.convert('RGB').save(destino, quality=qualidade, optimize=True, progressive=True)
    return destino


def _e(x):
    return html.escape(str(x))


def _copiar_publicos():
    """Leva PDFs e mapas de partida/relatorios para docs/turnos (só arquivos públicos)."""
    destino = os.path.join(DOCS, 'turnos')
    os.makedirs(destino, exist_ok=True)
    if not os.path.isdir(RELS):
        return
    for nome in sorted(os.listdir(RELS)):
        if nome.endswith('_email.jpg'):
            continue
        alvo = os.path.join(destino, nome)
        if os.path.exists(alvo):
            continue
        if nome.endswith('_relatorio.pdf'):
            shutil.copy(os.path.join(RELS, nome), alvo)
        elif PADRAO_MAPA.match(nome):
            reduzir(os.path.join(RELS, nome), alvo)


def _turnos():
    """{turno: {'rotulo', 'pdf', 'mapas': {etapa: arquivo}}} a partir do que está em docs/turnos."""
    out = {}
    pasta = os.path.join(DOCS, 'turnos')
    for nome in sorted(os.listdir(pasta)):
        m = re.match(r'^T(\d+)_(\w+?)_(\d+)_', nome)
        if not m:
            continue
        t = out.setdefault(int(m.group(1)), {'rotulo': f'Turno {int(m.group(1))} · {m.group(2)} de {m.group(3)}', 'pdf': None, 'mapas': {}})
        if nome.endswith('_relatorio.pdf'):
            t['pdf'] = nome
        mm = PADRAO_MAPA.match(nome)
        if mm:
            t['mapas'][mm.group(4)] = nome
    return out


def _escrever_csv(caminho, linhas):
    with open(caminho, 'w', encoding='utf-8-sig', newline='') as fh:
        csv.writer(fh, delimiter=';').writerows(linhas)


def _tabelas(mapa, regras, e):
    ind = economia.indicadores(mapa, regras, e)
    reinos = [['Reino', 'Feudos', 'Territórios', 'Recrutamento', 'TN', 'Arqueiros', 'Naus', 'Infantarias',
               'Cavalarias', 'Mercenários', 'Limite I/K', 'Baronatos/Condados/Ducados', 'Produção por Ano', 'Tesouro estimado']]
    for r, d in ind.items():
        if r in e.eliminados:
            continue
        u = d['unidades']
        reinos.append([r, d['feudos'], d['territorios'], d['recrutamento'], d['tn'], u.get('A', 0), u.get('N', 0),
                       u.get('I', 0), u.get('K', 0), d['mercenarios'], f"{d['limite_I']}/{d['limite_K']}",
                       '/'.join(str(x) for x in d['titulos']), d['producao_anual'], d['tesouro_estimado']])
    feudos = [['Sigla', 'Feudo', 'Grupo', 'Dono', 'Título', 'Castelo', 'Territórios']]
    for f in sorted(mapa.feudos.values(), key=lambda f: f.nome):
        n = e.niveis.get(f.sigla, 0)
        feudos.append([f.sigla, f.nome, f.grupo, e.donos.get(f.sigla) or 'neutro', regras.niveis[n].hierarquia,
                       regras.niveis[n].castelo, ' '.join(f.territorios)])
    unidades = [['Reino', 'Unidade', 'Local', 'Mercenária', 'Em passagem']]
    for u in sorted(e.unidades, key=lambda u: (u.reino or '~', u.local)):
        unidades.append([u.reino or 'neutro', regras.unidades[u.tipo].nome, u.local, 'sim' if u.merc else '',
                         'sim' if u.passagem else ''])
    hist = [['Turno', 'Estação', 'Ano', 'Reino', 'Feudos', 'Territórios', 'TN', 'Unidades', 'Tesouro estimado']]
    for h in e.registro:
        for r, d in h['indicadores'].items():
            hist.append([h['turno'], h['estacao'], h['ano'], r, d['feudos'], d['territorios'], d['tn'],
                         sum(d['unidades'].values()), d['tesouro_estimado']])
    ordens = [['Turno', 'Estação', 'Ano', 'Reino', 'Ordem', 'Resultado', 'Motivo']]
    if os.path.isdir(RELS):
        for nome in sorted(os.listdir(RELS)):
            if nome.endswith('_fase2.json'):
                with open(os.path.join(RELS, nome), encoding='utf-8') as fh:
                    rel = json.load(fh)
                for o in rel.get('ordens', []):
                    ordens.append([rel['turno'], rel['estacao'], rel['ano'], o['reino'], o['ordem'], o['status'], o['motivo']])
    return {'Reinos': reinos, 'Feudos': feudos, 'Unidades': unidades, 'Histórico': hist, 'Ordens': ordens}


def _planilhas(tabs):
    pasta = os.path.join(DOCS, 'dados')
    os.makedirs(pasta, exist_ok=True)
    nomes = {}
    for nome, linhas in tabs.items():
        arq = 'diplomacia_' + re.sub(r'[^a-z]', '', nome.lower().replace('ó', 'o')) + '.csv'
        _escrever_csv(os.path.join(pasta, arq), linhas)
        nomes[nome] = arq
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
        wb = Workbook()
        wb.remove(wb.active)
        for nome, linhas in tabs.items():
            ws = wb.create_sheet(nome)
            for l in linhas:
                ws.append(l)
            for c in ws[1]:
                c.font = Font(bold=True)
            ws.freeze_panes = 'A2'
        wb.save(os.path.join(pasta, 'diplomacia_planilha.xlsx'))
        nomes['xlsx'] = 'diplomacia_planilha.xlsx'
    except ImportError:
        pass
    return nomes


def _graficos(mapa, e):
    if len(e.registro) < 2:
        return []
    from . import pdf
    pasta = os.path.join(DOCS, 'dados')
    out = []
    for arq, titulo, chave in pdf.GRAFICOS:
        with open(os.path.join(pasta, f'grafico_{arq}.png'), 'wb') as fh:
            fh.write(pdf.grafico_png(mapa, e.registro, chave, titulo, largura=3.7, altura=2.7, dpi=220))
        out.append((f'grafico_{arq}.png', titulo))
    return out


def _tabela_html(linhas, cores=None):
    L = ['<div class="rolar"><table><thead><tr>' + ''.join(f'<th>{_e(c)}</th>' for c in linhas[0]) + '</tr></thead><tbody>']
    for l in linhas[1:]:
        cel = [f'<td>{_e(c if not isinstance(c, float) else num(c))}</td>' for c in l]
        if cores and l[0] in cores:
            cel[0] = f'<td><span class="cor" style="background:{cores[l[0]]}"></span>{_e(l[0])}</td>'
        L.append('<tr>' + ''.join(cel) + '</tr>')
    L.append('</tbody></table></div>')
    return '\n'.join(L)


CSS = """
:root{--papel:#f6efdc;--tinta:#2b2118;--linha:#c9b88f;--suave:#efe4c6;--destaque:#7a2e1d}
*{box-sizing:border-box}
body{margin:0;background:var(--papel);color:var(--tinta);font:17px/1.5 'EB Garamond',Georgia,serif}
header{padding:28px 18px 14px;text-align:center;border-bottom:1px solid var(--linha)}
h1,h2{font-family:'Cinzel',serif;font-weight:600;letter-spacing:.04em}
h1{margin:0;font-size:1.7rem}
h2{font-size:1.15rem;margin:34px 0 10px;border-bottom:1px solid var(--linha);padding-bottom:4px}
main{max-width:980px;margin:0 auto;padding:0 16px 60px}
.fase{font-size:1.1rem;margin:8px 0 0}
.prazo{display:inline-block;margin-top:10px;padding:8px 14px;border:1px solid var(--tinta);border-radius:6px;background:var(--suave)}
.mapa img{width:100%;height:auto;border:1px solid var(--linha);border-radius:4px}
.rolar{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:.95rem}
th{font-family:'Cinzel',serif;font-size:.78rem;text-align:left;background:var(--suave);border-bottom:1px solid var(--tinta);padding:6px 8px;white-space:nowrap}
td{padding:5px 8px;border-bottom:1px solid var(--linha);white-space:nowrap}
.cor{display:inline-block;width:.8em;height:.8em;border:1px solid var(--tinta);border-radius:2px;margin-right:6px;vertical-align:-1px}
.graficos{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:12px}
.graficos img{width:100%;max-width:480px;height:auto;display:block;margin:0 auto}
ul.turnos{list-style:none;padding:0}
ul.turnos li{padding:7px 0;border-bottom:1px solid var(--linha)}
a{color:var(--destaque)}
code{background:var(--suave);padding:1px 4px;border-radius:3px;font-size:.92em}
pre{background:var(--suave);padding:10px 12px;border-radius:6px;overflow-x:auto;font-size:.9rem}
footer{font-size:.85rem;text-align:center;opacity:.75;margin-top:40px}
.botoes{display:flex;flex-wrap:wrap;gap:10px;justify-content:center;margin:16px 0 4px}
.botoes a{flex:1 1 150px;max-width:260px;display:grid;place-items:center;padding:12px 14px;border-radius:8px;background:var(--destaque);color:#fdf7e6;text-decoration:none;
 font:600 .95rem/1.2 'Cinzel',serif;text-align:center}
.botoes a.sec{background:var(--suave);color:var(--tinta);border:1px solid var(--linha)}
"""
FONTES = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
          '<link href="https://fonts.googleapis.com/css2?family=Cinzel:wght@500;600&family=EB+Garamond:ital@0;1&display=swap" rel="stylesheet">')


# ------------------------------------------------------------------ formulário de ordens e simulador
MODULOS = ('__init__', 'dados', 'estado', 'ordens', 'resolver', 'retiradas', 'economia', 'onu', 'turno', 'conferencia', 'navegador')


def _escrever_se_mudou(caminho, dados):
    dados = dados.encode('utf-8') if isinstance(dados, str) else dados
    if os.path.exists(caminho):
        with open(caminho, 'rb') as fh:
            if fh.read() == dados:
                return
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, 'wb') as fh:
        fh.write(dados)


def pacote_do_motor(regras):
    """O Juiz e as tabelas em um só arquivo de texto, {caminho: conteúdo}, para rodar no celular. Sai igual se nada mudou."""
    itens = {f'motor/{m}.py': os.path.join(RAIZ, 'motor', m + '.py') for m in MODULOS}
    for pasta in ['regras'] + navegador._mapas():
        for nome in sorted(os.listdir(os.path.join(RAIZ, pasta))):
            if nome.endswith('.csv'):
                itens[f'{pasta}/{nome}'] = os.path.join(RAIZ, pasta, nome)
    for nome in sorted(os.listdir(os.path.join(RAIZ, 'partida'))):
        if nome.endswith('.csv'):                                   # posições iniciais e guarnições: são públicas
            itens[f'partida/{nome}'] = os.path.join(RAIZ, 'partida', nome)
    textos = {'regras/parametros.json': json.dumps(regras.p, ensure_ascii=False, indent=1)}
    for nome in sorted(itens):
        with open(itens[nome], encoding='utf-8', newline='') as fh:
            textos[nome] = fh.read()
    return json.dumps(textos, ensure_ascii=False, indent=0)


def _publicar_jogar(regras, e=None, endereco=''):
    """Copia a parte fixa da página e grava as tabelas, o Juiz e a posição pública atual."""
    if os.path.isdir(PAGINA):
        for pasta, _, nomes in os.walk(PAGINA):
            for nome in nomes:
                origem = os.path.join(pasta, nome)
                with open(origem, 'rb') as fh:
                    _escrever_se_mudou(os.path.join(DOCS, os.path.relpath(origem, PAGINA)), fh.read())
    destino = os.path.join(DOCS, 'jogar')
    _escrever_se_mudou(os.path.join(destino, 'tabelas.json'),
                       json.dumps(navegador.tabelas(), ensure_ascii=False, separators=(',', ':')))
    _escrever_se_mudou(os.path.join(destino, 'juiz.json'), pacote_do_motor(regras))
    atual = {'endereco': endereco, 'partida': None}
    if e is not None:
        atual.update(partida=navegador.publico(e), etiqueta=conferencia.etiqueta(e), encerrada=e.fase == 'encerrada',
                     rotulo=f'Turno {e.turno} · {e.estacao} de {e.ano}', fase=FASE.get(e.fase, e.fase),
                     prazo=calendario.por_extenso(datetime.fromisoformat(e.prazo)) if e.prazo else '')
    _escrever_se_mudou(os.path.join(destino, 'atual.json'), json.dumps(atual, ensure_ascii=False, separators=(',', ':')))


def _botoes(partida):
    L = ['<!--jogar--><nav class="botoes">']
    if os.path.exists(os.path.join(DOCS, 'jogar', 'index.html')):
        if partida:
            L.append('<a href="jogar/#ordens">Montar minhas ordens</a>')
        L.append(f'<a href="jogar/#simulador"{" class=sec" if partida else ""}>Simulador</a>')
    if os.path.exists(os.path.join(DOCS, 'documentos', 'regras.pdf')):
        L.append('<a href="documentos/regras.pdf" class="sec">Regras</a>')
    return ''.join(L) + '</nav><!--/jogar-->' if len(L) > 1 else ''


DOCUMENTOS = [('regras.pdf', 'Livro de regras (PDF)'), ('regras.docx', 'Livro de regras (Word)'),
              ('unidades_e_castelos.pdf', 'Unidades e Castelos, resumo de uma página (PDF)'),
              ('instrucao_onu.html', 'Como pedir um julgamento à ONU'),
              ('mapa_6_jogadores.jpg', 'Mapa inicial com 6 jogadores'), ('mapa_5_jogadores.jpg', 'Mapa inicial com 5 jogadores'),
              ('mapa_4_jogadores.jpg', 'Mapa inicial com 4 jogadores')]


def _documentos():
    itens = [f'<li><a href="documentos/{a}">{_e(t)}</a></li>' for a, t in DOCUMENTOS
             if os.path.exists(os.path.join(DOCS, 'documentos', a))]
    return '<!--jogar--><h2>Regras e mapas</h2><ul>' + ''.join(itens) + '</ul><!--/jogar-->' if itens else ''


def _contatos(endereco):
    return ('<p>Pedidos à ONU vão ao mesmo e-mail das ordens, com o assunto começando por ONU'
            + ('<!--jogar-->: <a href="documentos/instrucao_onu.html">veja como pedir</a><!--/jogar-->'
               if os.path.exists(os.path.join(DOCS, 'documentos', 'instrucao_onu.html')) else '') + '.</p>') if endereco else ''


def arquivar(carimbo):
    """Guarda a página da partida encerrada em docs/arquivo/<data>, com tudo o que ela mostra, e refaz o índice."""
    destino = os.path.join(DOCS, 'arquivo', carimbo)
    for p in ('turnos', 'dados'):
        origem = os.path.join(DOCS, p)
        if os.path.exists(origem):
            os.makedirs(destino, exist_ok=True)
            shutil.move(origem, os.path.join(destino, p))
    indice = os.path.join(DOCS, 'index.html')
    if os.path.isdir(destino) and os.path.exists(indice):
        with open(indice, encoding='utf-8') as fh:
            pagina = re.sub(r'<!--jogar-->.*?<!--/jogar-->', '', fh.read(), flags=re.S)
        pagina = pagina.replace('<main>', '<main><p><a href="../../">Voltar para a partida atual</a></p>', 1)
        with open(os.path.join(destino, 'index.html'), 'w', encoding='utf-8') as fh:
            fh.write(pagina)
    raiz = os.path.join(DOCS, 'arquivo')
    if not os.path.isdir(raiz):
        return
    datas = sorted((d for d in os.listdir(raiz) if os.path.isdir(os.path.join(raiz, d))), reverse=True)
    with open(os.path.join(raiz, 'index.html'), 'w', encoding='utf-8') as fh:
        fh.write('<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">'
                 '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Partidas anteriores · Diplomacia</title>'
                 f'{FONTES}<style>{CSS}</style></head><body><header><h1>Partidas anteriores</h1></header><main><ul class="turnos">'
                 + ''.join(f'<li><a href="{_e(d)}/">Partida arquivada em {_e(d[8:10])}/{_e(d[5:7])}/{_e(d[:4])}</a></li>' for d in datas)
                 + '</ul><p><a href="../">Voltar</a></p></main></body></html>')


PREVISTO = ('<p><small>Previsão: Feudos, Recrutamento e TN já contam os Castelos ocupados neste Outono, como o Juiz fará depois das retiradas. '
            'Uma retirada ainda pode mudar um Castelo.</small></p>')


def publicar(mapa, regras, e, endereco='', site_url=''):
    os.makedirs(DOCS, exist_ok=True)
    open(os.path.join(DOCS, '.nojekyll'), 'w').close()
    _publicar_jogar(regras, e, endereco)
    _copiar_publicos()
    turnos = _turnos()
    ep = economia.previsto(mapa, regras, e)               # Outono, Fases 3 e 4: já com os Castelos conquistados
    tabs = _tabelas(mapa, regras, ep)
    arqs = _planilhas(tabs)
    graf = _graficos(mapa, e)
    # mapa mais recente
    atual = None
    for t in sorted(turnos):
        for etapa in sorted(turnos[t]['mapas'], key=ETAPA.get):
            atual = turnos[t]['mapas'][etapa]
    cores = {r: d['cor'] for r, d in mapa.reinos.items()}
    L = ['<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">',
         '<meta name="viewport" content="width=device-width,initial-scale=1">',
         '<title>Diplomacia · Idade Média</title>',
         FONTES,
         f'<style>{CSS}</style></head><body>',
         '<header><h1>Diplomacia · Idade Média</h1>']
    if e.fase == 'encerrada':
        L.append('<p class="fase">A partida terminou.</p>')
    else:
        total = getattr(e, 'turnos_total', 0) or regras.p['partida']['turnos']
        L.append(f'<p class="fase">Turno {e.turno} de {total} · {_e(e.estacao)} de {e.ano}<br>{_e(FASE.get(e.fase, e.fase))}</p>')
        if e.prazo:
            L.append(f'<div class="prazo">Prazo: {_e(calendario.por_extenso(datetime.fromisoformat(e.prazo)))}</div>')
        L.append(_botoes(True))
        if endereco:
            L.append(f'<p>Ordens para <a href="mailto:{_e(endereco)}">{_e(endereco)}</a>, sempre do e-mail do seu Reino.</p>')
        L.append(_contatos(endereco))
        L.append(f'<p><small>Durações das fases: {_e(calendario.resumo_duracoes(regras))}.{_e(calendario.nota_ritmo(regras))} '
                 'Todo prazo vence às 23h59; mudanças de prazo são feitas pela Central e avisadas por e-mail.</small></p>')
    L.append('</header><main>')
    if e.fase == 'retiradas' and e.retiradas:
        L.append('<h2>Retiradas pendentes</h2><ul>')
        for p in e.retiradas:
            L.append(f'<li>{_e(p["reino"])}: {_e(regras.unidades[p["tipo"]].nome)} em {_e(p["local"])}, '
                     f'atacada de {_e(p["atacante_de"])}. Pode ir para: {_e(", ".join(p["opcoes"]) or "nenhuma região")}.</li>')
        L.append('</ul>')
    if atual:
        L.append(f'<h2>Mapa</h2><div class="mapa"><a href="turnos/{_e(atual)}"><img src="turnos/{_e(atual)}" alt="Mapa atual da partida"></a></div>')
    L.append('<h2>Reinos</h2>' + (PREVISTO if ep is not e else '') + _tabela_html(tabs['Reinos'], cores))
    L.append('<p><small>O Tesouro estimado soma a Produção e desconta só os gastos visíveis. Transferências não entram.</small></p>')
    if graf:
        L.append('<h2>Evolução</h2><div class="graficos">' + ''.join(f'<img src="dados/{g}" alt="Gráfico por Reino e por turno: {_e(t)}">' for g, t in graf) + '</div>')
    if turnos:
        L.append('<h2>Turnos</h2><ul class="turnos">')
        for t in sorted(turnos, reverse=True):
            x = turnos[t]
            links = []
            if x['pdf']:
                links.append(f'<a href="turnos/{_e(x["pdf"])}">relatório em PDF</a>')
            for etapa, nome in (('fase2_mapa', 'mapa após os movimentos'), ('mapa_final', 'mapa do fim do turno'), ('inicio_mapa', 'posição inicial')):
                if etapa in x['mapas']:
                    links.append(f'<a href="turnos/{_e(x["mapas"][etapa])}">{nome}</a>')
            L.append(f'<li><strong>{_e(x["rotulo"])}</strong> · ' + ' · '.join(links) + '</li>')
        L.append('</ul>')
    acoes = getattr(e, 'acoes_central', [])
    if acoes:
        nomes = {'onu_pedido': 'pedido à ONU, com caução', 'onu_resultado': 'resultado de pedido à ONU',
                 'onu_condenar': 'condenação pela ONU', 'onu_arquivar': 'caso arquivado, caução devolvida', 'depor': 'Deposição Real'}
        L.append('<h2>Decisões da ONU e da Central</h2><ul>')
        for a in acoes:
            det = f" ({_e(a['detalhe'])})" if a.get('detalhe') else ''
            L.append(f"<li>Turno {a['turno']}: {_e(a['reino'])}, {_e(nomes.get(a['acao'], a['acao']))}{det}</li>")
        L.append('</ul>')
    L.append('<h2>Planilhas</h2><ul>')
    if 'xlsx' in arqs:
        L.append(f'<li><a href="dados/{arqs["xlsx"]}">Planilha completa (Excel, todas as abas)</a></li>')
    for nome in tabs:
        L.append(f'<li><a href="dados/{arqs[nome]}">{_e(nome)}</a> (CSV)</li>')
    L.append('</ul>')
    L.append('<h2>Feudos</h2>' + _tabela_html(tabs['Feudos']))
    L.append(_documentos())
    L.append('<h2>Como mandar ordens</h2><p>O caminho mais simples é o <!--jogar--><a href="jogar/#ordens"><!--/jogar-->formulário'
             '<!--jogar--></a><!--/jogar-->: ele monta o texto, confere pelas regras e abre o e-mail pronto. Quem preferir escreve direto, '
             'uma ordem por linha. Você recebe uma conferência em até uma hora, e vale a última mensagem com ordens recebida até o prazo. '
             'Linhas de conversa são ignoradas e não aparecem em lugar nenhum. Uma linha com a palavra PRONTO diz que você já terminou: '
             'quando todos os Reinos marcarem, a fase é resolvida sem esperar o prazo.</p>'
             '<pre>A Aqu1 E\nI Ara1-Ara2\nA Ale1 S I Por1-Leo1\nA Cat1 S A Aragón Nav1\nN Bal C I Ara2-Mai1\n'
             'K Tou3-Aqu2 (Passagem)\nA Val1 D\nI M Ara1\nETN Ara\nTransferir 5 Coroas a Fas</pre>')
    repo = os.environ.get('GITHUB_REPOSITORY')
    if repo:
        L.append(f'<p>Regras em tabelas e código do juiz: <a href="https://github.com/{_e(repo)}">github.com/{_e(repo)}</a></p>')
    L.append('<footer>Página atualizada automaticamente a cada fase.</footer></main></body></html>')
    with open(os.path.join(DOCS, 'index.html'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L))


def publicar_aguardando(regras, inscritos=0, impressao=None, cadastrados=0, sorteados=0, sem_jogador=(), endereco=''):
    """Página entre uma partida e outra: inscrições, sorteio e cadastro dos Reinos (sem nomes nem e-mails)."""
    os.makedirs(DOCS, exist_ok=True)
    open(os.path.join(DOCS, '.nojekyll'), 'w').close()
    _publicar_jogar(regras, None, endereco)
    if not impressao:
        situacao = (f'<p class="fase">Inscrições abertas: {conta(inscritos, "inscrito", "inscritos")}.</p>'
                    f'<p>Para se inscrever, mande do seu e-mail pessoal uma mensagem com o assunto INSCRIÇÃO para '
                    f'<a href="mailto:{_e(endereco)}?subject=INSCRI%C3%87%C3%83O">{_e(endereco)}</a>.</p>' if endereco else
                    '<p class="fase">As inscrições ainda não abriram.</p>')
    else:
        situacao = (f'<p class="fase">Sorteio feito. Reinos cadastrados: {cadastrados} de {sorteados}.</p>'
                    f'<p>Impressão digital do sorteio: <code>{_e(impressao)}</code> (o sorteio completo é revelado no fim da partida).</p>'
                    + (f'<p>Sem jogador nesta partida, tratado como neutro: {_e(", ".join(sem_jogador))}.</p>' if sem_jogador else ''))
    anteriores = os.path.exists(os.path.join(DOCS, 'arquivo', 'index.html'))
    html_ = ('<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">'
             '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Diplomacia · Idade Média</title>'
             f'{FONTES}<style>{CSS}</style></head><body><header><h1>Diplomacia · Idade Média</h1>'
             f'<p>Nova partida em preparação.</p>{situacao}{_botoes(False)}</header><main>'
             + ('<p>Enquanto a partida não começa, o simulador já funciona: dá para treinar com a posição inicial de 4, 5 ou 6 jogadores.</p>'
                if os.path.exists(os.path.join(DOCS, 'jogar', 'index.html')) else '')
             + _documentos()
             + ('<h2>Partidas anteriores</h2><p><a href="arquivo/">Ver as partidas arquivadas</a></p>' if anteriores else '')
             + '</main></body></html>')
    with open(os.path.join(DOCS, 'index.html'), 'w', encoding='utf-8') as fh:
        fh.write(html_)
