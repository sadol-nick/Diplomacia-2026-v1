"""Simula semanas de partida com uma caixa de e-mail de mentira e um relógio de mentira."""
import json
import os
import shutil
import subprocess
import sys
from email.message import EmailMessage

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOGADORES = [('London', 'lon@x.com'), ('Île-de-France', 'idf@x.com'), ('Aquitaine', 'aqu@x.com'),
             ('Aragón', 'ara@x.com, ara2@x.com'), ('Portugal', 'por@x.com'), ('Fas', 'fas@x.com')]


@pytest.fixture()
def partida(tmp_path):
    repo = tmp_path / 'repo'
    shutil.copytree(RAIZ, repo, ignore=shutil.ignore_patterns('.git', 'docs', 'estado', 'privado', 'relatorios',
                                                              'turnos', 'cofre.bin', '__pycache__', '.pytest_cache'))
    # os testes seguem as durações padrão (4+1 e 5+2); o ritmo rápido do começo tem o seu próprio teste
    (repo / 'partida' / 'calendario.json').write_text('{"ritmo": "normal"}')
    caixa = tmp_path / 'caixa'
    sys.path.insert(0, str(repo))
    from motor import cofre
    sys.path.pop(0)
    env = dict(os.environ, CHAVE_ESTADO=cofre.nova_chave(), DIP_CORREIO_PASTA=str(caixa),
               GMAIL_ENDERECO='jogo@x.com', DIP_SEM_DESENHO='1', GITHUB_REPOSITORY='central/diplomacia')
    n = [0]

    def rodar(agora, *args, falha=False, correio='', enviar=True):
        """Uma execução do GitHub: a rotina, e depois o envio da fila de e-mails. correio: simula o Gmail fora do ar."""
        e = dict(env, DIP_AGORA=agora, DIP_CORREIO_FALHA=correio)
        r = subprocess.run([sys.executable, '-m', 'motor.automatico', *args], cwd=repo, env=e, capture_output=True, text=True)
        assert (r.returncode != 0) == falha, r.stdout + r.stderr
        saida = r.stdout + r.stderr
        if r.returncode == 0 and enviar:
            saida += subprocess.run([sys.executable, '-m', 'motor.automatico', 'enviar'], cwd=repo, env=e, capture_output=True, text=True).stdout
        # o checkout seguinte só tem o que o GitHub guardaria: cofre, calendário e docs
        for p in ('estado', 'privado', 'relatorios', 'turnos', 'arquivo'):
            shutil.rmtree(repo / 'partida' / p, ignore_errors=True)
        assert '@' not in saida, saida                       # o registro do GitHub é público: nenhum endereço
        return saida

    def mandar(de, quando, corpo, falsa=False, assunto='ordens', **cabecalhos):
        n[0] += 1
        m = EmailMessage()
        m['From'] = de
        m['To'] = 'jogo@x.com'
        m['Subject'] = assunto
        m['Message-ID'] = f'<m{n[0]}@x.com>'
        m['X-Recebida'] = quando
        for k, v in cabecalhos.items():
            m[k.replace('_', '-')] = v
        if falsa:
            m['Authentication-Results'] = 'mx.google.com; dmarc=fail header.from=x.com'
        m.set_content(corpo)
        (caixa / 'entrada').mkdir(parents=True, exist_ok=True)
        (caixa / 'entrada' / f'{n[0]:03d}.eml').write_bytes(bytes(m))

    def saidas():
        pasta = caixa / 'saida'
        return [json.loads((pasta / f).read_text()) for f in sorted(os.listdir(pasta)) if f.endswith('.json')]

    def cofre_aberto(nome='atual.json'):
        sys.path.insert(0, str(repo))
        from motor import cofre as c
        sys.path.pop(0)
        dest = tmp_path / 'aberto'
        shutil.rmtree(dest, ignore_errors=True)
        c.abrir(env['CHAVE_ESTADO'], raiz=str(dest), arquivo=str(repo / 'partida' / 'cofre.bin'))
        return json.loads((dest / 'partida' / 'estado' / nome).read_text())

    def estado():
        return cofre_aberto('atual.json')

    return type('P', (), dict(rodar=staticmethod(rodar), mandar=staticmethod(mandar), saidas=staticmethod(saidas),
                              estado=staticmethod(estado), cofre_aberto=staticmethod(cofre_aberto), repo=repo, env=env))


