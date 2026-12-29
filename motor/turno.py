"""Encadeamento das fases de um turno."""
from . import economia, onu, retiradas
from .dados import num
from .ordens import separar
from .resolver import resolver_movimentos


def _fmt_ordens(ords):
    linhas = []
    for o in ords:
        st = getattr(o, 'status', '') or ''
        mot = getattr(o, 'motivo', '') or ''
        linhas.append({'reino': o.reino, 'ordem': o.texto, 'status': st, 'motivo': mot})
    return linhas


def fase_ordens(mapa, regras, estado, textos):
    """textos: {reino: texto do e-mail}. Reinos sem texto ficam com todas as unidades estacionárias."""
    assert estado.fase == 'ordens', f'estado está na fase {estado.fase}'
    todas = []
    congelados = sorted(r for r in mapa.reinos if onu.congelado(estado, r))
    for r in sorted(textos):
        if r in estado.depostos or r in congelados:
            continue
        ords, _ = separar(textos[r], r, mapa)
        # Transferência fora da Fase 4 não vale e não pode aparecer no relatório público
        todas += [o for o in ords if o.acao != 'TRANSF']
    res = resolver_movimentos(mapa, regras, estado, todas)
    novo = estado.copia()
    novo.unidades = list(res.unidades_finais.values())
    pend, auto = retiradas.preparar(mapa, regras, res, estado.depostos)
    novo.retiradas = pend
    novo.regioes_empate = res.regioes_empate
    novo.fase = 'retiradas'
    rel = {
        'turno': estado.turno, 'estacao': estado.estacao, 'ano': estado.ano, 'fase': 'Fase 2 (Ordens)',
        'ordens': _fmt_ordens(todas),
        'sem_ordens': sorted(r for r in mapa.reinos if r not in textos and r not in estado.eliminados
                             and r not in estado.depostos and r not in congelados),
        'depostos': list(estado.depostos),
        'congelados': congelados,
        'movimentos': [{'de': a, 'para': d} for a, d in sorted(res.movidos.items())],
        'tentativas': [{'reino': o.reino, 'de': o.local, 'para': o.destino, 'status': o.status}
                       for o in todas if o.acao == 'M' and getattr(o, 'status', '') == 'impedida'],
        'desalojados': [{'local': l, 'atacante_de': a} for l, a in sorted(res.desalojados.items())],
        'retiradas_pendentes': pend,
        'dispensas_automaticas': auto,
        'regioes_empate': res.regioes_empate,
        'avisos': res.log,
    }
    return novo, rel


