"""Exemplos das regras (v4.2/v5.0) reproduzidos em minimapas.

Cada teste cita a seção das regras de onde veio. Os nomes das regiões seguem os
exemplos, mas a geometria é só a necessária para o exemplo funcionar.
"""
from testes.util import minimapa, jogar, st


# ---------------------------------------------------------------- b.2 Empates
def test_empate_simples():
    m = minimapa('Nav3 Cas1 Cas2', terra=['Nav3-Cas1', 'Cas2-Cas1', 'Nav3-Cas2'])
    r = jogar(m, 'Aragón: A Nav3; London: A Cas2', {'Aragón': 'A Nav3-Cas1', 'London': 'A Cas2-Cas1'})
    assert st(r, 'A Nav3-Cas1') == 'impedida' and st(r, 'A Cas2-Cas1') == 'impedida'
    assert 'Cas1' in r.regioes_empate


def test_empate_nao_afeta_unidade_no_destino():
    m = minimapa('Nav3 Cas1 Cas2', terra=['Nav3-Cas1', 'Cas2-Cas1'])
    r = jogar(m, 'Aragón: A Nav3; London: A Cas2; Portugal: A Cas1',
              {'Aragón': 'A Nav3-Cas1', 'London': 'A Cas2-Cas1'})
    assert not r.desalojados


def test_estacionario_impede_cadeia():
    m = minimapa('Tou3 Tou4 Tou5', terra=['Tou3-Tou4', 'Tou4-Tou5'])
    r = jogar(m, 'Île-de-France: I Tou3; Fas: I Tou4, A Tou5',
              {'Île-de-France': 'I Tou3 E', 'Fas': 'I Tou4-Tou3; A Tou5-Tou4'})
    assert not r.movidos


def test_troca_direta_proibida():
    m = minimapa('Tou3 Tou4', terra=['Tou3-Tou4'])
    r = jogar(m, 'Île-de-France: I Tou3; Fas: I Tou4', {'Île-de-France': 'I Tou3-Tou4', 'Fas': 'I Tou4-Tou3'})
    assert not r.movidos


def test_rotacao_de_tres():
    m = minimapa('Tou3 Tou4 Tou5', terra=['Tou3-Tou4', 'Tou4-Tou5', 'Tou5-Tou3'])
    r = jogar(m, 'Île-de-France: I Tou3; Fas: I Tou4, I Tou5',
              {'Île-de-France': 'I Tou3-Tou4', 'Fas': 'I Tou4-Tou5; I Tou5-Tou3'})
    assert len(r.movidos) == 3


# ---------------------------------------------------------------- c) Suporte
def test_suporte_sem_efeito_se_apoiado_vai_para_outro_lugar():
    m = minimapa('Ara3 Ara4 Cat1 Val2', terra=['Ara3-Cat1', 'Ara4-Cat1', 'Ara4-Val2', 'Ara3-Ara4'])
    r = jogar(m, 'Aragón: I Ara3, A Ara4', {'Aragón': 'I Ara3 S A Ara4-Cat1; A Ara4-Val2'})
    assert st(r, 'I Ara3 S A Ara4-Cat1') == 'sem efeito'
    assert r.movidos == {'Ara4': 'Val2'}


def test_suporte_para_manter_sem_efeito_se_apoiado_se_move():
    m = minimapa('Tol1 Tol4 LaM2 Cac2', terra=['Tol4-Tol1', 'Tol1-LaM2', 'Cac2-LaM2'])
    r = jogar(m, 'Aragón: I Tol4, A Tol1; London: I Cac2',
              {'Aragón': 'I Tol4 S A Tol1; A Tol1-LaM2', 'London': 'I Cac2-LaM2'})
    assert st(r, 'I Tol4 S A Tol1') == 'sem efeito'
    assert r.movidos == {'Cac2': 'LaM2'}


