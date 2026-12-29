"""Fase 3: retiradas e dispensas de unidades desalojadas."""


def opcoes_de_retirada(mapa, regras, unidade, local, atacante_de, ocupadas, empates):
    meio = regras.unidades[unidade.tipo].meio
    tab = mapa.exercito if meio == 'terra' else mapa.nau
    ops = []
    for d in sorted(tab.get(local, ())):
        if d in ocupadas or d in empates or d == atacante_de:
            continue
        ops.append(d)
    return ops


def preparar(mapa, regras, resultado, depostos=()):
    """Monta a lista de retiradas pendentes. Unidades neutras e sem saída são dispensadas já."""
    ocupadas = set(resultado.unidades_finais)
    pend, auto = [], []
    for u, local, de in resultado.retiradas:
        if u.reino is None:
            auto.append({'unidade': u.rotulo(), 'motivo': 'unidade neutra desalojada é dispensada'})
            continue
        if u.reino in depostos and regras.p.get('deposicao', {}).get('desalojada_dispensa', True):
            auto.append({'unidade': u.rotulo(), 'motivo': 'unidade de Reino com Deposição Real é dispensada'})
            continue
        ops = opcoes_de_retirada(mapa, regras, u, local, de, ocupadas, set(resultado.regioes_empate))
        if not ops:
            auto.append({'unidade': u.rotulo(), 'motivo': 'sem região livre para retirada'})
            continue
        pend.append({'reino': u.reino, 'tipo': u.tipo, 'local': local, 'merc': u.merc, 'atacante_de': de, 'opcoes': ops})
    return pend, auto


def executar(regras, estado, pendentes, ordens):
    """ordens: lista de Ordem (acao 'M' ou 'D'). Devolve (novas unidades, relatório)."""
    from .estado import Unidade
    rel = []
    por_local = {(p['reino'], p['local']): p for p in pendentes}
    escolha = {}
    for o in ordens:
        p = por_local.get((o.reino, o.local))
        if not p:
            continue
        if (o.reino, o.local) in escolha:
            o.status, o.motivo = 'anulada', 'mais de uma ordem para a mesma unidade; vale a primeira'
            continue
        if o.erro:
            o.status, o.motivo = 'anulada', o.erro
            continue
        if o.tipo != p['tipo']:
            o.status, o.motivo = 'anulada', f'a unidade em retirada em {o.local} é {p["tipo"]}'
            continue
        if o.acao == 'D':
            escolha[(o.reino, o.local)] = ('D', None, o)
        elif o.acao == 'M':
            if o.destino not in p['opcoes']:
                o.status, o.motivo = 'anulada', f'{o.destino} não é retirada possível ({", ".join(p["opcoes"])})'
                continue
            escolha[(o.reino, o.local)] = ('M', o.destino, o)
        else:
            o.status, o.motivo = 'anulada', 'na retirada só valem mover (simples) ou dispensar'
    destinos = {}
    for k, (a, d, o) in escolha.items():
        if a == 'M':
            destinos.setdefault(d, []).append(k)
    novas = []
    for p in pendentes:
        k = (p['reino'], p['local'])
        u = Unidade(p['reino'], p['tipo'], p['local'], p['merc'])
        if k not in escolha:
            rel.append(f'{u.rotulo()} dispensada: nenhuma ordem de retirada')
            continue
        a, d, o = escolha[k]
        if a == 'D':
            o.status, o.motivo = 'executada', 'dispensa voluntária'
            rel.append(f'{u.rotulo()} dispensada por ordem')
            continue
        rivais = destinos[d]
        if len(rivais) > 1:
            forcas = {kk: regras.forca(por_local[kk]['tipo']) for kk in rivais}
            mx = max(forcas.values())
            vencedores = [kk for kk, f in forcas.items() if f == mx]
            if len(vencedores) > 1 or k not in vencedores:
                o.status, o.motivo = 'impedida', f'outra unidade se retirou para {d} com força igual ou maior; dispensada'
                rel.append(f'{u.rotulo()} dispensada: conflito de retirada em {d}')
                continue
        u.local = d
        u.passagem = bool(o.passagem)
        o.status, o.motivo = 'executada', ''
        novas.append(u)
        rel.append(f'{u.reino}: {u.tipo} {p["local"]} retirou-se para {d}')
    return novas, rel