def fase_retiradas_e_atualizacao(mapa, regras, estado, textos, detalhes=None):
    """Fase 3 (e, no Outono, Fase 4 junto). textos: {reino: texto}.
    detalhes: dicionário opcional que recebe {reino: [(ordem, situação, motivo)]}; é sigiloso, só para a conferência."""
    assert estado.fase == 'retiradas', f'estado está na fase {estado.fase}'
    ords_ret, ords_f4 = [], {}
    pend_loc = {(p['reino'], p['local']) for p in estado.retiradas}
    textos = {r: v for r, v in textos.items() if r not in estado.depostos}
    for r, txt in textos.items():
        for o in separar(txt, r, mapa)[0]:
            if (r, o.local) in pend_loc and o.acao in ('M', 'D'):
                ords_ret.append(o)
            else:
                ords_f4.setdefault(r, []).append(o)
    novas, rel_ret = retiradas.executar(regras, estado, estado.retiradas, ords_ret)
    if detalhes is not None:
        for o in ords_ret:
            detalhes.setdefault(o.reino, []).append((o.texto, getattr(o, 'status', ''), getattr(o, 'motivo', '')))
    e = estado.copia()
    e.unidades = e.unidades + novas
    e.retiradas, e.regioes_empate = [], []
    rel = {'turno': e.turno, 'estacao': e.estacao, 'ano': e.ano,
           'fase': 'Fase 3 (Retiradas)' + (' e Fase 4 (Atualização)' if e.estacao == 'Outono' else ''),
           'retiradas': rel_ret, 'ordens_retirada': _fmt_ordens(ords_ret)}
    # Pilhagem ao fim da Fase 3 (no Outono é refeita adiante, depois da atualização dos Feudos)
    pil = economia.calcular_pilhagem(mapa, regras, e)
    e.pilhados = pil
    rel['pilhados'] = pil
    privado = {r: [] for r in mapa.reinos}
    if e.estacao == regras.p['producao']['estacao']:
        ganho, det = economia.producao(mapa, regras, e, pil)
        for r, v in ganho.items():
            e.tesouro[r] += v
            e.tesouro_estimado[r] = e.tesouro_estimado.get(r, 0) + v
        rel['producao'] = {r: det.get(r, {}) for r in sorted(mapa.reinos)}
        for r in mapa.reinos:
            privado[r].append(f'Produção recebida: {num(ganho.get(r, 0))} Coroas')
    fim = e.turno >= (e.turnos_total or regras.p['partida']['turnos'])
    if e.estacao == 'Outono' and not fim:
        conq = economia.atualizar_feudos(mapa, regras, e)
        rel['conquistas'] = [{'feudo': f, 'de': a, 'para': b} for f, a, b in conq]
        pub_r, priv_r = economia.renascer(mapa, regras, e, conq)
        if pub_r:
            rel['renascimentos'] = pub_r
        for r, msgs in priv_r.items():
            privado.setdefault(r, []).extend(msgs)
        for r in mapa.reinos:
            if r not in textos and r not in e.eliminados:
                ords_f4.setdefault(r, None)
            if r in e.depostos or onu.congelado(e, r):
                if ords_f4.get(r):
                    privado[r].append('Reino congelado pela ONU neste turno: as ordens da Fase 4 foram ignoradas')
                ords_f4[r] = None
        pub, priv = economia.fase4(mapa, regras, e, ords_f4)
        rel['fase4'] = pub
        # o resultado das ordens da Fase 4 revela o Tesouro (ex.: 'Coroas insuficientes'), então só vai no extrato sigiloso
        for r, v in ords_f4.items():
            for o in v or []:
                st, mot = getattr(o, 'status', '') or '', getattr(o, 'motivo', '') or ''
                privado.setdefault(r, []).append(f'Ordem "{o.texto}": {st}' + (f' ({mot})' if mot else ''))
                if detalhes is not None:
                    detalhes.setdefault(r, []).append((o.texto, st, mot))
        for r, msgs in priv.items():
            privado.setdefault(r, []).extend(msgs)
    elif e.estacao == 'Outono' and fim:
        rel['conquistas'] = [{'feudo': f, 'de': a, 'para': b} for f, a, b in economia.atualizar_feudos(mapa, regras, e)]
    elif ords_f4:
        for r, v in ords_f4.items():
            privado.setdefault(r, []).extend(f'Ordem "{o.texto}": ignorada (na Primavera só há retiradas)' for o in v or [])
    if e.estacao == 'Outono':
        # os Feudos mudaram de dono: quem conquistou não pilha o que agora é seu, e quem perdeu pilha se continuar lá dentro
        e.pilhados = rel['pilhados'] = economia.calcular_pilhagem(mapa, regras, e)
    rel['indicadores'] = economia.indicadores(mapa, regras, e)
    # avanço do calendário
    if fim:
        e.fase = 'encerrada'
        rel['placar'] = economia.pontos_de_vitoria(mapa, regras, e)
        # fim da partida: o registro sigiloso é revelado a todos
        rel['revelacao'] = {'tesouros': {r: e.tesouro.get(r, 0) for r in sorted(mapa.reinos) if r not in e.sem_jogador},
                            'transferencias': list(e.transferencias)}
    else:
        e.fase = 'ordens'
        if e.estacao == 'Primavera':
            e.estacao = 'Outono'
        else:
            e.estacao = 'Primavera'
            e.ano += 1
        e.turno += 1
    for r in mapa.reinos:
        privado[r].append(f'Tesouro atual: {num(e.tesouro[r])} Coroas')
    e.registro.append({'turno': estado.turno, 'estacao': estado.estacao, 'ano': estado.ano,
                       'indicadores': rel['indicadores']})
    return e, rel, privado
