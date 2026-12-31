"""Dois anos de partida no mapa real, do estado inicial à conquista de um Feudo neutro."""
from motor.dados import carregar_mapa, carregar_regras
from motor.estado import estado_inicial
from motor import turno

M, R = carregar_mapa(), carregar_regras()


def jogar_turno(e, ordens, retiradas=None, mapa=None):
    mapa = mapa or M
    e, rel2 = turno.fase_ordens(mapa, R, e, ordens)
    e, rel3, priv = turno.fase_retiradas_e_atualizacao(mapa, R, e, retiradas or {})
    return e, rel2, rel3, priv


def test_estado_inicial():
    e = estado_inicial(M, R)
    assert len(e.unidades) == 18 + 41 + 9                  # Champagne começa sem guarnição no Castelo
    assert e.unidade_em('Chm1') is None and e.unidade_em('Chm2').tipo == 'I'
    for r in M.reinos:
        us = [u for u in e.unidades if u.reino == r]
        assert sorted(u.tipo for u in us) == ['A', 'A', 'I']
        assert len(e.feudos_de(r)) == 3


def test_estado_inicial_com_5_jogadores():
    c5 = R.p['jogadores']['com_5']
    e = estado_inicial(M, R, sem_jogador=c5['sem_jogador'], guarnicoes=c5['guarnicoes'])
    assert e.sem_jogador == ['Portugal'] and 'Portugal' in e.eliminados
    assert all(e.donos[f] is None for f in ('Por', 'Ale', 'Alg'))
    assert not [u for u in e.unidades if u.reino == 'Portugal']
    for loc in ('Por1', 'Ale1', 'Alg1', 'Sev1', 'Tol1', 'Ast1'):
        u = e.unidade_em(loc)
        assert u.reino is None and u.tipo == 'K'
    assert len(e.unidades) == 15 + 41 + 3 + 9
    from motor import economia
    assert 'Portugal' not in economia.indicadores(M, R, e) and 'Portugal' not in economia.pontos_de_vitoria(M, R, e)


def test_dois_anos_conquista_de_navarra():
    e = estado_inicial(M, R)
    # T1 Primavera
    e, rel2, rel3, priv = jogar_turno(e, {'Aragón': 'I Ara1-Ara2\nA Val1-Ara1'})
    assert e.tesouro['Aragón'] == 10 and e.estacao == 'Outono'
    assert e.tesouro_estimado['Aragón'] == 10
    # T2 Outono
    e, *_ = jogar_turno(e, {'Aragón': 'A Ara1-Ara3'})
    assert e.estacao == 'Primavera' and e.turno == 3
    # T3 Primavera: ataque ao Castelo neutro de Navarra (2 + 1 contra Arqueiro na Paliçada, 2)
    e, rel2, rel3, priv = jogar_turno(e, {'Aragón': 'I Ara2-Nav1\nA Ara3 S I Ara2-Nav1'})
    assert {'de': 'Ara2', 'para': 'Nav1'} in rel2['movimentos']
    assert any('neutra desalojada' in a['motivo'] for a in rel2['dispensas_automaticas'])
    assert all(rel3['pilhados'][t] == 'Aragón' for t in M.feudos['Nav'].territorios)
    assert e.tesouro['Aragón'] == 10 + 10 + 3
    # T4 Outono: Castelo ocupado ao fim do Outono -> Navarra passa a Aragón; nova unidade em Ara1
    e, rel2, rel3, priv = jogar_turno(e, {'Aragón': 'I Nav1 E'}, {'Aragón': 'A Ara1'})
    assert e.donos['Nav'] == 'Aragón'
    assert {'feudo': 'Nav', 'de': None, 'para': 'Aragón'} in rel3['conquistas']
    assert e.unidade_em('Ara1') and e.unidade_em('Ara1').reino == 'Aragón'
    ind = rel3['indicadores']['Aragón']
    assert ind['feudos'] == 4 and ind['recrutamento'] == 4.5 and ind['custo_unidades'] == 4.5


def test_fase4_limites_e_mercenarios():
    e = estado_inicial(M, R)
    e.tesouro['London'] = 20
    e.estacao, e.turno = 'Outono', 2
    e, rel2 = turno.fase_ordens(M, R, e, {})
    # tenta criar unidade regular sem Recrutamento, um mercenário, elevar título e transferir
    e, rel3, priv = turno.fase_retiradas_e_atualizacao(M, R, e, {
        'London': 'A Lon2\nETN Lon\nTransferir 5 Coroas a Fas\nN M Ham1'})
    ext = '\n'.join(priv['London'])
    assert 'Ordem "A Lon2": anulada' in ext                 # não é Castelo
    assert 'Ordem "ETN Lon": executada' in ext               # 16 Coroas
    assert 'Ordem "N M Ham1": anulada' in ext                # Castelo ocupado pelo Arqueiro inicial
    assert 'Ordem "Transferir 5 Coroas a Fas": anulada' in ext   # sobram 4 após a elevação
    assert 'Transferir' not in str(rel3)                     # nada sigiloso no relatório público
    assert e.tesouro['London'] == 4 and e.niveis['Lon'] == 1
    assert e.tesouro_estimado['London'] == -16              # público não vê o saldo real


