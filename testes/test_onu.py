"""A ONU automática: pedido, votação, defesa, sorteio de quem conduz, decisão e pena, com a caixa de e-mail de mentira."""
import io
import os
from email.message import EmailMessage

from PIL import Image

from testes.test_automatico import JOGADORES, RAIZ, partida  # noqa: F401
from motor import casos_onu
from motor.correio import sem_citacao_do_jogo

EMAIL = {r: e.split(',')[0] for r, e in JOGADORES}
PEDIDO = 'Acusado: {}\nCategoria: {}\nData do fato: {}\nRelato: ele me xingou no grupo, veja a prova 1.\n\nEm 5 de dez, Ana escreveu:\nMENSAGEM COLADA'
CLAUDE = '1. Fatos provados: um insulto (prova 1).\n4. Decisão: PROCEDENTE\n\n**{}**'


def _foto():
    im = Image.new('RGB', (40, 30), 'red')
    exif = im.getexif()
    exif[0x010F] = 'CELULAR-DO-FULANO'
    b = io.BytesIO()
    im.save(b, 'JPEG', exif=exif)
    return b.getvalue()


def _carta(P, de, quando, assunto, corpo, anexos=()):
    pasta = P.repo.parent / 'caixa' / 'entrada'
    pasta.mkdir(parents=True, exist_ok=True)
    n = len(list(pasta.iterdir())) + 500
    m = EmailMessage()
    m['From'], m['To'], m['Subject'], m['Message-ID'], m['X-Recebida'] = de, 'jogo@x.com', assunto, f'<o{n}@x.com>', quando
    m.set_content(corpo)
    for nome, dados, tipo in anexos:
        a, b = tipo.split('/')
        m.add_attachment(dados, maintype=a, subtype=b, filename=nome)
    (pasta / f'{n}.eml').write_bytes(bytes(m))


def _comecar(P, central=None):
    if central:
        P.env['CENTRAL_EMAIL'] = central
    for reino, email in JOGADORES:
        P.rodar('2026-12-05T09:30:00-03:00', 'cadastrar', reino, email)
    P.rodar('2026-12-05T10:00:00-03:00', 'iniciar')


def _novas(P, desde):
    return P.saidas()[desde:]


def _um(cartas, trecho):
    achei = [x for x in cartas if trecho in x['assunto']]
    assert len(achei) == 1, (trecho, [x['assunto'] for x in cartas])
    return achei[0]