def test_um_ano_de_partida(partida):
    P = partida
    P.rodar('2026-12-05T09:00:00-03:00', 'iniciar', falha=True)           # sem Reinos cadastrados
    for reino, email in JOGADORES:
        P.rodar('2026-12-05T09:30:00-03:00', 'cadastrar', reino, email)
    cad = P.saidas()
    assert len(cad) == 6 and cad[3]['para'] == ['ara@x.com', 'ara2@x.com'] and 'Aragón' in cad[3]['texto']
    assert 'e-mail já cadastrado' in P.rodar('2026-12-05T09:40:00-03:00', 'cadastrar', 'Fas', 'lon@x.com', falha=True)
    P.rodar('2026-12-05T10:00:00-03:00', 'iniciar')
    e = P.estado()
    assert e['prazo'].startswith('2026-12-09T23:59')                       # Primavera: 4 dias, às 23h59
    abertura = P.saidas()[-1]
    assert 'jogo@x.com' not in abertura['cco'] and 'ara2@x.com' in abertura['texto']
    bruto = (P.repo / 'partida' / 'cofre.bin').read_bytes()
    assert b'tesouro' not in bruto and b'lon@x.com' not in bruto

    P.mandar('Ara <ara@x.com>', '2026-12-07T09:00:00-03:00', 'Bom dia!\nI Ara1-Ara2\nA Val1-Ara1\nA Fas vai pagar 5 coroas')
    P.mandar('lon@x.com', '2026-12-07T10:00:00-03:00', 'I Lon1-Lon2\nTransferir 2 Coroas a Fas')
    P.mandar('por@x.com', '2026-12-07T11:00:00-03:00', 'I Por1-Leo1')
    P.mandar('por@x.com', '2026-12-08T11:00:00-03:00', 'I Por1-Por2\n\nEm qua., fulano escreveu:\n> I Por1-Leo1')
    P.mandar('estranho@y.com', '2026-12-08T12:00:00-03:00', 'A Fas1-Fas2')
    P.mandar('fas@x.com', '2026-12-08T13:00:00-03:00', 'A Fas1-Fas2', falsa=True)
    n0 = len(P.saidas())
    P.rodar('2026-12-08T14:17:00-03:00')
    s = P.saidas()[n0:]
    conf = [x for x in s if 'Ordens recebidas' in x['assunto']]
    assert len(conf) == 4                                                  # Aragón, London e as duas de Portugal
    ara = next(x for x in conf if 'ara@x.com' in x['para'])
    assert 'A Fas vai pagar' in ara['texto'] and 'ignoradas' in ara['texto']
    assert any('Transferência só vale' in x['texto'] for x in conf)
    assert any('recusada' in x['assunto'] and 'fas@x.com' in x['para'] for x in s)
    n1 = len(P.saidas())
    P.rodar('2026-12-08T15:17:00-03:00')                                   # nada novo: nenhuma conferência repetida
    assert len(P.saidas()) == n1

    P.rodar('2026-12-09T08:17:00-03:00')                                   # véspera: lembretes
    lemb = [x for x in P.saidas()[n1:] if 'Lembrete' in x['assunto']]
    assert {y for x in lemb for y in x['para']} == {'idf@x.com', 'aqu@x.com', 'fas@x.com'}

    n2 = len(P.saidas())
    P.rodar('2026-12-10T00:17:00-03:00')                                   # prazo: Fase 2 e, sem retiradas, fim da Primavera
    e = P.estado()
    assert (e['turno'], e['estacao'], e['fase']) == (2, 'Outono', 'ordens')
    assert e['prazo'].startswith('2026-12-14T23:59')                       # contado do prazo anterior: +5 dias
    unidades = {u['local']: u['reino'] for u in e['unidades']}
    assert unidades.get('Por2') == 'Portugal' and unidades.get('Ara2') == 'Aragón'   # vale a última mensagem
    s = P.saidas()[n2:]
    rel = next(x for x in s if 'relatório do turno' in x['assunto'])
    assert rel['anexos'][0].endswith('_relatorio.pdf')
    extratos = [x for x in s if 'Extrato sigiloso' in x['assunto']]
    assert len(extratos) == 6 and all(len(x['para']) <= 2 for x in extratos)
    publicos = [x for x in s if x['cco']]
    assert not any('Transferir' in x['texto'] or 'Tesouro atual' in x['texto'] or 'Fas vai pagar' in x['texto'] for x in publicos)

    # botões da Central
    P.rodar('2026-12-11T10:00:00-03:00', 'adiar', '3')
    assert P.estado()['prazo'].startswith('2026-12-17T23:59')
    assert 'Novo prazo' in P.saidas()[-1]['assunto'] and P.saidas()[-1]['cco']
    assert 'antecipado' in P.rodar('2026-12-11T10:05:00-03:00', 'prazo', '2026-12-12 09:00', falha=True)
    P.rodar('2026-12-11T10:10:00-03:00', 'prazo', '2026-12-14')            # volta ao prazo original, com folga
    assert P.estado()['prazo'].startswith('2026-12-14T23:59')
    P.rodar('2026-12-11T10:20:00-03:00', 'duracoes', 'Primavera 4 1; Outono 5 3')
    assert json.loads((P.repo / 'partida' / 'calendario.json').read_text())['duracoes']['Outono'] == {'ordens': 5, 'retiradas': 3}

    # Outono: ordens, retiradas e Fase 4 com Transferência
    P.mandar('lon@x.com', '2026-12-12T10:00:00-03:00', 'I Lon2-Lon3')
    P.rodar('2026-12-15T00:17:00-03:00')
    e = P.estado()
    assert e['fase'] == 'retiradas' and e['prazo'].startswith('2026-12-17T23:59')    # 3 dias pela duração nova
    P.mandar('lon@x.com', '2026-12-15T10:00:00-03:00', 'Transferir 3 Coroas a Fas\nETN Lon')
    P.rodar('2026-12-15T11:17:00-03:00')
    conf = [x for x in P.saidas() if 'Ordens recebidas' in x['assunto']][-1]
    assert 'Fases 3 e 4' in conf['texto'] and 'ETN Lon  ->  ANULADA' in conf['texto']     # simulada só para ele
    assert 'Tesouro previsto depois destas ordens: 7 Coroas' in conf['texto']
    P.rodar('2026-12-18T00:17:00-03:00')
    e = P.estado()
    assert (e['turno'], e['estacao']) == (3, 'Primavera') and e['prazo'].startswith('2026-12-21T23:59')
    assert e['tesouro']['London'] == 10 - 3 and e['tesouro']['Fas'] >= 3
    ext = {x['para'][0]: x['texto'] for x in P.saidas() if 'Extrato sigiloso' in x['assunto'] and 'Outono' in x['assunto']}
    assert 'Transferência de 3 Coroas a Fas: executada' in ext['lon@x.com']
    assert 'Recebidas 3 Coroas de London' in ext['fas@x.com']
    assert 'ETN Lon' in ext['lon@x.com'] and 'anulada' in ext['lon@x.com']
    # nada sigiloso na página pública
    docs = P.repo / 'docs'
    tudo = ''.join(p.read_text(encoding='utf-8', errors='ignore') for p in docs.rglob('*') if p.suffix in ('.html', '.csv'))
    assert 'Transferir 3' not in tudo and 'Transferir 2' not in tudo and 'Tesouro atual' not in tudo
    assert 'lon@x.com' not in tudo
    assert (docs / 'index.html').exists() and (docs / 'dados' / 'diplomacia_planilha.xlsx').exists()
    assert len(list((docs / 'turnos').glob('*_relatorio.pdf'))) == 2

    # nova partida: arquiva tudo e zera o cadastro
    P.rodar('2026-12-19T10:00:00-03:00', 'nova_partida', 'talvez', falha=True)
    P.rodar('2026-12-19T10:05:00-03:00', 'nova_partida', 'APAGAR')
    assert not (docs / 'turnos').exists() and list((docs / 'arquivo').iterdir())
    assert 'Nova partida em preparação' in (docs / 'index.html').read_text(encoding='utf-8')
    P.rodar('2026-12-19T10:10:00-03:00', 'iniciar', falha=True)            # cadastro zerado


