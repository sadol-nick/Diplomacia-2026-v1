"""Relatório público em PDF de cada turno (com balanço do ano no Outono).

Nada aqui lê o Tesouro real: só o que o relatório público do turno já mostra.
"""
import io
import math
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (CondPageBreak, Image as RLImage, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
                                Table, TableStyle)

from .dados import RAIZ, num

FONTES = os.path.join(RAIZ, 'mapa_fonte', 'fontes')
TINTA = colors.HexColor('#2b2118')
PAPEL = colors.HexColor('#f6efdc')
LINHA = colors.HexColor('#b9a77f')
MARCA = {'executada': 'executada', 'impedida': 'impedida', 'anulada': 'anulada', 'sem efeito': 'sem efeito'}
COR_STATUS = {'executada': '#2f6b2f', 'impedida': '#8a5a00', 'anulada': '#9b2c2c', 'sem efeito': '#6b6b6b'}

_ok = False


def _fontes():
    global _ok
    if _ok:
        return
    pdfmetrics.registerFont(TTFont('Garamond', os.path.join(FONTES, 'EBGaramond-wght.ttf')))
    pdfmetrics.registerFont(TTFont('Garamond-It', os.path.join(FONTES, 'EBGaramond-Italic-wght.ttf')))
    pdfmetrics.registerFont(TTFont('Cinzel', os.path.join(FONTES, 'Cinzel-wght.ttf')))
    pdfmetrics.registerFont(TTFont('Fell', os.path.join(FONTES, 'IMFeENrm28P.ttf')))
    pdfmetrics.registerFontFamily('Garamond', normal='Garamond', bold='Garamond', italic='Garamond-It', boldItalic='Garamond-It')
    for f in os.listdir(FONTES):
        if f.endswith('.ttf'):
            font_manager.fontManager.addfont(os.path.join(FONTES, f))
    _ok = True


def _estilos():
    return {
        'h1': ParagraphStyle('h1', fontName='Cinzel', fontSize=17, leading=21, textColor=TINTA, spaceAfter=4, alignment=TA_CENTER),
        'sub': ParagraphStyle('sub', fontName='Garamond-It', fontSize=11, leading=14, textColor=TINTA, alignment=TA_CENTER, spaceAfter=8),
        'h2': ParagraphStyle('h2', fontName='Cinzel', fontSize=12.5, leading=16, textColor=TINTA, spaceBefore=10, spaceAfter=4),
        'h3': ParagraphStyle('h3', fontName='Cinzel', fontSize=10, leading=13, textColor=TINTA, spaceBefore=6, spaceAfter=2),
        'p': ParagraphStyle('p', fontName='Garamond', fontSize=10, leading=12.5, textColor=TINTA),
        'cel': ParagraphStyle('cel', fontName='Garamond', fontSize=8.8, leading=10.4, textColor=TINTA),
        'nota': ParagraphStyle('nota', fontName='Garamond-It', fontSize=8.5, leading=10.5, textColor=colors.HexColor('#5a4a32')),
    }


