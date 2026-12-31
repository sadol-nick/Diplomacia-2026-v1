"""Pontos das regras finais (v5.0 aprovada) que não vêm de um exemplo do livro."""
from motor import economia, onu, relatorio, turno
from motor.dados import carregar_mapa, carregar_regras
from motor.estado import Unidade, estado_inicial
from testes.util import jogar, minimapa, st

M, R = carregar_mapa(), carregar_regras()


def _vazio():
    e = estado_inicial(M, R)
    e.unidades = []
    return e


# ---------------------------------------------------------------- Pilhagem
def test_castelo_ocupado_pilha_o_feudo_todo_mesmo_com_unidade_do_dono_num_campo():
    e = _vazio()
    e.unidades += [Unidade('Fas', 'K', 'Ara1'), Unidade('Aragón', 'A', 'Ara2'), Unidade('Portugal', 'A', 'Ara3')]
    pil = economia.calcular_pilhagem(M, R, e)
    assert pil == {'Ara1': 'Fas', 'Ara2': 'Fas', 'Ara3': 'Portugal', 'Ara4': 'Fas'}


def test_no_outono_a_pilhagem_e_refeita_depois_da_conquista():
    """Aragón tem o Castelo; Fas o toma e outros Reinos ficam nos Campos."""
    def fim(estacao, f4=None):
        e = _vazio()
        e.turno, e.estacao, e.fase = (2, 'Outono', 'retiradas') if estacao == 'Outono' else (1, 'Primavera', 'retiradas')
        e.unidades += [Unidade('Fas', 'A', 'Ara1'), Unidade('Aragón', 'A', 'Ara2'), Unidade('Portugal', 'A', 'Ara3')]
        return turno.fase_retiradas_e_atualizacao(M, R, e, f4 or {})
    # Primavera: o Feudo ainda é de Aragón, então o Castelo ocupado pilha tudo, e a Produção vai junto
    e, rel, _ = fim('Primavera')
    assert e.donos['Ara'] == 'Aragón'
    assert e.pilhados == rel['pilhados'] == {'Ara1': 'Fas', 'Ara2': 'Fas', 'Ara3': 'Portugal', 'Ara4': 'Fas'}
    # Outono: o Feudo passa a Fas, que não pilha o que é seu; quem ficou nos Campos é que pilha
    e, rel, _ = fim('Outono')
    assert e.donos['Ara'] == 'Fas'
    assert e.pilhados == rel['pilhados'] == {'Ara2': 'Aragón', 'Ara3': 'Portugal'}
    # unidade dispensada na Fase 4 deixa de pilhar
    e, rel, _ = fim('Outono', {'Portugal': 'A Ara3 D'})
    assert e.pilhados == {'Ara2': 'Aragón'}


def test_campo_ocupado_pelo_dono_nao_e_pilhado_se_o_castelo_e_dele():
    e = _vazio()
    e.unidades += [Unidade('Aragón', 'A', 'Ara2'), Unidade('Fas', 'A', 'Ara3')]
    assert economia.calcular_pilhagem(M, R, e) == {'Ara3': 'Fas'}


def test_unidade_neutra_pilha_e_ninguem_recebe():
    """Bretagne é de Île-de-France, mas a Infantaria neutra continua em Bre3."""
    e = _vazio()
    e.donos['Bre'] = 'Île-de-France'
    e.fase = 'retiradas'
    e.unidades += [Unidade(None, 'I', 'Bre3'), Unidade(None, 'I', 'Cas3')]          # Castilla é neutra: nada a pilhar
    assert economia.calcular_pilhagem(M, R, e) == {'Bre3': None}
    sem = e.copia()
    sem.unidades = []
    antes = {r: economia.producao(M, R, sem, {})[0].get(r, 0) for r in M.reinos}
    ganho, det = economia.producao(M, R, e, {'Bre3': None})
    assert ganho['Île-de-France'] == antes['Île-de-France'] - 1 and sum(ganho.values()) == sum(antes.values()) - 1
    assert det['Île-de-France']['perdido'] == 1 and None not in det
    _, rel, priv = turno.fase_retiradas_e_atualizacao(M, R, e, {})
    assert rel['pilhados'] == {'Bre3': None}
    assert 'ninguém recebe' in relatorio._md(rel)
    # com o Castelo tomado por outro Reino, o Campo sob a Unidade neutra continua sem dar nada a ninguém
    e.unidades.append(Unidade('Fas', 'K', 'Bre1'))
    assert economia.calcular_pilhagem(M, R, e) == {'Bre1': 'Fas', 'Bre2': 'Fas', 'Bre3': None}


