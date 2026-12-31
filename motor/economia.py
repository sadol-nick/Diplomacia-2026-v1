"""Fim da Fase 3 (Pilhagem e Produção) e Fase 4 (Atualização dos Feudos)."""
import math
from collections import defaultdict

from .dados import conta, num
from .estado import Unidade


# ------------------------------------------------------------------ indicadores
def recrutamento(mapa, regras, estado, reino):
    return sum(regras.recrutamento_feudo(len(mapa.feudos[f].territorios)) for f in estado.feudos_de(reino))


def tn(regras, estado, reino):
    return sum(regras.niveis[estado.niveis[f]].tn for f in estado.feudos_de(reino))


def producao_territorio(mapa, regras, estado, t):
    return regras.niveis[estado.niveis[mapa.feudo_de(t)]].producao


def custo_regular(regras, unidades, reino):
    return sum(regras.unidades[u.tipo].custo_recrutamento for u in unidades if u.reino == reino and not u.merc)


def indicadores(mapa, regras, estado):
    """Tabela pública por Reino."""
    out = {}
    for r in sorted(mapa.reinos):
        if r in getattr(estado, 'sem_jogador', []):
            continue
        fs = estado.feudos_de(r)
        t = tn(regras, estado, r)
        us = [u for u in estado.unidades if u.reino == r]
        out[r] = {
            'feudos': len(fs),
            'territorios': sum(len(mapa.feudos[f].territorios) for f in fs),
            'recrutamento': recrutamento(mapa, regras, estado, r),
            'custo_unidades': custo_regular(regras, estado.unidades, r),
            'tn': t,
            'limite_I': regras.limite('I', t),
            'limite_K': regras.limite('K', t),
            'unidades': {tp: sum(1 for u in us if u.tipo == tp) for tp in regras.unidades},
            'mercenarios': sum(1 for u in us if u.merc),
            'titulos': [sum(1 for f in fs if estado.niveis.get(f, 0) == n.nivel) for n in regras.niveis],
            'producao_anual': sum(regras.niveis[estado.niveis[f]].producao * len(mapa.feudos[f].territorios) for f in fs),
            'tesouro_estimado': estado.tesouro_estimado.get(r, 0),
        }
    return out


# ------------------------------------------------------------------ Pilhagem (modelo v5)
def calcular_pilhagem(mapa, regras, estado):
    """território -> Reino que recebe a Produção, segundo a situação ao fim da Fase 3; None: Unidade neutra em cima, ninguém recebe."""
    pil = {}
    ocup = {u.local: u for u in estado.unidades if mapa.eh_terra(u.local)}
    castelo_tomado = {}
    for f in mapa.feudos.values():
        u = ocup.get(f.castelo)
        dono = estado.donos.get(f.sigla)
        if u and u.reino and not u.passagem and u.reino != dono and regras.p['pilhagem']['castelo_ocupado_pilha_feudo']:
            castelo_tomado[f.sigla] = u.reino
    for t in mapa.territorios:
        f = mapa.feudo_de(t)
        dono = estado.donos.get(f)
        u = ocup.get(t)
        if u and u.reino is None and regras.p['pilhagem'].get('unidades_neutras_pilham', True):
            if dono is not None:
                pil[t] = None
            continue
        if u and u.reino and not u.passagem and u.reino != dono:
            if dono is None and not regras.p['pilhagem']['neutros_produzem_para_ocupante']:
                continue
            pil[t] = u.reino
        elif f in castelo_tomado:
            # Castelo ocupado por inimigo pilha o Feudo todo, até os Campos vazios ou com unidades do próprio dono
            if dono is None and not regras.p['pilhagem']['neutros_produzem_para_ocupante']:
                continue
            pil[t] = castelo_tomado[f]
    return pil


def producao(mapa, regras, estado, pilhados):
    ganho = defaultdict(float)
    detalhe = defaultdict(lambda: {'proprios': 0.0, 'pilhagem': 0.0, 'perdido': 0.0})
    for f in mapa.feudos.values():
        dono = estado.donos.get(f.sigla)
        for t in f.territorios:
            v = producao_territorio(mapa, regras, estado, t)
            if t in pilhados:
                if pilhados[t] is not None:
                    ganho[pilhados[t]] += v
                    detalhe[pilhados[t]]['pilhagem'] += v
                if dono:
                    detalhe[dono]['perdido'] += v
            elif dono:
                ganho[dono] += v
                detalhe[dono]['proprios'] += v
    return dict(ganho), {k: dict(v) for k, v in detalhe.items()}


