"""Tabelas públicas do turno para colar na planilha do Google (sem nada do Tesouro real)."""
import csv
import os


def tabelas(mapa, regras, estado, rel2, rel3):
    reinos = [['Reino', 'Feudos', 'Territórios', 'Recrutamento', 'Custo das unidades', 'TN', 'Limite I', 'Limite K',
               'Arqueiros', 'Naus', 'Infantarias', 'Cavalarias', 'Mercenários', 'Baronatos', 'Condados', 'Ducados',
               'Produção por Ano', 'Tesouro estimado']]
    for r, d in rel3.get('indicadores', {}).items():
        u = d['unidades']
        reinos.append([r, d['feudos'], d['territorios'], d['recrutamento'], d['custo_unidades'], d['tn'], d['limite_I'],
                       d['limite_K'], u.get('A', 0), u.get('N', 0), u.get('I', 0), u.get('K', 0), d['mercenarios'],
                       *d['titulos'], d['producao_anual'], d['tesouro_estimado']])
    feudos = [['Sigla', 'Feudo', 'Grupo', 'Dono', 'Nível', 'Castelo', 'Territórios', 'Pilhados']]
    pil = rel3.get('pilhados', {})
    for f in sorted(mapa.feudos.values(), key=lambda f: f.sigla):
        n = estado.niveis.get(f.sigla, 0)
        feudos.append([f.sigla, f.nome, f.grupo, estado.donos.get(f.sigla) or 'neutro', regras.niveis[n].hierarquia,
                       regras.niveis[n].castelo, len(f.territorios),
                       ', '.join(f'{t}→{pil[t] or "ninguém"}' for t in f.territorios if t in pil)])
    unidades = [['Reino', 'Tipo', 'Unidade', 'Local', 'Mercenária', 'Em passagem']]
    for u in sorted(estado.unidades, key=lambda u: (u.reino or 'zz', u.local)):
        unidades.append([u.reino or 'neutro', u.tipo, regras.unidades[u.tipo].nome, u.local,
                         'sim' if u.merc else '', 'sim' if u.passagem else ''])
    ordens = [['Turno', 'Reino', 'Ordem', 'Resultado', 'Motivo']]
    for o in rel2.get('ordens', []):
        ordens.append([rel3['turno'], o['reino'], o['ordem'], o['status'], o['motivo']])
    return {'Reinos': reinos, 'Feudos': feudos, 'Unidades': unidades, 'Ordens do turno': ordens}


def escrever(pasta, prefixo, tabs):
    os.makedirs(pasta, exist_ok=True)
    saidas = []
    for nome, linhas in tabs.items():
        p = os.path.join(pasta, f"{prefixo}_planilha_{nome.replace(' ', '_')}.csv")
        with open(p, 'w', encoding='utf-8', newline='') as fh:
            csv.writer(fh).writerows(linhas)
        saidas.append(p)
    return saidas