def test_caso_completo(partida):
    P = partida
    _comecar(P, 'central@x.com')
    n = len(P.saidas())
    _carta(P, EMAIL['Fas'], '2026-12-06T09:00:00-03:00', 'ONU: xingamento no grupo', PEDIDO.format('london', 'a', '05/12/2026'),
           [('foto do fulano.jpg', _foto(), 'image/jpeg'), ('virus.zip', b'x', 'application/zip')])
    P.mandar(EMAIL['Portugal'], '2026-12-06T09:10:00-03:00', 'I Por1-Por2')
    P.rodar('2026-12-06T09:17:00-03:00')
    s = _novas(P, n)
    aviso, meu = _um(s, 'caso 1 · votação'), _um(s, 'caso 1 · pedido recebido')
    assert set(EMAIL.values()) | {'central@x.com'} <= set(aviso['cco']) and 'xingamento no grupo' in aviso['texto']
    assert 'me xingou' not in aviso['texto'] and not aviso['anexos'] and '2 votos favoráveis' in aviso['texto']   # nada de provas a todos
    assert 'virus.zip' in meu['texto'] and '1 prova anexada' in meu['texto']
    assert _um(s, 'Ordens recebidas')['para'] == [EMAIL['Portugal']]            # a ONU não atrapalha as ordens
    assert P.estado()['tesouro']['Fas'] == -5
    caso = P.cofre_aberto('onu.json')['casos'][0]
    assert 'MENSAGEM COLADA' in caso['relato'] and 'foto' not in str(caso)

    n, re_ = len(P.saidas()), 'Re: [Diplomacia] ONU · caso 1 · votação'
    _carta(P, EMAIL['Aragón'], '2026-12-06T10:00:00-03:00', re_, 'Sim!\n\nEm dom., <jogo@x.com> escreveu:\n> SIM ou NÃO')
    _carta(P, EMAIL['Portugal'], '2026-12-06T10:00:00-03:00', re_, 'talvez')
    _carta(P, EMAIL['London'], '2026-12-06T10:00:00-03:00', re_, 'não')          # parte do caso não vota
    P.rodar('2026-12-06T10:17:00-03:00')
    s = _novas(P, n)
    assert sorted(('registrado' in x['texto'], 'Não entendi' in x['texto'], 'não foi usada' in x['texto']) for x in s) == [
        (False, False, True), (False, True, False), (True, False, False)]
    _carta(P, EMAIL['Aquitaine'], '2026-12-06T11:00:00-03:00', re_, 'SIM')
    _carta(P, EMAIL['Portugal'], '2026-12-07T09:16:00-03:00', re_, 'NÃO')
    _carta(P, EMAIL['Île-de-France'], '2026-12-07T09:20:00-03:00', re_, 'NÃO')   # três minutos depois do prazo
    n = len(P.saidas())
    P.rodar('2026-12-07T10:17:00-03:00')
    s = _novas(P, n)
    ab, df = _um(s, 'caso 1 · aberto'), _um(s, 'caso 1 · defesa')
    assert 'Aquitaine SIM, Aragón SIM, Portugal NÃO, Île-de-France não votou' in ab['texto'] and 'me xingou' not in ab['texto']
    assert df['para'] == [EMAIL['London']] and df['anexos'] == ['prova 1.jpg'] and 'me xingou' in df['texto']
    bruto = b''.join((P.repo.parent / 'caixa' / 'saida' / f).read_bytes() for f in os.listdir(P.repo.parent / 'caixa' / 'saida') if f.endswith('.eml'))
    assert b'fulano.jpg' not in bruto
    from email import message_from_bytes
    for f in (P.repo.parent / 'caixa' / 'saida').glob('*.eml'):
        for p in message_from_bytes(f.read_bytes()).walk():
            if (p.get_filename() or '').startswith('prova'):
                dados = p.get_payload(decode=True)
                assert b'CELULAR' not in dados and Image.open(io.BytesIO(dados)).size == (40, 30)

    n = len(P.saidas())
    _carta(P, EMAIL['London'], '2026-12-07T12:00:00-03:00', 'Re: [Diplomacia] ONU · caso 1 · defesa', 'Foi brincadeira.\nPRONTO',
           [('d.png', _foto(), 'image/png')])
    P.rodar('2026-12-07T12:17:00-03:00')
    s = _novas(P, n)
    cond = _um(s, 'caso 1 · conduzir')
    quem = next(r for r, x in EMAIL.items() if x in cond['para'])
    assert quem not in ('Fas', 'London') and cond['anexos'] == ['prova 1.jpg'] and 'Foi brincadeira.' in cond['texto']
    assert open(os.path.join(RAIZ, 'regras', 'instrucao_onu.txt'), encoding='utf-8').read().strip() in cond['texto']
    assert _um(s, 'provas da defesa')['para'] == cond['para']
    assert not any(quem in x['texto'] for x in s if x is not cond)                # ninguém fica sabendo quem conduz

    re_ = 'Re: [Diplomacia] ONU · caso 1 · conduzir'
    _carta(P, EMAIL[quem], '2026-12-07T13:00:00-03:00', re_, 'O Claude achou procedente.')
    n = len(P.saidas())
    P.rodar('2026-12-07T13:17:00-03:00')
    assert 'Não achei' in _novas(P, n)[0]['texto'] and len(_novas(P, n)) == 1
    _carta(P, EMAIL[quem], '2026-12-07T14:00:00-03:00', re_, CLAUDE.format('RESULTADO: PROCEDENTE, GRAVE 3')
           + f'\n\nEm seg., 7 de dez. de 2026,\n<jogo@x.com> escreveu:\n> {casos_onu.MODELO}\n> RESULTADO: IMPROCEDENTE')
    n = len(P.saidas())
    P.rodar('2026-12-07T14:17:00-03:00')
    s = _novas(P, n)
    dec = _um(s, 'caso 1 · decisão')
    assert 'congelamento do Reino no Turno 1' in dec['texto'] and 'um insulto (prova 1)' in dec['texto'] and quem in dec['texto']
    assert dec['cco'] and _um(s, 'dossiê, pedido')['anexos'] == ['prova 1.jpg'] and _um(s, 'dossiê, defesa')['cco']
    e = P.estado()
    assert e['tesouro']['Fas'] == 0 and e['onu']['London']['condenacoes'] == 3
    assert not any('Tesouro atual' in x['texto'] for x in s if x['cco'])
    pagina = (P.repo / 'docs' / 'index.html').read_text()
    assert 'condenação pela ONU' in pagina and 'xingamento' not in pagina and 'insulto' not in pagina
    n = len(P.saidas())
    P.rodar('2026-12-07T15:17:00-03:00')
    assert not _novas(P, n)