def test_sorteio_com_5_jogadores(partida):
    import hashlib
    import re
    P = partida
    pessoais = ['ana@p.com', 'beto@p.com', 'caio@p.com', 'duda@p.com', 'edu@p.com']
    for i, x in enumerate(pessoais[:3]):
        P.mandar(x, f'2026-12-01T1{i}:00:00-03:00', 'Quero jogar', assunto='INSCRIÇÃO')
    P.mandar('ana@p.com', '2026-12-01T15:00:00-03:00', 'inscrição de novo')          # repetida: conta uma vez
    P.rodar('2026-12-01T16:00:00-03:00', 'rodar')
    assert 'Inscrições abertas: 3' in (P.repo / 'docs' / 'index.html').read_text()
    assert 'precisa de 4 a 6' in P.rodar('2026-12-01T16:10:00-03:00', 'sorteio', falha=True)  # 3 não bastam
    P.mandar('duda@p.com', '2026-12-01T16:30:00-03:00', 'Inscrição', assunto='INSCRIÇÃO')
    P.mandar('Edu Lima <edu@p.com>', '2026-12-01T17:00:00-03:00', 'Inscrição', assunto='Diplomacia')
    P.rodar('2026-12-01T18:00:00-03:00', 'rodar')
    assert sum(1 for s in P.saidas() if s['assunto'].endswith('Inscrição recebida')) == 6
    P.rodar('2026-12-01T19:00:00-03:00', 'sorteio')
    avisos = [s for s in P.saidas() if s['assunto'].endswith('Seu Reino')]
    assert sorted(a['para'][0] for a in avisos) == pessoais
    sorteados = {}
    for a in avisos:
        reino = re.search(r'Reino (.+?)\. Não conte', a['texto']).group(1)
        codigo = re.search(r'código ([A-Z0-9]{6})', a['texto']).group(1)
        sorteados[reino] = (a['para'][0], codigo)
    assert sorted(sorteados) == ['Aquitaine', 'Aragón', 'Fas', 'London', 'Île-de-France']    # Portugal fica neutro
    anuncio = [s for s in P.saidas() if s['assunto'].endswith('Sorteio dos Reinos')][0]
    assert anuncio['para'] == [] and sorted(anuncio['cco']) == pessoais and 'Portugal' in anuncio['texto']
    assert not any(x in anuncio['texto'] for x in pessoais)
    impressao = re.search(r'Impressão digital do sorteio: ([0-9a-f]{16})', anuncio['texto']).group(1)
    pagina = (P.repo / 'docs' / 'index.html').read_text()
    assert impressao in pagina and 'cadastrados: 0 de 5' in pagina and not any(x in pagina for x in pessoais)
    bruto = (P.repo / 'partida' / 'cofre.bin').read_bytes()
    assert not any(x.encode() in bruto for x in pessoais)
    # o compromisso confere com o que ficou guardado, e a linha de conferência não traz o endereço inteiro de ninguém
    sys.path.insert(0, str(P.repo))
    from motor.automatico import linha_do_sorteio
    sys.path.pop(0)
    linha = linha_do_sorteio(P.cofre_aberto('sorteio.json'))
    assert hashlib.sha256(linha.encode()).hexdigest()[:16] == impressao
    assert 'Edu Lima, ed***@p.com' in linha and not any(x in linha for x in pessoais)

    P.rodar('2026-12-01T19:10:00-03:00', 'sorteio', falha=True)                     # não se sorteia duas vezes
    lon_pessoal, lon_cod = sorteados['London']
    P.mandar(lon_pessoal, '2026-12-02T09:00:00-03:00', f'Meu código: {lon_cod}')     # do e-mail pessoal: recusado
    P.mandar('tarde@p.com', '2026-12-02T09:05:00-03:00', 'inscrição', assunto='INSCRIÇÃO')
    contas = {'London': 'londres.diplo@x.com', 'Île-de-France': 'paris.diplo@x.com', 'Aquitaine': 'aqui.diplo@x.com',
              'Aragón': 'arag.diplo@x.com', 'Fas': 'fas.diplo@x.com'}
    for i, (reino, conta) in enumerate(sorted(contas.items())):
        if reino != 'Fas':
            P.mandar(conta, f'2026-12-02T1{i}:00:00-03:00', f'Olá!\n{sorteados[reino][1].lower()}')
    P.rodar('2026-12-02T16:00:00-03:00', 'rodar')
    assert any(s['assunto'].endswith('Use o Gmail do Reino') and s['para'] == [lon_pessoal] for s in P.saidas())
    assert any(s['assunto'].endswith('Inscrições encerradas') and s['para'] == ['tarde@p.com'] for s in P.saidas())
    cad = [s for s in P.saidas() if 'Cadastro do Reino' in s['assunto']]
    assert sorted(c['para'][0] for c in cad) == sorted(v for r, v in contas.items() if r != 'Fas')
    assert '1 Reino sorteado ainda sem e-mail' in P.rodar('2026-12-02T16:10:00-03:00', 'iniciar', falha=True)
    P.mandar(contas['Fas'], '2026-12-02T17:00:00-03:00', sorteados['Fas'][1])
    P.rodar('2026-12-02T18:00:00-03:00', 'rodar')
    assert 'cadastrados: 5 de 5' in (P.repo / 'docs' / 'index.html').read_text()
    P.rodar('2026-12-03T10:00:00-03:00', 'iniciar')
    e = P.estado()
    abertura = P.saidas()[-1]
    assert sorted(abertura['cco']) == sorted(contas.values()) and 'tratado como neutro: Portugal' in abertura['texto']
    us = {u['local']: u for u in e['unidades']}
    assert all(us[x]['tipo'] == 'K' and us[x]['reino'] is None for x in ('Por1', 'Ale1', 'Alg1', 'Sev1', 'Tol1', 'Ast1'))
    assert 'Chm1' not in us and us['Chm2']['tipo'] == 'I'
    assert e['sem_jogador'] == ['Portugal'] and e['donos']['Por'] is None
    assert 'Portugal' not in (P.repo / 'docs' / 'dados' / 'diplomacia_reinos.csv').read_text()