# ------------------------------------------------------------------ Fase 4
def atualizar_feudos(mapa, regras, estado):
    """Conquistas: Castelo ocupado ao fim da Fase 3 do Outono por unidade que não está de Passagem."""
    mudancas = []
    ocup = {u.local: u for u in estado.unidades}
    for f in mapa.feudos.values():
        u = ocup.get(f.castelo)
        if u and u.reino and not u.passagem and estado.donos.get(f.sigla) != u.reino:
            mudancas.append((f.sigla, estado.donos.get(f.sigla), u.reino))
            estado.donos[f.sigla] = u.reino
    return mudancas


def previsto(mapa, regras, estado):
    """No Outono, enquanto se espera a Fase 3 e 4, devolve uma cópia com os Feudos já de quem está no Castelo, que é como a
    Fase 4 será julgada. Só para mostrar: uma retirada ainda pode mudar um Castelo. Fora dessa hora, devolve o próprio estado."""
    if estado.fase != 'retiradas' or estado.estacao != 'Outono':
        return estado
    e = estado.copia()
    atualizar_feudos(mapa, regras, e)
    return e


# ------------------------------------------------------------------ Deposição Real e renascimento
def depor(estado, reino, regras):
    """Jogador abandonou: mercenários dispensados, demais unidades ficam estacionárias para sempre."""
    msgs = []
    if reino in estado.depostos:
        return msgs
    estado.depostos.append(reino)
    if regras.p.get('deposicao', {}).get('dispensar_mercenarios', True):
        for u in [u for u in estado.unidades if u.reino == reino and u.merc]:
            estado.unidades.remove(u)
            msgs.append(f'{reino}: {_nome(regras, u.tipo, True)} em {u.local} dispensada (Deposição Real)')
    msgs.insert(0, f'{reino}: Deposição Real; as unidades restantes ficam estacionárias até o fim da partida')
    return msgs


def _distancias(mapa, origens):
    """Menor número de passos (exército ou nau) de qualquer região de origem até cada região."""
    from collections import deque
    viz = {}
    for tab in (mapa.exercito, mapa.nau):
        for a, bs in tab.items():
            viz.setdefault(a, set()).update(bs)
            for b in bs:
                viz.setdefault(b, set()).add(a)
    dist = {o: 0 for o in origens}
    fila = deque(origens)
    while fila:
        a = fila.popleft()
        for b in viz.get(a, ()):
            if b not in dist:
                dist[b] = dist[a] + 1
                fila.append(b)
    return dist


def renascer(mapa, regras, estado, conquistas):
    """Reinos que ficaram sem Feudos neste Outono. Devolve (público, privado por Reino)."""
    cfg = regras.p.get('renascimento', {})
    pub, priv = [], defaultdict(list)
    if not cfg.get('ativo', True):
        return pub, priv
    for r in sorted(mapa.reinos):
        if r in estado.eliminados or r in estado.depostos or estado.feudos_de(r):
            continue
        for u in [u for u in estado.unidades if u.reino == r and u.merc]:
            estado.unidades.remove(u)
            pub.append(f'{r}: {_nome(regras, u.tipo, True)} em {u.local} dispensada (Reino sem Feudos)')
        tomadores = sorted({b for f, a, b in conquistas if a == r})
        if cfg.get('tesouro_para_conquistadores', True) and tomadores and estado.tesouro.get(r, 0) > 0:
            parte = estado.tesouro[r] / len(tomadores)
            for t in tomadores:
                estado.tesouro[t] += parte
                priv[t].append(f'Recebidas {num(parte)} Coroas do Tesouro de {r}, que ficou sem Feudos')
            priv[r].append(f'Seu Tesouro ({num(estado.tesouro[r])} Coroas) foi repartido entre {", ".join(tomadores)}')
            estado.tesouro[r] = 0
            pub.append(f'{r}: Tesouro repartido igualmente entre {", ".join(tomadores)}')
        neutros = [f for f in mapa.feudos.values() if estado.donos.get(f.sigla) is None]
        if not neutros:
            estado.eliminados.append(r)
            for u in [u for u in estado.unidades if u.reino == r]:
                estado.unidades.remove(u)
            pub.append(f'{r}: eliminado da partida (não há Feudos neutros)')
            continue
        origens = [t for f in mapa.feudos.values() if estado.donos.get(f.sigla) not in (None, r) for t in f.territorios]
        dist = _distancias(mapa, origens)
        def chave(f):
            d = min(dist.get(t, 10 ** 6) for t in f.territorios)
            return (-d, f.nome)
        alvo = sorted(neutros, key=chave)[0]
        estado.donos[alvo.sigla] = r
        if cfg.get('neutros_no_feudo', 'dispensar') == 'dispensar':
            for u in [u for u in estado.unidades if u.reino is None and u.local in alvo.territorios]:
                estado.unidades.remove(u)
        pub.append(f'{r}: a dinastia ressurge em {alvo.nome} ({alvo.sigla})')
    return pub, priv