def test_suporte_exige_ordem_da_apoiada():
    m = minimapa('Crb1 Crb2 LaM3', terra=['Crb2-Crb1', 'LaM3-Crb1'])
    r = jogar(m, 'Aragón: K Crb2, I LaM3', {'Aragón': 'I LaM3 S K Crb2-Crb1'})
    assert st(r, 'I LaM3 S K Crb2-Crb1') == 'sem efeito'


def test_suporte_simples_desaloja():
    m = minimapa('Gas2 Gas3 Gas4', terra=['Gas2-Gas3', 'Gas4-Gas3', 'Gas2-Gas4'])
    r = jogar(m, 'London: A Gas4, I Gas2; Île-de-France: A Gas3',
              {'London': 'A Gas4-Gas3; I Gas2 S A Gas4-Gas3', 'Île-de-France': 'A Gas3 E'})
    assert r.desalojados == {'Gas3': 'Gas4'}


def test_suporte_so_onde_a_unidade_chegaria():
    m = minimapa('Cac2 LaM2 Tol1 Xx1', terra=['Cac2-LaM2', 'Tol1-LaM2', 'Xx1-Cac2'])
    r = jogar(m, 'London: A Cac2, A Tol1, A Xx1; Aragón: A LaM2',
              {'London': 'A Cac2-LaM2; A Tol1 S A Cac2-LaM2; A Xx1 S A Cac2-LaM2'})
    assert st(r, 'A Xx1 S A Cac2-LaM2') == 'anulada'
    assert r.desalojados == {'LaM2': 'Cac2'}


def test_suporte_a_estrangeiro_precisa_do_reino():
    m = minimapa('Nav1 Nav2', terra=['Nav1-Nav2'])
    r = jogar(m, 'Aragón: A Nav1; Île-de-France: I Nav2',
              {'Île-de-France': 'I Nav2 S A Nav1', 'Aragón': 'A Nav1 E'})
    assert st(r, 'I Nav2 S A Nav1') == 'anulada'
    r = jogar(m, 'Aragón: A Nav1; Île-de-France: I Nav2',
              {'Île-de-France': 'I Nav2 S A Aragón Nav1', 'Aragón': 'A Nav1 E'})
    assert st(r, 'I Nav2 S A Aragón Nav1') == 'executada'


# ---------------------------------------------------------------- c.2 / c.3
ORL = dict(terras='Orl1 Orl2 Orl3 Blo2 Ile2 Nev1 Cha1',
           terra=['Orl2-Orl1', 'Orl3-Orl1', 'Blo2-Orl1', 'Ile2-Orl1', 'Nev1-Orl1', 'Cha1-Orl2', 'Orl2-Orl3'])


def test_suporte_em_empate_4x4():
    m = minimapa(**ORL)
    r = jogar(m, 'Île-de-France: I Orl2, I Blo2; Fas: I Orl3, A Ile2, A Nev1',
              {'Île-de-France': 'I Orl2-Orl1; I Blo2 S I Orl2-Orl1',
               'Fas': 'I Orl3-Orl1; A Ile2 S I Orl3-Orl1; A Nev1 S I Orl3-Orl1'})
    assert not r.movidos and 'Orl1' in r.regioes_empate


def test_unidade_desalojada_ainda_causa_empate():
    m = minimapa(**ORL)
    r = jogar(m, 'Île-de-France: I Orl2, I Blo2; Fas: I Orl3, A Ile2, A Nev1; London: K Cha1',
              {'Île-de-France': 'I Orl2-Orl1; I Blo2 S I Orl2-Orl1',
               'Fas': 'I Orl3-Orl1; A Ile2 S I Orl3-Orl1; A Nev1 S I Orl3-Orl1',
               'London': 'K Cha1-Orl2'})
    assert r.movidos == {'Cha1': 'Orl2'}
    assert r.desalojados == {'Orl2': 'Cha1'}