def test_partida_com_4_jogadores_usa_o_mapa_reduzido(partida):
    import re
    P = partida
    pessoais = ['ana@p.com', 'beto@p.com', 'caio@p.com', 'duda@p.com']
    for i, x in enumerate(pessoais):
        P.mandar(x, f'2026-12-01T1{i}:00:00-03:00', 'inscrição', assunto='INSCRIÇÃO')
    P.rodar('2026-12-01T16:00:00-03:00', 'rodar')
    P.rodar('2026-12-01T17:00:00-03:00', 'sorteio')
    avisos = {re.search(r'Reino (.+?)\. Não conte', a['texto']).group(1): re.search(r'código ([A-Z0-9]{6})', a['texto']).group(1)
              for a in P.saidas() if a['assunto'].endswith('Seu Reino')}
    assert sorted(avisos) == ['Aquitaine', 'Aragón', 'Portugal', 'Île-de-France']
    anuncio = [s for s in P.saidas() if s['assunto'].endswith('Sorteio dos Reinos')][0]
    assert 'mapa reduzido' in anuncio['texto']
    contas = {}
    for i, (reino, cod) in enumerate(sorted(avisos.items())):
        contas[reino] = f'r{i}.diplo@x.com'
        P.mandar(contas[reino], f'2026-12-02T1{i}:00:00-03:00', cod)
    P.rodar('2026-12-02T16:00:00-03:00', 'rodar')
    P.rodar('2026-12-03T10:00:00-03:00', 'iniciar')
    e = P.estado()
    assert e['mapa'] == 'mapa_4j' and not e['sem_jogador'] and len(e['unidades']) == 46
    # primeiro turno no mapa reduzido: o programa precisa reabrir o mapa certo
    P.mandar(contas['Aragón'], '2026-12-04T10:00:00-03:00', 'A Val1-Val2')
    P.rodar('2026-12-04T11:00:00-03:00')
    conf = [s for s in P.saidas() if s['para'] == [contas['Aragón']] and 'Ordens recebidas' in s['assunto']][-1]
    assert 'lida e válida' in conf['texto']
    P.rodar('2026-12-08T00:17:00-03:00')
    e = P.estado()
    assert e['turno'] == 1 and e['fase'] in ('ordens', 'retiradas') or e['turno'] == 2
    assert any(u['local'] == 'Val2' and u['reino'] == 'Aragón' for u in e['unidades'])
    assert 'Londres' not in (P.repo / 'docs' / 'index.html').read_text() and 'London' not in (P.repo / 'docs' / 'dados' / 'diplomacia_reinos.csv').read_text()


def _comecar(P):
    for reino, email in JOGADORES:
        P.rodar('2026-12-05T09:30:00-03:00', 'cadastrar', reino, email)
    P.rodar('2026-12-05T10:00:00-03:00', 'iniciar')