def _nome(regras, tipo, merc):
    t = regras.unidades[tipo]
    return t.nome + ((' mercenário' if t.genero == 'm' else ' mercenária') if merc else '')


def _erro_castelo(mapa, regras, E, r, o):
    if not mapa.eh_castelo(o.local):
        return 'unidades só são criadas em Castelos'
    if E.donos.get(mapa.feudo_de(o.local)) != r:
        return f'o Castelo {o.local} não é de {r}'
    if E.unidade_em(o.local) is not None:
        return f'o Castelo {o.local} está ocupado'
    if regras.unidades[o.tipo].meio == 'mar' and not mapa.costeiro(o.local):
        return 'Naus só são criadas em Castelos costeiros'
    return ''


def _chave_dispensa(mapa, regras, u):
    # primeiro as mais caras; depois as fora de Castelos; depois ordem alfabética da região
    return (regras.unidades[u.tipo].ordem_dispensa, 0 if not mapa.eh_castelo(u.local) else 1, u.local)


def fase4(mapa, regras, estado, ordens_por_reino, mercs_novos_no_turno=()):
    """Executa as ordens da Fase 4. ordens_por_reino: {reino: [Ordem]} (None = não enviou).
    Altera o estado. Devolve relatório público e relatórios privados por Reino."""
    pub, priv = [], defaultdict(list)
    tes = estado.tesouro
    E = estado
    elev_p = regras.p['economia']['elevacao_um_nivel_por_turno']
    for r in sorted(mapa.reinos):
        if r in E.eliminados:
            continue
        ords = ordens_por_reino.get(r)
        enviou = ords is not None
        ords = ords or []
        # 1) dispensas ordenadas
        for o in ords:
            if o.acao != 'D':
                continue
            u = E.unidade_em(o.local)
            if o.erro or not u or u.reino != r or u.tipo != o.tipo:
                o.status, o.motivo = 'anulada', o.erro or f'não há {o.tipo} de {r} em {o.local}'
                continue
            E.unidades.remove(u)
            o.status, o.motivo = 'executada', ''
            pub.append(f'{r}: {_nome(regras, u.tipo, u.merc)} em {u.local} dispensada')
        # 2) simula a prioridade de gastos (renovação > criação de mercenários > ETN > transferências)
        #    com o Tesouro próprio, para saber quais transferências cabem
        saldo = tes[r]
        mercs = sorted([u for u in E.unidades if u.reino == r and u.merc], key=lambda u: _chave_dispensa(mapa, regras, u))
        total = sum(regras.unidades[u.tipo].custo_mercenario for u in mercs)
        while mercs and total > saldo:
            total -= regras.unidades[mercs.pop(0).tipo].custo_mercenario
        saldo -= total
        usados = set()
        for o in sorted([o for o in ords if o.acao == 'CRIAR' and o.merc and not o.erro],
                        key=lambda o: (regras.unidades[o.tipo].custo_mercenario, o.seq)):
            c = regras.unidades[o.tipo].custo_mercenario
            if not _erro_castelo(mapa, regras, E, r, o) and o.local not in usados and c <= saldo:
                saldo -= c
                usados.add(o.local)
        elevados = set()
        for o in [o for o in ords if o.acao == 'ETN' and not o.erro]:
            f = o.feudo
            if E.donos.get(f) == r and E.niveis[f] + 1 < len(regras.niveis) and f not in elevados:
                c = regras.niveis[E.niveis[f] + 1].custo_elevacao
                if c <= saldo:
                    saldo -= c
                    elevados.add(f)
        transf = sorted([o for o in ords if o.acao == 'TRANSF' and not o.erro], key=lambda o: (o.valor, o.seq))
        for o in transf:
            if o.reino_destino == r:
                o.status, o.motivo = 'anulada', 'transferência para o próprio Reino'
                continue
            if o.reino_destino in E.eliminados or o.reino_destino in E.sem_jogador or o.reino_destino in E.depostos:
                o.status, o.motivo = 'anulada', f'{o.reino_destino} não está em jogo'
                continue
            o._exec = o.valor <= saldo
            if o._exec:
                saldo -= o.valor
        # guarda para executar depois de todos calcularem (transferências contam antes das demais ordens)
        priv[r]  # garante a chave
        estado._pendente = getattr(estado, '_pendente', {})
        estado._pendente[r] = (ords, enviou, transf)
    # 3) transferências (sigilosas: só no relatório privado)
    for r, (ords, enviou, transf) in estado._pendente.items():
        for o in transf:
            if getattr(o, '_exec', False):
                tes[r] -= o.valor
                tes[o.reino_destino] += o.valor
                E.transferencias.append({'turno': E.turno, 'estacao': E.estacao, 'ano': E.ano,
                                         'de': r, 'para': o.reino_destino, 'valor': o.valor})
                o.status, o.motivo = 'executada', ''
                priv[r].append(f'Transferência de {num(o.valor)} Coroas a {o.reino_destino}: executada')
                priv[o.reino_destino].append(f'Recebidas {num(o.valor)} Coroas de {r}')
            elif getattr(o, 'status', '') != 'anulada':
                o.status, o.motivo = 'anulada', 'Coroas insuficientes (não há transferência parcial)'
                priv[r].append(f'Transferência de {num(o.valor)} Coroas a {o.reino_destino}: anulada por falta de Coroas')
    # 4) por Reino: renovação, criação de mercenários, ETN, unidades regulares, dispensas automáticas
    for r, (ords, enviou, transf) in estado._pendente.items():
        # renovação automática (mercenários contratados antes deste turno)
        mercs = sorted([u for u in E.unidades if u.reino == r and u.merc], key=lambda u: _chave_dispensa(mapa, regras, u))
        for u in mercs:
            c = regras.unidades[u.tipo].custo_mercenario
        total = sum(regras.unidades[u.tipo].custo_mercenario for u in mercs)
        while mercs and total > tes[r]:
            u = mercs.pop(0)
            total -= regras.unidades[u.tipo].custo_mercenario
            E.unidades.remove(u)
            pub.append(f'{r}: {_nome(regras, u.tipo, True)} em {u.local} deixa o jogo (contrato encerrado)')
        tes[r] -= total
        E.tesouro_estimado[r] = E.tesouro_estimado.get(r, 0) - total
        if mercs:
            priv[r].append(f'Renovação de {conta(len(mercs), "contrato", "contratos")} de Mercenários: {num(total)} Coroas')
        def castelo_ok(o):
            return _erro_castelo(mapa, regras, E, r, o)
        # criação de mercenários (prioridade por custo crescente)
        criar_m = sorted([o for o in ords if o.acao == 'CRIAR' and o.merc],
                         key=lambda o: (regras.unidades[o.tipo].custo_mercenario if not o.erro else 0, o.seq))
        for o in criar_m:
            if o.erro:
                o.status, o.motivo = 'anulada', o.erro
                continue
            err = castelo_ok(o)
            c = regras.unidades[o.tipo].custo_mercenario
            if err:
                o.status, o.motivo = 'anulada', err
            elif c > tes[r]:
                o.status, o.motivo = 'anulada', 'Coroas insuficientes'
                priv[r].append(f'Criação de {o.tipo} M {o.local}: anulada por falta de Coroas')
            else:
                tes[r] -= c
                E.tesouro_estimado[r] = E.tesouro_estimado.get(r, 0) - c
                E.unidades.append(Unidade(r, o.tipo, o.local, True))
                o.status, o.motivo = 'executada', ''
                pub.append(f'{r}: nova unidade {_nome(regras, o.tipo, True)} em {o.local}')
        # elevação de título
        for o in [o for o in ords if o.acao == 'ETN']:
            if o.erro:
                o.status, o.motivo = 'anulada', o.erro
                continue
            f = o.feudo
            if E.donos.get(f) != r:
                o.status, o.motivo = 'anulada', f'o Feudo {f} não é de {r}'
                continue
            if E.niveis[f] + 1 >= len(regras.niveis):
                o.status, o.motivo = 'anulada', 'o Feudo já está no nível máximo'
                continue
            if elev_p and f in E.elevado_neste_turno:
                o.status, o.motivo = 'anulada', 'só um nível por Feudo por turno'
                continue
            c = regras.niveis[E.niveis[f] + 1].custo_elevacao
            if c > tes[r]:
                o.status, o.motivo = 'anulada', 'Coroas insuficientes'
                priv[r].append(f'Elevação de {f}: anulada por falta de Coroas')
                continue
            tes[r] -= c
            E.tesouro_estimado[r] = E.tesouro_estimado.get(r, 0) - c
            E.niveis[f] += 1
            E.elevado_neste_turno.append(f)
            o.status, o.motivo = 'executada', ''
            pub.append(f'{r}: {mapa.feudos[f].nome} elevado a {regras.niveis[E.niveis[f]].hierarquia}')
        # unidades regulares: limites de TN e Recrutamento, na ordem da mensagem
        rec = recrutamento(mapa, regras, E, r)
        t = tn(regras, E, r)
        for o in sorted([o for o in ords if o.acao == 'CRIAR' and not o.merc], key=lambda o: o.seq):
            if o.erro:
                o.status, o.motivo = 'anulada', o.erro
                continue
            err = castelo_ok(o)
            if err:
                o.status, o.motivo = 'anulada', err
                continue
            letra = regras.unidades[o.tipo].limitada_por_tn
            if letra:
                n = sum(1 for u in E.unidades if u.reino == r and not u.merc and u.tipo == o.tipo)
                if n + 1 > regras.limite(letra, t):
                    o.status, o.motivo = 'anulada', f'limite de {regras.unidades[o.tipo].nome} pela TN ({regras.limite(letra, t)})'
                    continue
            if custo_regular(regras, E.unidades, r) + regras.unidades[o.tipo].custo_recrutamento > rec + 1e-9:
                o.status, o.motivo = 'anulada', f'Recrutamento insuficiente ({num(rec)})'
                continue
            E.unidades.append(Unidade(r, o.tipo, o.local))
            o.status, o.motivo = 'executada', ''
            pub.append(f'{r}: nova unidade {_nome(regras, o.tipo, False)} em {o.local}')
        # dispensas automáticas: primeiro excesso pela TN, depois pelo Recrutamento
        for letra_tipo in [tp for tp, d in regras.unidades.items() if d.limitada_por_tn]:
            letra = regras.unidades[letra_tipo].limitada_por_tn
            us = sorted([u for u in E.unidades if u.reino == r and not u.merc and u.tipo == letra_tipo],
                        key=lambda u: (0 if not mapa.eh_castelo(u.local) else 1, u.local))
            while len(us) > regras.limite(letra, t):
                u = us.pop(0)
                E.unidades.remove(u)
                pub.append(f'{r}: {_nome(regras, u.tipo, u.merc)} em {u.local} dispensada automaticamente (acima do limite da TN)')
        us = sorted([u for u in E.unidades if u.reino == r and not u.merc], key=lambda u: _chave_dispensa(mapa, regras, u))
        while us and custo_regular(regras, E.unidades, r) > rec + 1e-9:
            u = us.pop(0)
            E.unidades.remove(u)
            pub.append(f'{r}: {_nome(regras, u.tipo, u.merc)} em {u.local} dispensada automaticamente (Recrutamento insuficiente)')
        for o in ords:
            if not getattr(o, 'status', ''):
                o.status, o.motivo = 'anulada', o.erro or 'ordem que não vale na Fase 4'
    del estado._pendente
    E.elevado_neste_turno = []
    return pub, dict(priv)