def test_passagem_nao_pilha_nem_conquista():
    e = _vazio()
    e.unidades.append(Unidade('Fas', 'K', 'Ara1', passagem=True))
    assert economia.calcular_pilhagem(M, R, e) == {}
    assert economia.atualizar_feudos(M, R, e) == []


# ---------------------------------------------------------------- Passagem
def test_passagem_para_regiao_ocupada_nao_quebra_suporte():
    m = minimapa('X1 Y1 Z1 W1', terra=['X1-Y1', 'Y1-Z1', 'W1-Z1', 'X1-Z1'])
    us = 'London: A Y1, A W1; Fas: A Z1; Aquitaine: K X1'
    ords = {'London': 'A W1-Z1\nA Y1 S A W1-Z1', 'Fas': 'A Z1 E'}
    r = jogar(m, us, dict(ords, Aquitaine='K X1-Y1 (Passagem)'))
    assert st(r, 'A Y1 S A W1-Z1') == 'executada' and r.desalojados == {'Z1': 'W1'}
    r = jogar(m, us, dict(ords, Aquitaine='K X1-Y1'))                  # ataque de verdade quebra (e aqui desaloja)
    assert st(r, 'A Y1 S A W1-Z1') == 'impedida'


def test_cancelar_passagem_vale_mesmo_com_suporte_sem_efeito():
    e = _vazio()
    e.unidades += [Unidade('Fas', 'K', 'Ara1', passagem=True), Unidade('Fas', 'A', 'Ara2')]
    novo, rel = turno.fase_ordens(M, R, e, {'Fas': 'K Ara1 S A Ara2 (Cancelar Passagem)\nA Ara2-Ara3'})
    assert not novo.unidade_em('Ara1').passagem
    # ordem anulada por erro de escrita não cancela nada
    novo, rel = turno.fase_ordens(M, R, e, {'Fas': 'K Ara1-Lon1 (Cancelar Passagem)'})
    assert novo.unidade_em('Ara1').passagem


# ---------------------------------------------------------------- Comboio que não existe
def test_ordem_anulada_por_falta_de_comboio_deixa_a_unidade_estacionaria():
    """Sem comboio ordenado a ordem é anulada: a unidade fica parada, com suporte e bônus do Castelo."""
    m = minimapa('A1* B1* C1 D1', mares=['Mar'], terra=['C1-A1', 'D1-A1'], costa=['A1-Mar', 'B1-Mar'], castelos=['A1'])
    r = jogar(m, 'London: A A1, A D1; Fas: I C1', {'London': 'A A1-B1\nA D1 S A A1', 'Fas': 'I C1-A1'})
    assert st(r, 'A A1-B1') == 'anulada' and st(r, 'A D1 S A A1') == 'executada'
    assert not r.desalojados


# ---------------------------------------------------------------- Transferências
def test_transferencia_para_quem_nao_esta_em_jogo_e_anulada():
    c5 = R.p['jogadores']['com_5']
    e = estado_inicial(M, R, sem_jogador=c5['sem_jogador'], guarnicoes=c5['guarnicoes'])
    e.tesouro['London'] = 10
    e.estacao, e.turno, e.fase = 'Outono', 2, 'retiradas'
    e, rel, priv = turno.fase_retiradas_e_atualizacao(M, R, e, {'London': 'Transferir 4 Coroas a Portugal'})
    assert e.tesouro['London'] == 10 and any('não está em jogo' in x for x in priv['London'])