def test_voltar_fase_desfaz_e_todos_reenviam(partida):
    P = partida
    _comecar(P)
    assert 'não há fase' in P.rodar('2026-12-06T10:00:00-03:00', 'voltar_fase', 'VOLTAR', falha=True)
    P.mandar('ara@x.com', '2026-12-07T09:00:00-03:00', 'I Ara1-Ara2')
    P.mandar('por@x.com', '2026-12-07T09:30:00-03:00', 'I Por1-Por2')
    P.rodar('2026-12-10T00:17:00-03:00')                         # Primavera resolvida direto (sem retiradas)
    e = P.estado()
    assert (e['turno'], e['estacao']) == (2, 'Outono')
    assert list((P.repo / 'docs' / 'turnos').glob('T01_*relatorio.pdf'))
    # ação da ONU depois da resolução: tem de sobreviver à volta
    P.mandar('lon@x.com', '2026-12-10T08:50:00-03:00', 'Acusado: Fas\nCategoria: b\nData do fato: 09/12/2026\nRelato: ofendeu a Central',
             assunto='ONU: ofensa')
    P.rodar('2026-12-10T09:00:00-03:00')
    # jogada "errada" de Portugal mandada depois do prazo original: descartada na volta
    P.mandar('por@x.com', '2026-12-10T10:00:00-03:00', 'I Por2-Leo2')
    assert 'VOLTAR' in P.rodar('2026-12-10T11:00:00-03:00', 'voltar_fase', 'sim', falha=True)
    P.rodar('2026-12-10T12:00:00-03:00', 'voltar_fase', 'VOLTAR')
    e = P.estado()
    assert (e['turno'], e['estacao'], e['fase']) == (1, 'Primavera', 'ordens')
    assert e['prazo'].startswith('2026-12-14T23:59')            # duração da Fase 2 da Primavera contada da volta
    assert e['onu']['London']['caucao'] == 5 and e['tesouro']['London'] == -5
    assert {u['local']: u['reino'] for u in e['unidades']}['Ara1'] == 'Aragón'
    assert not list((P.repo / 'docs' / 'turnos').glob('T01_*relatorio.pdf'))
    aviso = P.saidas()[-1]
    assert aviso['assunto'].endswith('Fase desfeita · Turno 1 · Primavera de 1187') and 'de novo' in aviso['texto']
    # as ordens antigas não valem: só quem reenviar move
    P.mandar('por@x.com', '2026-12-11T09:00:00-03:00', 'I Por1-Por4')
    P.rodar('2026-12-15T00:17:00-03:00')
    e = P.estado()
    u = {x['local']: x['reino'] for x in e['unidades']}
    assert e['turno'] == 2 and u.get('Por4') == 'Portugal' and u.get('Ara1') == 'Aragón' and 'Ara2' not in u
    # pode voltar de novo, e mais de uma vez seguida
    P.rodar('2026-12-15T10:00:00-03:00', 'voltar_fase', 'VOLTAR', '2026-12-20')
    e = P.estado()
    assert e['turno'] == 1 and e['prazo'].startswith('2026-12-20T23:59') and e['onu']['London']['caucao'] == 5


def test_congelamento_pela_onu_e_prorrogacao(partida):
    P = partida
    _comecar(P)
    # cada caso: pedido da categoria b (sem votação), defesa vencida, decisão. A escada de penas é percorrida em test_regras_aprovadas
    P.mandar('fas@x.com', '2026-12-06T10:00:00-03:00', 'Acusado: London\nCategoria: b\nData do fato: 05/12/2026\nRelato: ofendeu', assunto='ONU: um')
    P.mandar('por@x.com', '2026-12-06T10:00:00-03:00', 'Acusado: Aragón\nCategoria: b\nData do fato: 05/12/2026\nRelato: ofendeu', assunto='ONU: dois')
    P.rodar('2026-12-06T10:17:00-03:00')
    P.rodar('2026-12-08T10:17:00-03:00')
    emails = {r: x.split(',')[0] for r, x in JOGADORES}
    for c in P.cofre_aberto('onu.json')['casos']:
        P.mandar(emails[c['condutor']], '2026-12-08T11:00:00-03:00', 'RESULTADO: PROCEDENTE, GRAVE 3', assunto=f"Re: [Diplomacia] ONU · caso {c['n']} · conduzir")
    P.rodar('2026-12-08T11:17:00-03:00')
    e = P.estado()
    assert e['onu']['Aragón']['condenacoes'] == 3 and e['onu']['Aragón']['congelado_ate'] == 1
    P.mandar('lon@x.com', '2026-12-07T09:00:00-03:00', 'I Lon1-Lon2')
    P.mandar('ara@x.com', '2026-12-07T09:00:00-03:00', 'I Ara1-Ara2')
    P.mandar('por@x.com', '2026-12-07T09:00:00-03:00', 'I Por1-Por2')
    P.rodar('2026-12-10T00:17:00-03:00')
    u = {x['local']: x['reino'] for x in P.estado()['unidades']}
    assert u.get('Lon1') == 'London' and u.get('Ara1') == 'Aragón' and u.get('Por2') == 'Portugal'
    # prorrogação
    assert 'turnos' in P.rodar('2026-12-10T10:00:00-03:00', 'prorrogar', 'dois', falha=True)
    P.rodar('2026-12-10T10:05:00-03:00', 'prorrogar', '4')
    assert P.estado()['turnos_total'] == 24 and 'Turno 24' in P.saidas()[-1]['texto']


