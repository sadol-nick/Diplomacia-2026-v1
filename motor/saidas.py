"""Arquivos públicos de cada fase: mapa, PDF e tabelas da planilha."""
import json
import os

from . import planilha


def mapa_fase2(mapa, regras, estado_apos, rel2, base):
    """Mapa logo após os movimentos, com as setas e as unidades desalojadas."""
    from . import desenho
    jpg = base + '_mapa.jpg'
    movs = []
    for m in rel2.get('movimentos', []):
        u = estado_apos.unidade_em(m['para'])
        movs.append((m['de'], m['para'], u.reino if u else None))
    falhas = [(t['de'], t['para'], t['reino']) for t in rel2.get('tentativas', [])]
    des = [(p['reino'], p['tipo'], p['local']) for p in rel2.get('retiradas_pendentes', [])]
    titulo = f"Turno {rel2['turno']} · {rel2['estacao']} de {rel2['ano']} · após os movimentos"
    desenho.desenhar(mapa, regras, estado_apos, jpg, titulo, movs, falhas, desalojadas=des)
    return jpg


def fechar_turno(mapa, regras, depois, rel3, base, desenhar=True):
    """Mapa do fim do turno, tabelas da planilha e PDF público. base = .../TNN_Estacao_Ano_fase3"""
    from . import pdf
    pasta = os.path.dirname(base)
    prefixo = os.path.basename(base)[:-len('_fase3')]
    rel2 = {}
    p2 = os.path.join(pasta, prefixo + '_fase2.json')
    if os.path.exists(p2):
        with open(p2, encoding='utf-8') as fh:
            rel2 = json.load(fh)
    jpg = os.path.join(pasta, prefixo + '_mapa_final.jpg')
    if desenhar:
        from . import desenho
        movs = []
        for m in rel2.get('movimentos', []):
            u = depois.unidade_em(m['para'])
            movs.append((m['de'], m['para'], u.reino if u else None))
        falhas = [(t['de'], t['para'], t['reino']) for t in rel2.get('tentativas', [])]
        fim = 'fim da partida' if depois.fase == 'encerrada' else 'fim do turno'
        titulo = f"Turno {rel3['turno']} · {rel3['estacao']} de {rel3['ano']} · {fim}"
        desenho.desenhar(mapa, regras, depois, jpg, titulo, movs, falhas, pilhados=rel3.get('pilhados'))
    csvs = planilha.escrever(pasta, prefixo, planilha.tabelas(mapa, regras, depois, rel2, rel3))
    saida = os.path.join(pasta, prefixo + '_relatorio.pdf')
    pdf.gerar(saida, mapa, regras, rel2, rel3, depois.registro, jpg if os.path.exists(jpg) else None)
    return {'mapa': jpg if os.path.exists(jpg) else None, 'pdf': saida, 'csv': csvs}