BRE = dict(terras='Poi1 Poi2 Bre1 Bre3 Anj1', terra=['Poi2-Bre3', 'Anj1-Poi2', 'Bre1-Bre3', 'Poi1-Bre3', 'Poi1-Poi2'])


def test_excecao_empate_quem_desalojou_vem_da_regiao_1():
    m = minimapa(**BRE)
    r = jogar(m, 'Île-de-France: I Poi2; London: A Bre3, I Anj1, I Bre1',
              {'Île-de-France': 'I Poi2-Bre3', 'London': 'A Bre3-Poi2; I Anj1 S A Bre3-Poi2; I Bre1-Bre3'})
    assert r.movidos == {'Bre3': 'Poi2', 'Bre1': 'Bre3'}
    assert r.desalojados == {'Poi2': 'Bre3'}


def test_excecao_empate_quem_desalojou_vem_da_regiao_2():
    m = minimapa(**BRE)
    r = jogar(m, 'Île-de-France: I Poi2, A Poi1; London: A Bre3, K Anj1, I Bre1',
              {'Île-de-France': 'I Poi2-Bre3; A Poi1 S I Poi2-Bre3',
               'London': 'A Bre3-Poi2; K Anj1 S A Bre3-Poi2; I Bre1-Bre3'})
    assert r.movidos == {'Bre3': 'Poi2', 'Bre1': 'Bre3'}


# ---------------------------------------------------------------- c.4 Quebrando suportes
NAV = dict(terras='Nav1 Nav2 Nav3 Ara2 Gas2', terra=['Nav1-Nav2', 'Nav2-Nav3', 'Nav1-Nav3', 'Ara2-Nav3', 'Gas2-Nav2', 'Ara2-Nav2'])


def test_ataque_sem_sucesso_quebra_suporte():
    m = minimapa(**NAV)
    r = jogar(m, 'Île-de-France: A Nav2; Aragón: A Ara2; London: A Nav1, I Nav3',
              {'Île-de-France': 'A Nav2 E', 'Aragón': 'A Ara2-Nav3', 'London': 'A Nav1-Nav2; I Nav3 S A Nav1-Nav2'})
    assert st(r, 'I Nav3 S A Nav1-Nav2') == 'impedida'
    assert not r.movidos and not r.desalojados


def test_ataque_da_regiao_apoiada_nao_quebra():
    m = minimapa(**NAV)
    r = jogar(m, 'Île-de-France: I Nav2; London: A Nav1, I Nav3',
              {'Île-de-France': 'I Nav2-Nav3', 'London': 'A Nav1-Nav2; I Nav3 S A Nav1-Nav2'})
    assert r.desalojados == {'Nav2': 'Nav1'}


def test_ataque_da_regiao_apoiada_quebra_se_desalojar():
    m = minimapa(**NAV)
    r = jogar(m, 'Île-de-France: I Nav2, A Gas2; Aragón: A Ara2; London: A Nav1, I Nav3',
              {'Île-de-France': 'I Nav2-Nav3; A Gas2-Nav2', 'Aragón': 'A Ara2 S I Île-de-France Nav2-Nav3',
               'London': 'A Nav1-Nav2; I Nav3 S A Nav1-Nav2'})
    assert r.desalojados == {'Nav3': 'Nav2'}
    assert 'Nav2' in r.regioes_empate


def test_unidade_desalojada_quebra_suporte():
    m = minimapa('Nav1 Nav2 Nav3 Ara1 Ara2 Ara5 Tol3',
                 terra=['Nav2-Nav3', 'Nav1-Nav3', 'Nav3-Ara1', 'Ara2-Ara1', 'Ara1-Tol3', 'Ara5-Tol3'])
    r = jogar(m, 'Île-de-France: K Nav2, A Nav1; Aragón: A Ara2, I Ara1, I Ara5; London: K Nav3, I Tol3',
              {'Île-de-France': 'K Nav2-Nav3; A Nav1 S K Nav2-Nav3',
               'Aragón': 'A Ara2 S I Ara1; I Ara1 S I Ara5-Tol3; I Ara5-Tol3',
               'London': 'K Nav3-Ara1; I Tol3 E'})
    assert r.desalojados == {'Nav3': 'Nav2'}
    assert st(r, 'I Ara1 S I Ara5-Tol3') == 'impedida'
    assert 'Ara5' not in r.movidos


