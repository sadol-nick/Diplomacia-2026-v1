"""Relatórios do turno em texto (para o e-mail) e JSON. O PDF com mapa e gráficos sai de motor/pdf.py."""
import json
import os
import re

from .dados import RAIZ, num

PASTA = os.path.join(RAIZ, 'partida', 'relatorios')


def _md(rel):
    L = [f"# Turno {rel['turno']} · {rel['estacao']} de {rel['ano']} · {rel['fase']}", '']
    if rel.get('ordens'):
        L.append('## Ordens')
        reino = None
        for o in rel['ordens']:
            if o['reino'] != reino:
                reino = o['reino']
                L += ['', f'**{reino}**', '']
            marca = {'executada': '✔', 'impedida': '✖', 'anulada': '⊘', 'sem efeito': '–'}.get(o['status'], '?')
            L.append(f"- {marca} `{o['ordem']}` · {o['status']}" + (f" · {o['motivo']}" if o['motivo'] else ''))
        if rel.get('sem_ordens'):
            L += ['', 'Sem ordens (todas as unidades estacionárias): ' + ', '.join(rel['sem_ordens'])]
        if rel.get('congelados'):
            L += ['', 'Congelados pela ONU (ordens ignoradas, unidades estacionárias): ' + ', '.join(rel['congelados'])]
        L.append('')
    if rel.get('desalojados'):
        L.append('## Desalojamentos e retiradas')
        for p in rel.get('retiradas_pendentes', []):
            L.append(f"- {p['reino']}: {p['tipo']} {p['local']} (atacada de {p['atacante_de']}) · pode ir para: {', '.join(p['opcoes'])}")
        for a in rel.get('dispensas_automaticas', []):
            L.append(f"- {a['unidade']}: dispensada · {a['motivo']}")
        L.append('')
    if rel.get('regioes_empate'):
        L += ['Regiões vazias por empate (não recebem retirada): ' + ', '.join(rel['regioes_empate']), '']
    if 'retiradas' in rel:
        L.append('## Retiradas')
        L += [f'- {x}' for x in rel['retiradas']] or ['- nenhuma']
        L.append('')
    if rel.get('pilhados'):
        L.append('## Territórios pilhados')
        L += [f'- {t}: ' + (f'Produção vai para {r}' if r else 'Unidade neutra em cima, ninguém recebe a Produção') for t, r in sorted(rel['pilhados'].items())]
        L.append('')
    if rel.get('conquistas'):
        L.append('## Feudos conquistados')
        L += [f"- {c['feudo']}: {c['de'] or 'neutro'} → {c['para']}" for c in rel['conquistas']]
        L.append('')
    if rel.get('fase4'):
        L.append('## Fase 4')
        L += [f'- {x}' for x in rel['fase4']]
        L.append('')
    if rel.get('indicadores'):
        L.append('## Reinos')
        L.append('| Reino | Feudos | Territórios | Recrutamento | TN | A | N | I | K | Merc. | Tesouro estimado |')
        L.append('|---|---|---|---|---|---|---|---|---|---|---|')
        for r, d in rel['indicadores'].items():
            u = d['unidades']
            L.append(f"| {r} | {d['feudos']} | {d['territorios']} | {num(d['recrutamento'])} | {num(d['tn'])} | {u['A']} | {u['N']} | {u['I']} | {u['K']} | {d['mercenarios']} | {num(d['tesouro_estimado'])} |")
        L += ['', '_O Tesouro estimado soma a Produção e desconta só os gastos visíveis no mapa; não inclui Transferências._', '']
    if rel.get('placar'):
        L.append('## Placar final')
        for r, d in rel['placar'].items():
            pos = f"{d['posicao']}º" if d.get('posicao') else 'fora da disputa (Deposição Real)'
            L.append(f"- {pos} {r}: {num(d['pv'])} PV (TN {num(d['tn'])}, Tesouro real {num(d.get('tesouro', 0))}"
                     + (f", perda de {num(d['perda_onu'])} PV pela ONU" if d.get('perda_onu') else '') + ')')
    if rel.get('revelacao'):
        L += ['', '## Registro sigiloso revelado', '', 'Tesouros reais no fim da partida:']
        L += [f'- {r}: {num(v)} Coroas' for r, v in rel['revelacao']['tesouros'].items()]
        L += ['', 'Transferências feitas durante a partida:']
        L += [f"- Turno {t['turno']} ({t['estacao']} de {t['ano']}): {t['de']} → {t['para']}, {num(t['valor'])} Coroas"
              for t in rel['revelacao']['transferencias']] or ['- nenhuma']
    return '\n'.join(L) + '\n'


def texto_simples(md):
    """O mesmo relatório sem as marcas de Markdown, para o corpo do e-mail."""
    L = []
    for l in md.split('\n'):
        m = re.match(r'^#+\s+(.*)$', l)
        if m:
            l = m.group(1).upper()
        L.append(l.replace('**', '').replace('`', ''))
    return '\n'.join(L)


def escrever(rel, privado, estado, mapa, regras, etapa):
    os.makedirs(PASTA, exist_ok=True)
    base = os.path.join(PASTA, f"T{rel['turno']:02d}_{rel['estacao']}_{rel['ano']}_{etapa}")
    with open(base + '.json', 'w', encoding='utf-8') as fh:
        json.dump(rel, fh, ensure_ascii=False, indent=1)
    with open(base + '.md', 'w', encoding='utf-8') as fh:
        fh.write(_md(rel))
    if privado:
        pp = os.path.join(RAIZ, 'partida', 'privado')
        os.makedirs(pp, exist_ok=True)
        for r, msgs in privado.items():
            with open(os.path.join(pp, f"T{rel['turno']:02d}_{rel['estacao']}_{r}.txt"), 'w', encoding='utf-8') as fh:
                fh.write('\n'.join(msgs) + '\n')
    return base