# ------------------------------------------------------------------ mensagens: o que vale e o que não vale
def test_mensagem_sem_ordem_nao_apaga_a_anterior_e_resposta_automatica_e_ignorada(partida):
    P = partida
    _comecar(P)
    P.mandar('por@x.com', '2026-12-06T09:00:00-03:00', 'I Por1-Por2')
    P.mandar('por@x.com', '2026-12-06T10:00:00-03:00', 'Obrigado, valeu!')
    P.mandar('ara@x.com', '2026-12-06T10:00:00-03:00', 'A Ara1-Ara2', Auto_Submitted='auto-replied')
    n = len(P.saidas())
    P.rodar('2026-12-06T11:17:00-03:00')
    s = P.saidas()[n:]
    assert len(s) == 2 and all(x['para'] == ['por@x.com'] for x in s)           # o robô de férias fica sem resposta
    assert 'Nenhuma ordem reconhecida' in s[1]['texto'] and 'Continua valendo a sua mensagem de 06/12 às 09:00' in s[1]['texto']
    P.rodar('2026-12-10T00:17:00-03:00')
    u = {x['local']: x['reino'] for x in P.estado()['unidades']}
    assert u.get('Por2') == 'Portugal' and u.get('Ara1') == 'Aragón'


def test_conferencia_explica_cada_ordem_e_lista_quem_ficou_sem_ordem(partida):
    P = partida
    _comecar(P)
    P.mandar('ara@x.com', '2026-12-06T09:00:00-03:00', 'A Val1-Val2\nA Cat1 S A Val1-Val3\nI Ara1 S I Portugal Por1-Leo1\nA Lon9-Lon1')
    P.rodar('2026-12-06T10:17:00-03:00')
    t = P.saidas()[-1]['texto']
    assert 'A Val1-Val2  ->  lida e válida' in t
    assert 'Unidades sem ordem' not in t or 'A Val1' not in t.split('Unidades sem ordem')[1]
    assert 'ANULADA' in t


def test_etiqueta_do_formulario_impede_ordem_de_outra_fase(partida):
    P = partida
    _comecar(P)
    P.mandar('por@x.com', '2026-12-06T09:00:00-03:00', 'I Por1-Por2', assunto='[Diplomacia] Ordens de Portugal [T1-P-F2]')
    P.mandar('ara@x.com', '2026-12-06T09:00:00-03:00', 'I Ara1-Ara2', assunto='[Diplomacia] Ordens de Aragón [T9-O-F3]')
    n = len(P.saidas())
    P.rodar('2026-12-06T10:17:00-03:00')
    t = {x['para'][0]: x['texto'] for x in P.saidas()[n:]}
    assert 'lida e válida' in t['por@x.com'] and 'para outra fase' in t['ara@x.com']
    P.rodar('2026-12-10T00:17:00-03:00')
    u = {x['local']: x['reino'] for x in P.estado()['unidades']}
    assert u.get('Por2') == 'Portugal' and u.get('Ara1') == 'Aragón'


def test_pronto_so_adianta_a_fase_se_todos_marcarem(partida):
    P = partida
    _comecar(P)
    todos = [e.split(',')[0] for _, e in JOGADORES]
    ordens = {'por@x.com': 'I Por1-Por2\nPRONTO', 'ara@x.com': 'I Ara1-Ara2\npronto!'}
    for x in todos[:-1]:
        P.mandar(x, '2026-12-06T09:00:00-03:00', ordens.get(x, 'Pronto'))
    P.rodar('2026-12-06T10:17:00-03:00')
    assert P.estado()['turno'] == 1                                             # falta Fas
    P.mandar('fas@x.com', '2026-12-06T11:00:00-03:00', 'A Fas1-Fas2')           # mandou ordens, mas não marcou
    P.rodar('2026-12-06T11:17:00-03:00')
    assert P.estado()['turno'] == 1
    P.mandar('fas@x.com', '2026-12-06T12:00:00-03:00', 'PRONTO')                # confirma as ordens que já tinha mandado
    P.mandar('por@x.com', '2026-12-06T12:05:00-03:00', 'I Por1-Por4')           # Portugal muda de ideia e deixa de estar pronto
    P.rodar('2026-12-06T12:17:00-03:00')
    assert P.estado()['turno'] == 1
    P.mandar('por@x.com', '2026-12-06T13:00:00-03:00', 'PRONTO')
    n = len(P.saidas())
    P.rodar('2026-12-06T13:17:00-03:00')
    e = P.estado()
    u = {x['local']: x['reino'] for x in e['unidades']}
    assert e['turno'] == 2 and u.get('Por4') == 'Portugal' and u.get('Ara2') == 'Aragón'
    assert e['prazo'].startswith('2026-12-11T23:59')                             # Outono: 5 dias contados de hoje
    rel = next(x for x in P.saidas()[n:] if 'relatório do turno' in x['assunto'])
    assert 'Todos os Reinos marcaram PRONTO' in rel['texto']


def test_prazo_vencido_nao_pode_ser_adiado(partida):
    P = partida
    _comecar(P)
    assert 'já venceu' in P.rodar('2026-12-10T00:05:00-03:00', 'adiar', '1', falha=True)