def test_nao_se_quebra_o_proprio_suporte():
    m = minimapa('X1 X2 X3 X4', terra=['X1-X2', 'X2-X3', 'X4-X2', 'X3-X4'])
    r = jogar(m, 'London: A X1, I X3, A X4; Aragón: A X2',
              {'London': 'A X1-X2; I X3 S A X1-X2; A X4-X3'})
    assert r.desalojados == {'X2': 'X1'}


# ---------------------------------------------------------------- Castelos
def test_bonus_de_castelo_arqueiro_na_palicada():
    m = minimapa('Xa1 Ya1 Ya2', terra=['Ya1-Xa1', 'Ya2-Xa1', 'Ya1-Ya2'], castelos=['Xa1'])
    r = jogar(m, 'Neutro: A Xa1; Aragón: I Ya1, A Ya2', {'Aragón': 'I Ya1-Xa1'})
    assert not r.movidos
    r = jogar(m, 'Neutro: A Xa1; Aragón: I Ya1, A Ya2', {'Aragón': 'I Ya1-Xa1; A Ya2 S I Ya1-Xa1'})
    assert r.desalojados == {'Xa1': 'Ya1'}


def test_torre_normanda_arqueiro_defende_3():
    m = minimapa('Xa1 Ya1 Ya2', terra=['Ya1-Xa1', 'Ya2-Xa1', 'Ya1-Ya2'], castelos=['Xa1'])
    r = jogar(m, 'Fas: A Xa1; Aragón: I Ya1, A Ya2', {'Aragón': 'I Ya1-Xa1; A Ya2 S I Ya1-Xa1'}, niveis={'Xa': 1})
    assert not r.movidos


def test_unidade_que_tenta_sair_do_castelo_perde_o_bonus():
    m = minimapa('Per1 Lim1 Auv2', terra=['Per1-Lim1', 'Auv2-Lim1', 'Auv2-Per1'], castelos=['Per1'])
    r = jogar(m, 'Fas: A Per1, A Auv2; Île-de-France: K Lim1',
              {'Fas': 'A Per1-Lim1; A Auv2 S A Per1-Lim1', 'Île-de-France': 'K Lim1-Per1'}, niveis={'Per': 1})
    assert r.desalojados == {'Per1': 'Lim1'}


# ---------------------------------------------------------------- Autodesalojamento
TOU = dict(terras='Tou1 Tou2 Tou3 Tou5 Aqu2 Aqu3 Gas3 Per2',
           terra=['Tou5-Tou1', 'Tou2-Tou1', 'Aqu3-Aqu2', 'Tou3-Aqu2', 'Gas3-Aqu2', 'Aqu3-Tou3',
                  'Tou3-Tou5', 'Per2-Tou3', 'Gas3-Tou3', 'Tou1-Tou3'])


def test_nao_desaloja_propria_unidade():
    m = minimapa(**TOU)
    r = jogar(m, 'Fas: I Tou5, A Tou2, A Tou1', {'Fas': 'I Tou5-Tou1; A Tou2 S I Tou5-Tou1'})
    assert not r.desalojados


def test_apoio_estrangeiro_nao_permite_desalojar_propria():
    m = minimapa(**TOU)
    r = jogar(m, 'Île-de-France: I Aqu3, A Aqu2; Fas: I Tou3',
              {'Île-de-France': 'I Aqu3-Aqu2; A Aqu2 E', 'Fas': 'I Tou3 S I Île-de-France Aqu3-Aqu2'})
    assert not r.desalojados