def test_pedido_errado_nao_custa_nada(partida):
    P = partida
    _comecar(P, 'central@x.com')
    ruins = [('ONU: x', 'Ele me ofendeu'), ('ONU', PEDIDO.format('London', 'a', '05/12/2026')), ('ONU: x', PEDIDO.format('Narnia', 'a', '05/12')),
             ('ONU: x', PEDIDO.format('London', 'z', '05/12')), ('ONU: x', PEDIDO.format('London', 'a', '20/11/2026')),
             ('ONU: x', PEDIDO.format('Fas', 'a', '05/12')), ('ONU: x', PEDIDO.format('Central', 'b', '05/12'))]
    for i, (a, c) in enumerate(ruins):
        _carta(P, EMAIL['Fas'], f'2026-12-06T09:0{i}:00-03:00', a, c)
    _carta(P, 'central@x.com', '2026-12-06T09:08:00-03:00', 'ONU: x', PEDIDO.format('London', 'a', '05/12'))
    n = len(P.saidas())
    P.rodar('2026-12-06T09:17:00-03:00')
    s = _novas(P, n)
    assert len(s) == 8 and all('não aceito' in x['assunto'] and not x['cco'] for x in s)
    assert P.estado()['tesouro']['Fas'] == 0 and not P.estado()['onu']


def test_recusas_e_abuso(partida):
    P = partida
    _comecar(P)
    for i in range(3):
        _carta(P, EMAIL['Fas'], f'2026-12-06T{9 + 3 * i:02d}:00:00-03:00', 'ONU: de novo', PEDIDO.format('London', 'c', '05/12/2026'))
        P.rodar(f'2026-12-06T{9 + 3 * i:02d}:17:00-03:00')
        for r in ('Aquitaine', 'Aragón', 'Portugal', 'Île-de-France'):
            _carta(P, EMAIL[r], f'2026-12-06T{10 + 3 * i:02d}:00:00-03:00', f'Re: [Diplomacia] ONU · caso {i + 1} · votação', 'Não')
        n = len(P.saidas())
        P.rodar(f'2026-12-06T{10 + 3 * i:02d}:17:00-03:00')                        # todos votaram: não espera as 24 h
        assert 'não foi aberto' in _um(_novas(P, n), 'recusado na votação')['texto']
    e = P.estado()
    assert e['tesouro']['Fas'] == -30 and e['onu']['Fas']['negados'] == 3 and e['onu']['Fas']['condenacoes'] == 1