def test_deposicao_real():
    from motor import economia
    from motor.estado import Unidade
    e = estado_inicial(M, R)
    e.unidades.append(Unidade('Portugal', 'A', 'Por2', merc=True))
    msgs = economia.depor(e, 'Portugal', R)
    assert not any(u.merc for u in e.unidades if u.reino == 'Portugal')
    assert 'Portugal' in e.depostos and len(msgs) == 2
    # ordens do deposto são ignoradas; ele não aparece como "sem ordens"
    e, rel2 = turno.fase_ordens(M, R, e, {'Portugal': 'I Por1-Por2'})
    assert e.unidade_em('Por1').reino == 'Portugal'
    assert 'Portugal' not in rel2['sem_ordens'] and rel2['depostos'] == ['Portugal']


def test_renascimento_no_feudo_neutro_mais_distante():
    from motor import economia
    e = estado_inicial(M, R)
    e.tesouro['Fas'] = 9
    # Portugal perde os três Feudos para Fas e Aragón neste Outono
    conq = [('Por', 'Portugal', 'Fas'), ('Ale', 'Portugal', 'Fas'), ('Alg', 'Portugal', 'Aragón')]
    for f, a, b in conq:
        e.donos[f] = b
    e.tesouro['Portugal'] = 12
    pub, priv = economia.renascer(M, R, e, conq)
    novo = e.feudos_de('Portugal')
    assert len(novo) == 1 and M.feudos[novo[0]].reino_origem is None
    assert e.tesouro['Portugal'] == 0 and e.tesouro['Fas'] == 9 + 6 and e.tesouro['Aragón'] == 6
    assert any('ressurge' in x for x in pub)
    assert not any(u.reino is None and u.local in M.feudos[novo[0]].territorios for u in e.unidades)
    # Distância: nenhum outro Feudo neutro fica mais longe dos Reinos do que o escolhido
    origens = [t for f in M.feudos.values() if e.donos.get(f.sigla) not in (None, 'Portugal') and f.sigla != novo[0] for t in f.territorios]
    d = economia._distancias(M, origens)
    dn = min(d[t] for t in M.feudos[novo[0]].territorios)
    for f in M.feudos.values():
        if e.donos.get(f.sigla) is None:
            assert min(d[t] for t in f.territorios) <= dn


def test_mapa_reduzido_de_4_jogadores():
    from motor.dados import carregar_mapa
    c4 = R.p['jogadores']['com_4']
    m4 = carregar_mapa(c4['mapa'])
    assert sorted(m4.reinos) == ['Aquitaine', 'Aragón', 'Portugal', 'Île-de-France']
    assert len(m4.feudos) == 39 and 'Lon' not in m4.feudos and 'Mal' not in m4.feudos and 'Sar' not in m4.feudos
    assert m4.feudos['Gra'].territorios == ['Gra1', 'Gra2', 'Gra3'] and m4.feudos['Gra'].castelo == 'Gra1'
    assert any(d.startswith('Gra') for t in m4.feudos['Sev'].territorios for d in m4.exercito.get(t, ()))
    assert not any(d.startswith('Tan') for ds in m4.exercito.values() for d in ds)       # sem travessia de Gibraltar
    e = estado_inicial(m4, R, arquivo=c4['posicao'])
    assert e.mapa == 'mapa_4j' and len(e.unidades) == 45
    assert e.unidade_em('Chm1') is None and e.unidade_em('Lim1') is None and e.unidade_em('Sep1') is None and e.unidade_em('Gra1').tipo == 'A'
    for r in m4.reinos:
        assert sorted(u.tipo for u in e.unidades if u.reino == r) == ['A', 'A', 'I']
    # um turno resolvido no mapa reduzido
    assert 'Mur2' in m4.exercito['Val3'] and 'Mur3' in m4.exercito['Val2']          # fronteiras herdadas da fusão
    e2, rel2, rel3, priv = jogar_turno(e, {'Portugal': 'I Por1-Por2', 'Aragón': 'A Val1-Val2'}, mapa=m4)
    e3, rel2, rel3, priv = jogar_turno(e2, {'Aragón': 'A Val2-Mur3'}, mapa=m4)
    assert e3.unidade_em('Por2').reino == 'Portugal' and e3.unidade_em('Mur3').reino == 'Aragón'


def test_fim_revela_tesouros_e_transferencias_e_desconta_pv_da_onu():
    from motor import onu
    e = estado_inicial(M, R)
    e.turnos_total = 3
    onu.aplicar(M, R, e, 'onu_condenar', 'Fas', 'grave')        # 3ª pena: congelamento no Turno 1
    onu.aplicar(M, R, e, 'onu_condenar', 'Fas')                 # 4ª: perda de 15 PV e mais congelamento
    assert e.onu['Fas']['pv'] == 15 and onu.congelado(e, 'Fas', 1) and onu.congelado(e, 'Fas', 3)
    e, *_ = jogar_turno(e, {'Fas': 'A Tan1-Tan2'})
    assert e.unidade_em('Tan1').reino == 'Fas'                    # congelado: ordem ignorada
    e, *_ = jogar_turno(e, {}, {'London': 'Transferir 3 Coroas a Aragón'})    # Fase 4 do Outono
    e, rel2, rel3, priv = jogar_turno(e, {})                                  # Turno 3: último
    assert e.fase == 'encerrada'
    p = rel3['placar']
    assert p['Fas']['perda_onu'] == 15 and p['Fas']['pv'] == 5 * p['Fas']['tn'] + p['Fas']['tesouro'] // 2 - 15
    rev = rel3['revelacao']
    assert rev['tesouros']['Aragón'] == p['Aragón']['tesouro']
    assert rev['transferencias'] == [{'turno': 2, 'estacao': 'Outono', 'ano': 1187, 'de': 'London', 'para': 'Aragón', 'valor': 3}]