# ---------------------------------------------------------------- Fim da partida
def test_ultima_conquista_conta_e_desempate_segue_as_regras():
    e = _vazio()
    e.turno, e.estacao, e.fase = 20, 'Outono', 'retiradas'
    e.unidades.append(Unidade('Aragón', 'I', 'Nav1'))
    e.tesouro.update({'London': 10, 'Fas': 10})
    e, rel, _ = turno.fase_retiradas_e_atualizacao(M, R, e, {})
    assert e.fase == 'encerrada' and e.donos['Nav'] == 'Aragón'
    p = rel['placar']
    # Aragón: 4 Feudos = 20 PV; London e Fas: 3 Feudos (15) + 5 = 20 PV, mas TN menor
    assert list(p)[:3] == ['Aragón', 'Fas', 'London']
    assert [p[r]['posicao'] for r in list(p)[:4]] == [1, 2, 2, 4]


def test_reino_deposto_nao_disputa_a_vitoria():
    e = _vazio()
    e.tesouro['Fas'] = 500
    economia.depor(e, 'Fas', R)
    p = economia.pontos_de_vitoria(M, R, e)
    assert list(p)[-1] == 'Fas' and p['Fas']['posicao'] is None and p['Aquitaine']['posicao'] == 1


# ---------------------------------------------------------------- ONU
def test_congelado_e_avisado_de_que_a_fase_4_foi_ignorada():
    e = _vazio()
    e.estacao, e.turno, e.fase = 'Outono', 2, 'ordens'
    onu.aplicar(M, R, e, 'onu_condenar', 'Fas', 'grave')
    e, _ = turno.fase_ordens(M, R, e, {})
    e, rel, priv = turno.fase_retiradas_e_atualizacao(M, R, e, {'Fas': 'A Fas1'})
    assert e.unidade_em('Fas1') is None and any('congelado' in x.lower() for x in priv['Fas'])


def test_ofensa_grave_pode_ir_direto_a_uma_pena_posterior():
    e = _vazio()
    onu.aplicar(M, R, e, 'onu_condenar', 'Fas', 'grave 4')
    assert e.onu['Fas']['condenacoes'] == 4 and e.onu['Fas']['pv'] == R.p['onu']['perda_pv']


def test_escada_de_penas_e_caucao():
    e = _vazio()
    e.fase, e.tesouro['Fas'] = 'ordens', 0
    onu.aplicar(M, R, e, 'onu_pedido', 'Fas')
    assert 'ficou perdida' in onu.aplicar(M, R, e, 'onu_resultado', 'Fas', 'negado')[0]
    onu.aplicar(M, R, e, 'onu_pedido', 'Fas')
    assert e.tesouro['Fas'] == e.tesouro_estimado['Fas'] == -15                 # 5, depois 10; falta de Coroas vira dívida
    onu.aplicar(M, R, e, 'onu_resultado', 'Fas', 'procedente')
    assert e.tesouro['Fas'] == -5
    onu.aplicar(M, R, e, 'onu_pedido', 'Fas')
    onu.aplicar(M, R, e, 'onu_arquivar', 'Fas')
    assert e.tesouro['Fas'] == -5 and e.onu['Fas']['negados'] == 1 and e.onu['Fas']['caucao'] == 0
    t = e.tesouro.get('London', 0)
    penas = [onu.aplicar(M, R, e, 'onu_condenar', 'London')[0] for _ in range(5)]
    assert [k in p for k, p in zip(('Advertência', 'multa', 'congelamento', 'Pontos de Vitória', 'Deposição'), penas)] == [True] * 5
    assert e.tesouro['London'] == t - 10 and 'London' in e.depostos