def test_reino_nao_apoia_ataque_contra_si():
    m = minimapa(**TOU)
    base = 'Fas: A Tou3; Île-de-France: I Aqu3, A Aqu2'
    r = jogar(m, base, {'Fas': 'A Tou3-Aqu2', 'Île-de-France': 'I Aqu3 S A Fas Tou3-Aqu2; A Aqu2 E'})
    assert not r.desalojados
    r = jogar(m, base + ', I Gas3'.replace('I Gas3', 'I Gas3') if False else 'Fas: A Tou3, I Gas3; Île-de-France: I Aqu3, A Aqu2',
              {'Fas': 'A Tou3-Aqu2; I Gas3 S A Tou3-Aqu2', 'Île-de-France': 'I Aqu3 S A Fas Tou3-Aqu2; A Aqu2 E'})
    assert r.desalojados == {'Aqu2': 'Tou3'}


def test_apoio_traicoeiro_nao_forca_autodesalojamento():
    m = minimapa(**TOU)
    r = jogar(m, 'Île-de-France: I Tou3, I Per2, I Gas3; Fas: I Tou5, I Tou1',
              {'Île-de-France': 'I Tou3-Tou5; I Per2-Tou3; I Gas3-Tou3',
               'Fas': 'I Tou5-Tou3; I Tou1 S I Île-de-France Gas3-Tou3'})
    assert not r.movidos and not r.desalojados


def test_auto_empate_rompido_por_apoio_estrangeiro():
    m = minimapa('Cas2 Cas3 Cas4 Cas5', terra=['Cas2-Cas3', 'Cas4-Cas3', 'Cas5-Cas3'])
    r = jogar(m, 'Aragón: K Cas2, K Cas4; London: A Cas5',
              {'Aragón': 'K Cas2-Cas3; K Cas4-Cas3', 'London': 'A Cas5 S K Aragón Cas2-Cas3'})
    assert r.movidos == {'Cas2': 'Cas3'}


# ---------------------------------------------------------------- d) Comboio
def mapa_comboio():
    return minimapa('Ast1* Gas2* Bre1* Aqu1* Poi1* Cor1* Gal1*', mares=['IBB', 'OBB', 'CGa', 'LyB'],
                    costa=['Ast1-IBB', 'Gas2-IBB', 'Bre1-IBB', 'Aqu1-IBB', 'Poi1-IBB', 'Ast1-OBB', 'Bre1-OBB',
                           'Gal1-CGa', 'Cor1-LyB', 'Aqu1-Poi1'],
                    terra=['Aqu1-Poi1'], mar=['IBB-OBB'], mao_unica=['CGa>LyB'])


def test_comboio_simples():
    r = jogar(mapa_comboio(), 'London: I Ast1, N IBB', {'London': 'I Ast1-Gas2; N IBB C I Ast1-Gas2'})
    assert r.movidos == {'Ast1': 'Gas2'}


def test_comboio_sem_ordem_da_unidade_terrestre():
    r = jogar(mapa_comboio(), 'London: A Aqu1, N IBB', {'London': 'A Aqu1-Poi1; N IBB C A Aqu1-Gas2'})
    assert st(r, 'N IBB C A Aqu1-Gas2') == 'sem efeito'
    assert r.movidos == {'Aqu1': 'Poi1'}


def test_comboio_quebrado_por_desalojamento():
    r = jogar(mapa_comboio(), 'London: I Ast1, N IBB; Aquitaine: N Aqu1, N Poi1',
              {'London': 'I Ast1-Gas2; N IBB C I Ast1-Gas2',
               'Aquitaine': 'N Aqu1-IBB; N Poi1 S N Aqu1-IBB'})
    assert 'Ast1' not in r.movidos and r.desalojados == {'IBB': 'Aqu1'}