def test_central_como_parte_e_conducao_que_falha(partida):
    P = partida
    _comecar(P, 'central@x.com')
    _carta(P, 'central@x.com', '2026-12-06T09:00:00-03:00', 'ONU: ofensa', PEDIDO.format('London', 'b', '05/12/2026'))
    _carta(P, EMAIL['Fas'], '2026-12-06T09:00:00-03:00', 'ONU: abriu o e-mail', PEDIDO.format('Central', 'c', '05/12/2026'))
    n = len(P.saidas())
    P.rodar('2026-12-06T09:17:00-03:00')
    s = _novas(P, n)
    assert not any('votação' in x['assunto'] for x in s)
    assert _um(s, 'caso 1 · defesa')['para'] == [EMAIL['London']] and _um(s, 'caso 2 · defesa')['para'] == ['central@x.com']
    assert P.estado()['tesouro']['London'] == 0 and 'Central' not in P.estado()['onu']
    # ninguém se defende; quem é sorteado não pode, ou some
    P.rodar('2026-12-08T09:17:00-03:00')
    c1, c2 = P.cofre_aberto('onu.json')['casos']
    assert c1['fase'] == c2['fase'] == 'julgamento'
    _carta(P, EMAIL[c1['condutor']], '2026-12-08T10:00:00-03:00', 'Re: [Diplomacia] ONU · caso 1 · conduzir', 'Não posso.')
    _carta(P, EMAIL[c2['condutor']], '2026-12-08T10:00:00-03:00', 'Re: [Diplomacia] ONU · caso 2 · conduzir', CLAUDE.format('RESULTADO: PROCEDENTE, COMUM'))
    n = len(P.saidas())
    P.rodar('2026-12-08T10:17:00-03:00')
    dec = _um(_novas(P, n), 'caso 2 · decisão')['texto']
    assert 'nenhum Reino é punido' in dec and P.estado()['tesouro']['Fas'] == 0
    d1 = P.cofre_aberto('onu.json')['casos'][0]
    assert d1['condutor'] not in (None, c1['condutor'], 'London')
    # vencido o prazo de cada um, passa ao seguinte, até não sobrar ninguém
    vistos = set(d1['tentados'])
    for dia in (11, 14, 17, 20):
        P.rodar(f'2026-12-{dia}T10:17:00-03:00', enviar=False)
        d1 = P.cofre_aberto('onu.json')['casos'][0]
        vistos |= set(d1['tentados'])
    assert len(vistos) == 5 and d1['fase'] == 'encerrado' and P.estado()['onu'].get('London', {}).get('condenacoes', 0) == 0


def test_provas_esperam_na_fila_e_volta_de_fase(partida):
    P = partida
    _comecar(P)
    _carta(P, EMAIL['Fas'], '2026-12-06T09:00:00-03:00', 'ONU: ofensa', PEDIDO.format('London', 'b', '05/12/2026'), [('a.jpg', _foto(), 'image/jpeg')])
    assert '1 na fila' in P.rodar('2026-12-06T09:17:00-03:00', correio='caso 1 · defesa')
    n = len(P.saidas())
    P.rodar('2026-12-06T10:17:00-03:00')
    assert _um(_novas(P, n), 'caso 1 · defesa')['anexos'] == ['prova 1.jpg']
    P.mandar(EMAIL['Aragón'], '2026-12-07T09:00:00-03:00', 'I Ara1-Ara2')
    P.rodar('2026-12-10T00:17:00-03:00')                                          # a Primavera fecha, e o caso continua
    assert P.estado()['turno'] == 2 and P.cofre_aberto('onu.json')['casos'][0]['fase'] == 'julgamento'
    _carta(P, EMAIL[P.cofre_aberto('onu.json')['casos'][0]['condutor']], '2026-12-10T09:00:00-03:00', 'Re: [Diplomacia] ONU · caso 1 · conduzir',
           CLAUDE.format('RESULTADO: PROCEDENTE, GRAVE 4'))
    P.rodar('2026-12-10T09:05:00-03:00', 'voltar_fase', 'VOLTAR')                 # a decisão que chegou antes da volta não se perde
    e = P.estado()
    assert e['turno'] == 1 and e['onu']['London']['pv'] == 15 and e['tesouro']['Fas'] == 0


def test_fim_da_partida_arquiva_o_que_ficou_aberto(partida):
    P = partida
    p = P.repo / 'regras' / 'parametros.yaml'
    t = p.read_text()
    p.write_text(t.replace('turnos: 20', 'turnos: 2'))
    assert p.read_text() != t
    _comecar(P)
    P.rodar('2026-12-10T00:17:00-03:00')
    P.rodar('2026-12-15T00:17:00-03:00')
    _carta(P, EMAIL['Fas'], '2026-12-16T20:00:00-03:00', 'ONU: ofensa', PEDIDO.format('London', 'b', '15/12/2026'))
    P.rodar('2026-12-16T20:17:00-03:00')
    antes = P.estado()['tesouro']['Fas']
    n = len(P.saidas())
    P.rodar('2026-12-17T00:17:00-03:00')
    assert P.estado()['fase'] == 'encerrada' and P.estado()['tesouro']['Fas'] == antes + 5
    s = _novas(P, n)
    assert 'antes da decisão' in _um(s, 'caso 1 · arquivado')['texto'] and _um(s, 'relatório do turno')