def pontos_de_vitoria(mapa, regras, estado):
    """Placar já em ordem de classificação, com os critérios de desempate das regras (PV, TN, Feudos, Territórios).
    Reino com Deposição Real aparece no fim, sem posição: o jogador saiu da partida."""
    p = regras.p['pontos_vitoria']
    linhas = {}
    for r in sorted(mapa.reinos):
        if r in getattr(estado, 'sem_jogador', []):
            continue
        t = estado.tesouro[r] * p['fator_tesouro']
        if p['arredondar_tesouro'] == 'baixo':
            t = math.floor(t)
        elif p['arredondar_tesouro'] == 'cima':
            t = math.ceil(t)
        fs = estado.feudos_de(r)
        perda = estado.onu.get(r, {}).get('pv', 0)
        linhas[r] = {'pv': p['peso_tn'] * tn(regras, estado, r) + t - perda, 'tn': tn(regras, estado, r), 'feudos': len(fs),
                     'tesouro': estado.tesouro[r], 'perda_onu': perda, 'deposto': r in estado.depostos,
                     'territorios': sum(len(mapa.feudos[f].territorios) for f in fs)}
    criterio = lambda r: tuple(-linhas[r][c] for c in p['desempate'])
    ordem = sorted(linhas, key=lambda r: (linhas[r]['deposto'], criterio(r), r))
    out, pos, ant = {}, 0, None
    for i, r in enumerate(ordem, 1):
        d = linhas[r]
        if d['deposto']:
            d['posicao'] = None
        else:
            if criterio(r) != ant:
                pos, ant = i, criterio(r)
            d['posicao'] = pos
        out[r] = d
    return out