def _esc(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _tabela(dados, larguras, cab_cor=None, zebra=True):
    t = Table(dados, colWidths=larguras, repeatRows=1)
    st = [('FONT', (0, 0), (-1, -1), 'Garamond', 9.2),
          ('FONT', (0, 0), (-1, 0), 'Cinzel', 8),
          ('TEXTCOLOR', (0, 0), (-1, -1), TINTA),
          ('BACKGROUND', (0, 0), (-1, 0), cab_cor or colors.HexColor('#e4d6b0')),
          ('LINEBELOW', (0, 0), (-1, 0), 0.8, TINTA),
          ('LINEBELOW', (0, -1), (-1, -1), 0.6, LINHA),
          ('VALIGN', (0, 0), (-1, -1), 'TOP'),
          ('TOPPADDING', (0, 0), (-1, -1), 2), ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
          ('LEFTPADDING', (0, 0), (-1, -1), 3), ('RIGHTPADDING', (0, 0), (-1, -1), 3)]
    if zebra:
        for i in range(1, len(dados)):
            if i % 2 == 0:
                st.append(('BACKGROUND', (0, i), (-1, i), colors.HexColor('#f3ead2')))
    t.setStyle(TableStyle(st))
    return t


def _cor(mapa, r):
    return mapa.reinos[r]['cor'] if r in mapa.reinos else '#8a8170'


def _cor_linha(mapa, r):
    c = _cor(mapa, r)
    # cores muito claras (Portugal) não aparecem sobre o pergaminho
    lum = sum(int(c[i:i + 2], 16) for i in (1, 3, 5)) / 3
    return '#4f4a3e' if lum > 225 else c


GRAFICOS = [('territorios', 'Territórios', lambda d: d['territorios']),
            ('unidades', 'Unidades em campo', lambda d: sum(d['unidades'].values())),
            ('tn', 'Taxa de Nobreza (TN)', lambda d: d['tn']),
            ('tesouro', 'Tesouro estimado (Coroas)', lambda d: d['tesouro_estimado'])]
ALTURA_PDF = 1.88              # em polegadas, para 6,6 de largura: os quatro gráficos e o balanço do ano cabem numa página


def grafico_png(mapa, registro, chave, titulo, largura=6.6, altura=ALTURA_PDF, dpi=170):
    """Linha por Reino ao longo dos turnos já registrados; devolve os bytes do PNG. Estreito (celular): legenda em duas linhas."""
    _fontes()
    from matplotlib.ticker import MaxNLocator
    estreito = largura < 5
    fig, ax = plt.subplots(figsize=(largura, altura), dpi=dpi)
    xs = [f"{h['estacao'][:3]}\n{h['ano']}" for h in registro]
    reinos = sorted(registro[-1]['indicadores'])
    marcas = 'osD^vP*X'
    todos = [chave(h['indicadores'][r]) for h in registro for r in reinos if r in h['indicadores']]
    amp = (max(todos) - min(todos)) or 1
    for i, r in enumerate(reinos):
        # deslocamento mínimo só para linhas iguais não se esconderem umas atrás das outras
        desl = (i - (len(reinos) - 1) / 2) * 0.012 * amp
        ys = [(chave(h['indicadores'][r]) if r in h['indicadores'] else 0) + desl for h in registro]
        cor = _cor_linha(mapa, r)
        claro = cor != _cor(mapa, r)
        ax.plot(range(len(xs)), ys, marker=marcas[i % len(marcas)], ms=4, lw=1.8, color=cor,
                ls='--' if claro else '-', label=r, alpha=0.9)
    passo = max(1, math.ceil(len(xs) * 0.3 / (largura - 0.8)))          # rótulos do eixo sem encostar uns nos outros
    ax.set_xticks(range(0, len(xs), passo))
    ax.set_xticklabels(xs[::passo], fontsize=7, family='EB Garamond')
    folga = max(1, 0.08 * amp)
    ax.set_ylim(min(todos) - folga, max(todos) + folga)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True, nbins=6))
    ax.tick_params(axis='y', labelsize=7)
    ax.set_title(titulo, fontsize=10, family='Cinzel', color='#2b2118', loc='left', pad=37 if estreito else 6)
    ax.grid(axis='y', color='#d8ccaa', lw=0.6)
    for sp in ('top', 'right'):
        ax.spines[sp].set_visible(False)
    ax.legend(loc='lower left' if estreito else 'lower right', bbox_to_anchor=(-0.02 if estreito else 1.0, 1.0),
              ncol=3 if estreito else len(reinos), frameon=False, prop={'family': 'EB Garamond', 'size': 8 if estreito else 7.5},
              handlelength=1.6, handletextpad=0.5, columnspacing=0.9)
    fig.patch.set_alpha(0)
    ax.set_facecolor('none')
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format='png', transparent=True)
    plt.close(fig)
    return buf.getvalue()


def _grafico(mapa, registro, chave, titulo):
    w = 175 * mm
    return RLImage(io.BytesIO(grafico_png(mapa, registro, chave, titulo)), width=w, height=w * ALTURA_PDF / 6.6)