def test_reino_da_central_nunca_e_sorteado_no_caso_dela():
    """O Reino da Central sai da urna quando ela é parte, e só então."""
    class R(casos_onu.CasosONU):
        central, por_reino = ['ana@x.com'], {r: [r] for r in 'ABCDEF'}
        regras = type('X', (), {'p': {'onu': {'decisao_horas': 48}}})
        sorteio_guardado = staticmethod(lambda: {'reinos': {'C': {'pessoal': 'ana@x.com'}, 'D': {'pessoal': 'bia@x.com'}}})
        _em_jogo = lambda self, e: list('ABCDEF')
        _daqui = _quando = lambda self, h: 'x'
        _a_parte = lambda self, *a, **k: None
    base = dict(n=1, categoria='b', data='', pedido_em='', provas_pedido=0, provas_defesa=0, relato='', defesa='', condutor=None)
    sai = {a: {(c := dict(base, autor=a, acusado='B', tentados=[]), R()._sortear_condutor(None, c))[0]['condutor'] for _ in range(200)}
           for a in ('Central', 'A')}
    assert sai == {'Central': set('ADEF'), 'A': set('CDEF')}


def test_leituras():
    L = casos_onu
    assert L.assunto_onu('Re: [Diplomacia] ONU · caso 12 · votação') == (12, '') and L.assunto_onu('onu - caso de ofensa') == (None, 'caso de ofensa')
    assert L.assunto_onu('ordens') is None and L.assunto_onu('Onuma') is None and L.assunto_onu('Re: [Diplomacia] Extrato de Fas · ONU') is None
    assert [L.ler_voto(x) for x in ('Sim', 'NÃO, obrigado', 'meu voto é sim', '\n\nVoto: não', 'simples', 'acho que sim')] == [
        'sim', 'nao', None, 'nao', None, None]
    assert L.ler_resultado('**RESULTADO: PROCEDENTE, GRAVE 4.**') == 'grave 4' and L.ler_resultado('Resultado: improcedente') == 'improcedente'
    assert L.ler_resultado('RESULTADO: IMPROCEDENTE\nRESULTADO: PROCEDENTE, COMUM') is None and L.ler_resultado('procedente') is None
    assert L.ler_resultado('RESULTADO: PROCEDENTE') is None and L.ler_resultado('RESULTADO: IMPROCEDENTE; RESULTADO: PROCEDENTE, COMUM') is None
    f = L.ler_campos('*Reino acusado:* Fas\nCategoria: (a)\nData do fato: 1/2\nRelato:\nele disse\nCategoria: x')
    assert f == {'acusado': 'Fas', 'categoria': '(a)', 'data': '1/2', 'relato': 'ele disse\nCategoria: x'}
    t = 'Olha:\nEm 1 de jan, Ana <ana@x.com> escreveu:\n> oi\nfim\nEm 2 de jan, Jogo <jogo@x.com>\nescreveu:\n> SIM ou NÃO'
    assert sem_citacao_do_jogo(t, 'jogo@x.com') == 'Olha:\nEm 1 de jan, Ana <ana@x.com> escreveu:\n> oi\nfim'


def test_instrucao_igual_na_pagina():
    import html
    pagina = open(os.path.join(RAIZ, 'pagina', 'documentos', 'instrucao_onu.html'), encoding='utf-8').read()
    texto = html.unescape(pagina.split('Instrução da ONU">')[1].split('</textarea>')[0])
    assert texto.strip() == open(os.path.join(RAIZ, 'regras', 'instrucao_onu.txt'), encoding='utf-8').read().strip()
