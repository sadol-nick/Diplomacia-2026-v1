"""Leitura das ordens e consistência das tabelas do mapa real (v5.0)."""
from motor.dados import carregar_mapa, carregar_regras
from motor.ordens import interpretar, ler_mensagem

M = carregar_mapa()
R = carregar_regras()


def o(txt, reino='Aragón'):
    return interpretar(txt, reino, M)


def test_formatos_basicos():
    x = o('A Ara1-Nav3')
    assert (x.acao, x.tipo, x.local, x.destino) == ('M', 'A', 'Ara1', 'Nav3')
    x = o('A Ara1 E')
    assert (x.acao, x.local) == ('E', 'Ara1')
    x = o('I Ara3 S A Ara2-Cat1')
    assert (x.acao, x.alvo_tipo, x.alvo_local, x.alvo_destino, x.alvo_reino) == ('S', 'A', 'Ara3' if False else 'Ara2', 'Cat1', '__proprio__')
    x = o('I Nav2 S A Aragón Nav1')
    assert (x.alvo_reino, x.alvo_local, x.alvo_destino) == ('Aragón', 'Nav1', '')
    x = o('N GLy C K Aragón Cat3-Pro1')
    assert (x.acao, x.alvo_reino, x.alvo_local, x.alvo_destino) == ('C', 'Aragón', 'Cat3', 'Pro1')


def test_reino_com_hifen_e_nome_completo():
    x = o('A Ara2 S I Île-de-France Nav2-Nav3')
    assert x.alvo_reino == 'Île-de-France' and x.alvo_local == 'Nav2'
    x = o('N Inner Bay of Biscay-Outer Bay of Biscay')
    assert (x.local, x.destino) == ('IBB', 'OBB')
    x = o('A Al-Jazayir 1-Al-Jazayir 2')
    assert (x.local, x.destino) == ('Alj1', 'Alj2')
    x = o('a ara1-nav3')
    assert (x.local, x.destino) == ('Ara1', 'Nav3')


def test_mercenario_passagem_via_comboio():
    x = o('A M Ara1-Ara2')
    assert x.merc and x.acao == 'M'
    x = o('K Tou3-Tou2 (Passagem)')
    assert x.passagem
    x = o('K Tou3 S A Tou2 (Cancelar Passagem)')
    assert x.cancelar_passagem and x.acao == 'S'
    x = o('I Gal1-Bre1 Via C Aquitaine')
    assert x.via_c == 'Aquitaine'


def test_fase_4():
    x = o('Transferir 15 Coroas a Aquitaine')
    assert (x.acao, x.valor, x.reino_destino) == ('TRANSF', 15, 'Aquitaine')
    x = o('ETN Aqu')
    assert (x.acao, x.feudo) == ('ETN', 'Aqu')
    x = o('A M Ara1')
    assert (x.acao, x.merc, x.local) == ('CRIAR', True, 'Ara1')
    x = o('I Tou2 D')
    assert (x.acao, x.local) == ('D', 'Tou2')


def test_ordem_invalida_tem_motivo():
    assert o('X Ara1-Nav3').erro
    assert o('A Xyz9-Nav3').erro


def test_mensagem_com_varias_linhas():
    ords = ler_mensagem('A Ara1-Nav3\nI Ara3 S A Ara1-Nav3; A Cat1 E', 'Aragón', M)
    assert [x.acao for x in ords] == ['M', 'S', 'E']


# ---------------------------------------------------------------- mapa
def test_contagens_do_mapa_v5():
    assert len(M.territorios) == 186 and len(M.mares) == 40 and len(M.feudos) == 60
    assert sum(1 for f in M.feudos.values() if f.reino_origem) == 18


def test_cada_feudo_tem_um_castelo_que_e_o_territorio_1():
    for f in M.feudos.values():
        cs = [t for t in f.territorios if M.territorios[t]['castelo']]
        assert cs == [f.sigla + '1']


def test_correntes_so_num_sentido():
    for a, b in [('CGa', 'CeS'), ('IBB', 'LyB'), ('SBi', 'FiF'), ('Alb', 'CSe')]:
        assert b in M.nau[a] and a not in M.nau.get(b, ())


def test_gibraltar_e_maiorca():
    assert 'Mal3' in M.exercito['Tan2'] and 'Tan2' in M.exercito['Mal3']
    for a in ('Mai1', 'Mai2', 'Mai3'):
        for b in ('Mai1', 'Mai2', 'Mai3'):
            if a != b:
                assert b in M.exercito[a]


def test_simetria_exceto_correntes():
    for a, ds in M.exercito.items():
        for b in ds:
            assert a in M.exercito[b]
    correntes = {('CGa', 'CeS'), ('IBB', 'LyB'), ('SBi', 'FiF'), ('Alb', 'CSe')}
    for a, ds in M.nau.items():
        for b in ds:
            assert a in M.nau.get(b, ()) or (a, b) in correntes


def test_limites_tn_conferem_com_a_tabela_das_regras():
    tabela = {1: (1, 0), 3: (2, 0), 6: (3, 1), 7: (3, 1), 9: (4, 1), 12: (5, 2)}
    for tn, (i, k) in tabela.items():
        assert R.limite('I', tn) == i and R.limite('K', tn) == k