def _mapa_reduzido(jpg, largura_px=2200):
    im = Image.open(jpg)
    if im.width > largura_px:
        im = im.resize((largura_px, round(im.height * largura_px / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.convert('RGB').save(buf, format='JPEG', quality=80, optimize=True)
    buf.seek(0)
    return buf, im.width, im.height


def gerar(saida_pdf, mapa, regras, rel2, rel3, registro, mapa_jpg=None):
    """rel2 = relatório da Fase 2; rel3 = relatório da Fase 3/4; registro = estado.registro (público)."""
    _fontes()
    S = _estilos()
    titulo = f"Turno {rel3['turno']} · {rel3['estacao']} de {rel3['ano']}"
    anual = rel3['estacao'] == 'Outono'

    def pagina(c, doc):
        c.saveState()
        c.setFillColor(PAPEL)
        c.rect(0, 0, A4[0], A4[1], stroke=0, fill=1)
        c.setFont('Cinzel', 8)
        c.setFillColor(TINTA)
        c.drawString(14 * mm, A4[1] - 9 * mm, 'DIPLOMACIA · IDADE MÉDIA')
        c.drawRightString(A4[0] - 14 * mm, A4[1] - 9 * mm, titulo)
        c.setFont('Garamond', 8)
        c.drawCentredString(A4[0] / 2, 7 * mm, f'página {doc.page}')
        c.restoreState()

    doc = SimpleDocTemplate(saida_pdf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=13 * mm, bottomMargin=12 * mm, title=f'Diplomacia · {titulo}',
                            author='Central (motor automático)')
    E = []
    E.append(Paragraph('Diplomacia · Idade Média', S['h1']))
    E.append(Paragraph(titulo + (' · Relatório do turno e balanço do ano' if anual else ' · Relatório do turno'), S['sub']))
    if mapa_jpg and os.path.exists(mapa_jpg):
        buf, w, h = _mapa_reduzido(mapa_jpg)
        larg = A4[0] - 28 * mm
        alt = larg * h / w
        maxalt = A4[1] - 13 * mm - 12 * mm - 24 * mm
        if alt > maxalt:
            larg, alt = larg * maxalt / alt, maxalt
        E.append(RLImage(buf, width=larg, height=alt))
    E.append(PageBreak())

    # ---------------------------------------------------------------- resumo
    E.append(Paragraph('Resumo do turno', S['h2']))
    itens = []
    for c in rel3.get('conquistas', []):
        nome = mapa.feudos[c['feudo']].nome if c['feudo'] in mapa.feudos else c['feudo']
        itens.append(f"<b>{_esc(nome)}</b> ({_esc(c['feudo'])}) passa de {_esc(c['de'] or 'neutro')} para <b>{_esc(c['para'])}</b>.")
    for d in rel2.get('desalojados', []):
        itens.append(f"Unidade em {_esc(d['local'])} desalojada por ataque vindo de {_esc(d['atacante_de'])}.")
    for x in rel3.get('renascimentos', []):
        itens.append(_esc(x) + '.')
    if rel2.get('depostos'):
        itens.append('Reinos com Deposição Real (unidades estacionárias): ' + _esc(', '.join(rel2['depostos'])) + '.')
    if rel2.get('congelados'):
        itens.append('Reinos congelados pela ONU neste turno (ordens ignoradas): ' + _esc(', '.join(rel2['congelados'])) + '.')
    if rel2.get('regioes_empate'):
        itens.append('Regiões com empate (ficaram vazias e não recebem retiradas): ' + _esc(', '.join(rel2['regioes_empate'])) + '.')
    if rel3.get('pilhados'):
        itens.append('Territórios pilhados: ' + _esc(', '.join(f'{t} (' + (f'para {r}' if r else 'Unidade neutra, ninguém recebe') + ')' for t, r in sorted(rel3['pilhados'].items()))) + '.')
    if not itens:
        itens.append('Nenhuma conquista, desalojamento ou pilhagem neste turno.')
    for i in itens:
        E.append(Paragraph('· ' + i, S['p']))

    # ---------------------------------------------------------------- ordens
    E.append(Paragraph('Ordens da Fase 2', S['h2']))
    por_reino = {}
    for o in rel2.get('ordens', []):
        por_reino.setdefault(o['reino'], []).append(o)
    for r in sorted(por_reino):
        linhas = [['Ordem', 'Resultado', 'Motivo']]
        for o in por_reino[r]:
            cor = COR_STATUS.get(o['status'], '#2b2118')
            # regra: toda ordem anulada ou impedida aparece sublinhada
            txt = _esc(o['ordem']) if o['status'] == 'executada' else f"<u>{_esc(o['ordem'])}</u>"
            linhas.append([Paragraph(txt, S['cel']),
                           Paragraph(f"<font color='{cor}'>{_esc(MARCA.get(o['status'], o['status']))}</font>", S['cel']),
                           Paragraph(_esc(o['motivo']), S['cel'])])
        cab = colors.HexColor(_cor(mapa, r))
        E.append(KeepTogether([Paragraph(_esc(r), S['h3']),
                               _tabela(linhas, [62 * mm, 22 * mm, 98 * mm], cab_cor=cab.clone(alpha=0.35))]))
    if rel2.get('sem_ordens'):
        E.append(Paragraph('Sem ordens (todas as unidades ficaram estacionárias): ' + _esc(', '.join(rel2['sem_ordens'])) + '.', S['nota']))

    # ---------------------------------------------------------------- retiradas
    if rel2.get('retiradas_pendentes') or rel2.get('dispensas_automaticas') or rel3.get('retiradas'):
        E.append(Paragraph('Fase 3 · Retiradas', S['h2']))
        for p in rel2.get('retiradas_pendentes', []):
            E.append(Paragraph(f"{_esc(p['reino'])}: {_esc(p['tipo'])} {_esc(p['local'])} podia ir para {_esc(', '.join(p['opcoes']) or 'nenhuma região')}.", S['p']))
        for a in rel2.get('dispensas_automaticas', []):
            E.append(Paragraph(f"{_esc(a['unidade'])}: dispensada ({_esc(a['motivo'])}).", S['p']))
        for x in rel3.get('retiradas', []):
            E.append(Paragraph('· ' + _esc(x), S['p']))

    # ---------------------------------------------------------------- produção
    if rel3.get('producao'):
        E.append(Paragraph('Produção da Primavera', S['h2']))
        linhas = [['Reino', 'Dos próprios Feudos', 'De pilhagem', 'Perdida para pilhagem', 'Total recebido']]
        for r, d in rel3['producao'].items():
            if not d:
                continue
            linhas.append([r, num(d['proprios']), num(d['pilhagem']), num(d['perdido']), num(d['proprios'] + d['pilhagem'])])
        E.append(_tabela(linhas, [44 * mm, 36 * mm, 30 * mm, 38 * mm, 34 * mm]))

    # ---------------------------------------------------------------- fase 4
    if rel3.get('fase4') or rel3.get('ordens_fase4'):
        E.append(Paragraph('Fase 4 · Atualização (o que é público)', S['h2']))
        for x in rel3.get('fase4', []):
            E.append(Paragraph('· ' + _esc(x), S['p']))
        E.append(Paragraph('Transferências e saldos não aparecem aqui: cada Reino recebe o seu extrato sigiloso por e-mail.', S['nota']))

    # ---------------------------------------------------------------- reinos
    ind = rel3.get('indicadores', {})
    if ind:
        E.append(Paragraph('Situação dos Reinos', S['h2']))
        linhas = [['Reino', 'Feudos', 'Terr.', 'Recr.', 'TN', 'A', 'N', 'I', 'K', 'Merc.', 'Lim. I/K', 'Títulos', 'Prod.', 'Tes. est.']]
        for r, d in ind.items():
            u = d['unidades']
            linhas.append([r, d['feudos'], d['territorios'], num(d['recrutamento']), num(d['tn']),
                           u.get('A', 0), u.get('N', 0), u.get('I', 0), u.get('K', 0), d['mercenarios'],
                           f"{d['limite_I']}/{d['limite_K']}", '/'.join(str(x) for x in d.get('titulos', [])),
                           num(d.get('producao_anual', 0)), num(d['tesouro_estimado'])])
        E.append(_tabela(linhas, [31 * mm, 14 * mm, 11 * mm, 12 * mm, 10 * mm, 8 * mm, 8 * mm, 8 * mm, 8 * mm, 12 * mm,
                                  16 * mm, 16 * mm, 12 * mm, 16 * mm]))
        E.append(Paragraph('Merc.: quantas dessas Unidades são Mercenárias. Lim. I/K: máximo de Infantarias e Cavalarias pela TN. '
                           'Títulos: Baronatos/Condados/Ducados. Prod.: Coroas por Ano dos próprios Territórios, sem Pilhagem. '
                           'O Tesouro estimado soma a Produção e desconta os gastos públicos: contratação e renovação de Mercenários, '
                           'Elevações de Título, multas e cauções da ONU. Transferências entre Reinos não entram nesta conta.', S['nota']))

    # ---------------------------------------------------------------- balanço do ano
    if anual and len(registro) >= 2:
        E.append(Paragraph(f"Balanço do ano de {rel3['ano']}", S['h2']))
        ant = registro[-3]['indicadores'] if len(registro) >= 3 else None
        pvp = regras.p['pontos_vitoria']
        def pv_est(d):
            t = d['tesouro_estimado'] * pvp['fator_tesouro']
            t = math.floor(t) if pvp['arredondar_tesouro'] == 'baixo' else (math.ceil(t) if pvp['arredondar_tesouro'] == 'cima' else t)
            return pvp['peso_tn'] * d['tn'] + t
        linhas = [['Reino', 'Feudos', 'Δ', 'Territórios', 'Δ', 'Unidades', 'Δ', 'Tesouro est.', 'Δ', 'PV est.']]
        for r, d in ind.items():
            nu = sum(d['unidades'].values())
            a = ant.get(r) if ant else None
            dv = lambda x, y: (f'{x - y:+g}'.replace('.', ',') if a else '—')
            linhas.append([r, d['feudos'], dv(d['feudos'], a['feudos'] if a else 0), d['territorios'],
                           dv(d['territorios'], a['territorios'] if a else 0), nu,
                           dv(nu, sum(a['unidades'].values()) if a else 0), num(d['tesouro_estimado']),
                           dv(d['tesouro_estimado'], a['tesouro_estimado'] if a else 0), num(pv_est(d))])
        E.append(_tabela(linhas, [32 * mm, 15 * mm, 12 * mm, 23 * mm, 12 * mm, 19 * mm, 12 * mm, 24 * mm, 14 * mm, 19 * mm]))
        E.append(Paragraph('Δ compara com o fim do Outono anterior. PV est.: Pontos de Vitória calculados com o Tesouro '
                           'estimado, não com o real, que é sigiloso.', S['nota']))

    # ---------------------------------------------------------------- gráficos
    if len(registro) >= 2:
        E.append(CondPageBreak(4 * 175 * mm * ALTURA_PDF / 6.6 + 16 * mm))
        E.append(Paragraph('Evolução dos Reinos', S['h2']))
        E += [_grafico(mapa, registro, chave, nome) for _, nome, chave in GRAFICOS]
        E.append(Paragraph('Linhas com valores iguais aparecem levemente afastadas para que nenhuma fique escondida.', S['nota']))

    # ---------------------------------------------------------------- placar
    if rel3.get('placar'):
        E.append(PageBreak())
        E.append(Paragraph('Placar final', S['h2']))
        linhas = [['Posição', 'Reino', 'Pontos de Vitória', 'TN', 'Tesouro real', 'Perda ONU', 'Feudos', 'Territ.']]
        for r, d in rel3['placar'].items():
            linhas.append([f"{d['posicao']}º" if d.get('posicao') else 'deposto', r, num(d['pv']), num(d['tn']),
                           num(d.get('tesouro', 0)), num(d.get('perda_onu', 0)), d.get('feudos', ''), d.get('territorios', '')])
        E.append(_tabela(linhas, [16 * mm, 36 * mm, 30 * mm, 14 * mm, 24 * mm, 22 * mm, 16 * mm, 16 * mm]))
        E.append(Paragraph('PV = 5 × TN + metade do Tesouro real, arredondada para baixo, menos as perdas aplicadas pela ONU. Desempate: '
                           'TN, Feudos e Territórios, nesta ordem. Reino com Deposição Real não disputa a vitória.', S['nota']))
        rev = rel3.get('revelacao')
        if rev:
            E.append(Paragraph('Registro sigiloso revelado', S['h2']))
            E.append(Paragraph('Com o fim da partida, os Tesouros reais e todas as Transferências deixam de ser sigilosos.', S['nota']))
            tl = [['Turno', 'Estação e Ano', 'De', 'Para', 'Coroas']]
            for t in rev['transferencias']:
                tl.append([t['turno'], f"{t['estacao']} de {t['ano']}", t['de'], t['para'], num(t['valor'])])
            if len(tl) == 1:
                tl.append(['', 'nenhuma Transferência', '', '', ''])
            E.append(_tabela(tl, [16 * mm, 40 * mm, 36 * mm, 36 * mm, 20 * mm]))

    doc.build(E, onFirstPage=pagina, onLaterPages=pagina)
    return saida_pdf