# ------------------------------------------------------------------ Gmail fora do ar
def test_gmail_fora_do_ar_nao_perde_nada_nem_refaz_o_sorteio(partida):
    P = partida
    pessoais = ['ana@p.com', 'beto@p.com', 'caio@p.com', 'duda@p.com']
    for i, x in enumerate(pessoais):
        P.mandar(x, f'2026-12-01T1{i}:00:00-03:00', 'oi', assunto='Inscrição')
    P.rodar('2026-12-01T16:00:00-03:00', 'rodar')
    saida = P.rodar('2026-12-01T17:00:00-03:00', 'sorteio', correio='conexao')
    assert '0 e-mails enviados; 5 na fila' in saida and 'OSError' in saida
    antes = P.cofre_aberto('sorteio.json')
    assert not any('Seu Reino' in x['assunto'] for x in P.saidas())
    assert 'já foi feito' in P.rodar('2026-12-01T17:05:00-03:00', 'sorteio', falha=True)
    P.rodar('2026-12-01T18:17:00-03:00', 'rodar')                                # hora seguinte: sai tudo, com o mesmo sorteio
    avisos = [x for x in P.saidas() if x['assunto'].endswith('Seu Reino')]
    assert sorted(x['para'][0] for x in avisos) == pessoais and P.cofre_aberto('sorteio.json') == antes
    n = len(P.saidas())
    P.rodar('2026-12-01T19:17:00-03:00', 'rodar')
    assert len(P.saidas()) == n                                                  # nada repetido
    # um só e-mail falha: os outros saem, e ele é tentado de novo
    P.mandar('xis@p.com', '2026-12-01T20:00:00-03:00', 'oi', assunto='INSCRIÇÃO')
    assert '1 na fila' in P.rodar('2026-12-01T20:17:00-03:00', 'rodar', correio='Inscrições encerradas')
    P.rodar('2026-12-01T21:17:00-03:00', 'rodar')
    assert P.saidas()[-1]['assunto'].endswith('Inscrições encerradas')


# ------------------------------------------------------------------ inscrições
def test_so_vira_inscricao_quem_pede_inscricao(partida):
    P = partida
    P.mandar('Loja <promo@loja.com>', '2026-12-01T10:00:00-03:00', 'Para cancelar inscrição clique aqui', assunto='Inscrição premiada',
             List_Unsubscribe='<https://loja.com/x>')
    P.mandar('no-reply@google.com', '2026-12-01T10:00:00-03:00', 'Inscrição', assunto='Inscrição')
    P.mandar('tio@p.com', '2026-12-01T10:00:00-03:00', 'Fulano, como faço a inscrição do meu filho na escola?', assunto='Dúvida')
    P.mandar('ana@p.com', '2026-12-01T11:00:00-03:00', 'Quero jogar', assunto='Inscrição')
    P.mandar('beto@p.com', '2026-12-01T11:00:00-03:00', 'Quero me inscrever', assunto='Diplomacia')
    P.rodar('2026-12-01T12:17:00-03:00', 'rodar')
    assert list(P.cofre_aberto('inscritos.json')) == ['ana@p.com', 'beto@p.com']
    P.mandar('ana@p.com', '2026-12-01T13:00:00-03:00', 'CANCELAR INSCRIÇÃO', assunto='Re: [Diplomacia] Inscrição recebida')
    P.rodar('2026-12-01T13:17:00-03:00', 'rodar')
    assert list(P.cofre_aberto('inscritos.json')) == ['beto@p.com']


# ------------------------------------------------------------------ registro público e botões
def test_erro_inesperado_nao_mostra_conteudo_no_registro_publico(partida):
    P = partida
    _comecar(P)
    arq = P.repo / 'regras' / 'unidades.csv'
    arq.write_text(arq.read_text().replace('Cavalaria,3,', 'Cavalaria,ana.silva@gmail.com,'))
    saida = P.rodar('2026-12-06T10:17:00-03:00', falha=True)                      # a fixture já recusa qualquer endereço na saída
    assert 'ERRO ValueError em dados.py' in saida and 'Nada foi gravado' in saida


def test_botao_do_github_le_os_campos_do_arquivo_do_evento(partida, tmp_path):
    P = partida
    ev = tmp_path / 'evento.json'
    P.env['GITHUB_EVENT_PATH'] = str(ev)
    for reino, email in JOGADORES:
        ev.write_text(json.dumps({'inputs': {'acao': 'cadastrar', 'reino': reino, 'email': email, 'dias': '1', 'data': ''}}))
        P.rodar('2026-12-05T09:30:00-03:00', 'evento')
    ev.write_text(json.dumps({'inputs': {'acao': 'iniciar', 'data': '2026-12-12', 'reino': '', 'email': ''}}))
    P.rodar('2026-12-05T10:00:00-03:00', 'evento')
    assert P.estado()['prazo'].startswith('2026-12-12T23:59')
    ev.write_text(json.dumps({'inputs': {'acao': 'voltar_fase', 'confirmacao': '', 'data': '2026-12-20'}}))
    assert 'escreva VOLTAR' in P.rodar('2026-12-05T11:00:00-03:00', 'evento', falha=True)
    ev.write_text(json.dumps({'schedule': '17 * * * *'}))                          # execução agendada: sem campos
    assert 'nada novo' in P.rodar('2026-12-05T11:17:00-03:00', 'evento')


def test_sem_segredos_a_rotina_nao_falha(partida):
    P = partida
    chave = P.env.pop('CHAVE_ESTADO')
    assert 'segredos ainda não cadastrados' in P.rodar('2026-12-05T10:00:00-03:00')
    P.env['CHAVE_ESTADO'], P.env['DIP_CORREIO_PASTA'] = chave, ''
    P.env['GMAIL_SENHA_APP'] = ''
    assert 'GMAIL_SENHA_APP' in P.rodar('2026-12-05T10:00:00-03:00')