def test_comboio_pela_corrente_so_no_sentido_da_seta():
    m = mapa_comboio()
    r = jogar(m, 'London: I Gal1, N CGa, N LyB', {'London': 'I Gal1-Cor1; N CGa C I Gal1-Cor1; N LyB C I Gal1-Cor1'})
    assert r.movidos == {'Gal1': 'Cor1'}
    r = jogar(m, 'London: I Cor1, N CGa, N LyB', {'London': 'I Cor1-Gal1; N LyB C I Cor1-Gal1; N CGa C I Cor1-Gal1'})
    assert not r.movidos


def test_nau_contra_a_corrente_anulada():
    r = jogar(mapa_comboio(), 'London: N LyB', {'London': 'N LyB-CGa'})
    assert st(r, 'N LyB-CGa') == 'anulada'


def test_ataque_por_comboio_nao_quebra_suporte_contra_a_nau_do_comboio():
    r = jogar(mapa_comboio(), 'London: A Ast1, N IBB; Aquitaine: N Poi1, N Aqu1',
              {'London': 'A Ast1-Poi1; N IBB C A Ast1-Poi1',
               'Aquitaine': 'N Poi1 S N Aqu1-IBB; N Aqu1-IBB'})
    assert r.desalojados == {'IBB': 'Aqu1'}
    assert 'Ast1' not in r.movidos


def test_rota_alternativa_de_comboio_quebra_o_suporte():
    r = jogar(mapa_comboio(), 'London: A Ast1, N IBB, N OBB; Aquitaine: N Aqu1, N Bre1',
              {'London': 'A Ast1-Bre1; N IBB C A Ast1-Bre1; N OBB C A Ast1-Bre1',
               'Aquitaine': 'N Aqu1-IBB; N Bre1 S N Aqu1-IBB'})
    assert st(r, 'N Bre1 S N Aqu1-IBB') == 'impedida'
    assert not r.desalojados


def test_troca_de_lugar_por_comboio():
    m = minimapa('Xa1* Xa2*', mares=['Mm'], terra=['Xa1-Xa2'], costa=['Xa1-Mm', 'Xa2-Mm'])
    r = jogar(m, 'London: A Xa1, N Mm; Aragón: A Xa2',
              {'London': 'A Xa1-Xa2; N Mm C A Xa1-Xa2', 'Aragón': 'A Xa2-Xa1'})
    assert r.movidos == {'Xa1': 'Xa2', 'Xa2': 'Xa1'}


def test_rota_por_terra_quando_nau_e_estrangeira():
    m = minimapa('Xa1* Xa2* Xa3*', mares=['Mm'], terra=['Xa1-Xa2'], costa=['Xa1-Mm', 'Xa2-Mm'])
    r = jogar(m, 'London: A Xa1; Aragón: N Mm, A Xa2',
              {'London': 'A Xa1-Xa2', 'Aragón': 'N Mm C A London Xa1-Xa2; A Xa2-Xa1'})
    assert not r.movidos   # foi por terra: troca direta proibida
    r = jogar(m, 'London: A Xa1; Aragón: N Mm, A Xa2',
              {'London': 'A Xa1-Xa2 Via C Aragón', 'Aragón': 'N Mm C A London Xa1-Xa2; A Xa2-Xa1'})
    assert r.movidos == {'Xa1': 'Xa2', 'Xa2': 'Xa1'}


# ---------------------------------------------------------------- Passagem
def test_passagem_nao_ataca_regiao_ocupada():
    m = minimapa('X1 X2 X3', terra=['X1-X2', 'X3-X2'])
    r = jogar(m, 'London: I X1, A X3; Aragón: A X2',
              {'London': 'I X1-X2 (Passagem); A X3 S I X1-X2'})
    assert not r.movidos


def test_passagem_marca_a_unidade():
    m = minimapa('X1 X2', terra=['X1-X2'])
    r = jogar(m, 'London: I X1', {'London': 'I X1-X2 (Passagem)'})
    assert r.unidades_finais['X2'].passagem