def test_chave_errada_nao_apaga_a_partida(partida):
    P = partida
    _comecar(P)
    from motor import cofre
    certa, P.env['CHAVE_ESTADO'] = P.env['CHAVE_ESTADO'], cofre.nova_chave()
    antes = (P.repo / 'partida' / 'cofre.bin').read_bytes()
    assert 'não abre o cofre' in P.rodar('2026-12-06T10:00:00-03:00', falha=True)
    assert (P.repo / 'partida' / 'cofre.bin').read_bytes() == antes
    P.env['CHAVE_ESTADO'] = certa
    P.rodar('2026-12-06T11:00:00-03:00')


# ------------------------------------------------------------------ o que a página publica
def test_pagina_do_jogo_nao_leva_nada_sigiloso(partida):
    P = partida
    _comecar(P)
    P.mandar('lon@x.com', '2026-12-07T10:00:00-03:00', 'I Lon1-Lon2')
    P.rodar('2026-12-10T00:17:00-03:00')
    P.rodar('2026-12-15T00:17:00-03:00')
    P.mandar('lon@x.com', '2026-12-16T10:00:00-03:00', 'Transferir 7 Coroas a Fas')
    P.rodar('2026-12-18T00:17:00-03:00')
    e = P.estado()
    assert e['tesouro']['London'] == 3 and e['transferencias']
    atual = json.loads((P.repo / 'docs' / 'jogar' / 'atual.json').read_text())
    p = atual['partida']
    assert atual['etiqueta'] == 'T3-P-F2' and atual['endereco'] == 'jogo@x.com'
    assert p['tesouro'] == p['tesouro_estimado'] == e['tesouro_estimado'] and p['tesouro']['London'] == 10   # estimado, não o real
    assert 'transferencias' not in p and 'registro' not in p and '@x.com' not in json.dumps(p)
    pacote = json.loads((P.repo / 'docs' / 'jogar' / 'juiz.json').read_text())
    assert not any('estado/' in n or 'cofre' in n or 'privado' in n for n in pacote) and '@x.com' not in json.dumps(pacote)


def test_ritmo_rapido_nos_dois_primeiros_anos_e_pergunta_a_central(partida):
    P = partida
    (P.repo / 'partida' / 'calendario.json').unlink()
    P.env['CENTRAL_EMAIL'] = 'central@x.com'
    pergunta = lambda: [s for s in P.saidas() if 'Aumentar os prazos' in s['assunto']]
    lembretes = lambda: [s for s in P.saidas() if s['assunto'].count('Lembrete')]
    _comecar(P)
    assert P.estado()['prazo'].startswith('2026-12-06T23:59')
    comeco = [s for s in P.saidas() if 'A partida começou' in s['assunto']][0]
    assert 'Primavera: 1 dia para a Fase 2' in comeco['texto'] and 'ritmo rápido' in comeco['texto']
    P.rodar('2026-12-06T11:00:00-03:00')
    assert not lembretes()                                                  # num dia só, o aviso de 24 h não serve
    P.rodar('2026-12-06T16:17:00-03:00')
    assert len(lembretes()) == 6
    P.rodar('2026-12-07T00:17:00-03:00')
    assert (P.estado()['turno'], P.estado()['prazo'][:16]) == (2, '2026-12-07T23:59')
    P.rodar('2026-12-08T00:17:00-03:00')
    assert (P.estado()['fase'], P.estado()['prazo'][:16]) == ('retiradas', '2026-12-09T23:59')     # Outono: 2 dias, como antes
    P.rodar('2026-12-10T00:17:00-03:00')
    assert P.estado()['turno'] == 3 and not pergunta()
    P.rodar('2026-12-11T00:17:00-03:00')
    assert (P.estado()['turno'], P.estado()['estacao']) == (4, 'Outono')
    (q,) = pergunta()
    assert q['para'] == ['central@x.com'] and 'Ano 3' in q['assunto'] and 'ritmo_normal' in q['texto']
    assert 'Primavera: 4 dias' in q['texto'] and 'Primavera: 1 dia' in q['texto']
    # sem resposta continua rápido; com o botão, vale a partir da fase seguinte
    P.rodar('2026-12-11T09:00:00-03:00', 'ritmo_normal')
    assert P.estado()['prazo'].startswith('2026-12-11T23:59')
    assert any('Ritmo normal' in s['assunto'] for s in P.saidas())
    P.rodar('2026-12-12T00:17:00-03:00')
    P.rodar('2026-12-14T00:17:00-03:00')
    assert (P.estado()['turno'], P.estado()['prazo'][:16]) == (5, '2026-12-17T23:59')
    assert 'já é o normal' in P.rodar('2026-12-14T09:00:00-03:00', 'ritmo_normal')
    P.rodar('2026-12-14T10:00:00-03:00', 'ritmo_rapido')
    assert json.loads((P.repo / 'partida' / 'calendario.json').read_text())['ritmo'] == 'rapido'
    # uma partida nova começa rápida outra vez
    P.rodar('2026-12-14T11:00:00-03:00', 'nova_partida', 'APAGAR')
    assert not (P.repo / 'partida' / 'calendario.json').exists()
