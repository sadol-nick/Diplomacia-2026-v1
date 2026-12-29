"""Efeito das decisões da ONU (motor/casos_onu.py) e da Deposição Real no estado da partida.

Toda ação fica registrada em estado.acoes_central. Assim, se a Central voltar uma fase
(botão voltar_fase), as ações tomadas depois daquele ponto são reaplicadas sobre o estado
restaurado e não se perdem.

Penalidades, em sequência, pelo número de condenações do Reino na partida:
  1ª advertência · 2ª multa · 3ª congelamento por 1 turno · 4ª perda de PV e congelamento por 2 turnos · 5ª Deposição Real
Em ofensa pessoal grave, a ONU pode ir direto à 3ª ("grave") ou a uma posterior ("grave 4", "grave 5").
"""
import re

from . import economia
from .dados import num

ESCADA = {1: 'advertencia', 2: 'multa', 3: 'congelamento', 4: 'perda_pv', 5: 'deposicao'}


def _ficha(estado, reino):
    return estado.onu.setdefault(reino, {'negados': 0, 'condenacoes': 0, 'caucao': 0, 'pv': 0,
                                         'congelado_de': 0, 'congelado_ate': 0})


def caucao_devida(regras, estado, reino):
    p = regras.p['onu']
    return p['caucao'] + p.get('caucao_incremento', 5) * _ficha(estado, reino)['negados']


def _cobrar(estado, reino, valor):
    """Desconta do Tesouro real e do estimado. Se faltar, o Tesouro fica negativo: a dívida sai da Produção seguinte."""
    estado.tesouro[reino] = estado.tesouro.get(reino, 0) - valor
    estado.tesouro_estimado[reino] = estado.tesouro_estimado.get(reino, 0) - valor


def _congelar(estado, reino, turnos):
    f = _ficha(estado, reino)
    inicio = estado.turno if estado.fase == 'ordens' else estado.turno + 1
    if f['congelado_ate'] >= inicio:            # já congelado: estende
        inicio = f['congelado_ate'] + 1
    else:
        f['congelado_de'] = inicio
    f['congelado_ate'] = inicio + turnos - 1
    return f['congelado_de'], f['congelado_ate']


def congelado(estado, reino, turno=None):
    f = estado.onu.get(reino)
    t = estado.turno if turno is None else turno
    return bool(f) and f['congelado_de'] <= t <= f['congelado_ate']


def aplicar(mapa, regras, estado, acao, reino, detalhe='', registrar=True):
    """Executa a ação e devolve as linhas do aviso público. Não manda e-mail (quem chama decide)."""
    p = regras.p['onu']
    f = _ficha(estado, reino)
    msgs = []
    if acao == 'onu_pedido':
        v = caucao_devida(regras, estado, reino)
        if f['caucao']:
            raise SystemExit(f'{reino} já tem um pedido em andamento na ONU')
        _cobrar(estado, reino, v)
        f['caucao'] = v
        msgs.append(f'{reino} pediu a abertura de um caso na ONU e depositou caução de {num(v)} Coroas.')
    elif acao == 'onu_resultado':
        if not f['caucao']:
            raise SystemExit(f'{reino} não tem pedido em andamento na ONU')
        res = detalhe.strip().lower()
        if res.startswith('proced'):
            _cobrar(estado, reino, -f['caucao'])
            msgs.append(f'O pedido de {reino} foi considerado procedente: a caução de {num(f["caucao"])} Coroas foi devolvida.')
            f['caucao'] = 0
        elif res.startswith('neg') or res.startswith('improc') or res.startswith('recus'):
            f['negados'] += 1
            msgs.append(f'O pedido de {reino} foi negado e a caução de {num(f["caucao"])} Coroas ficou perdida. '
                        f'Pedidos negados de {reino}: {f["negados"]}. Próxima caução: {num(caucao_devida(regras, estado, reino))} Coroas.')
            f['caucao'] = 0
            if f['negados'] >= 3:
                msgs.append('A partir do 3º pedido negado, cada novo pedido negado conta como condenação por uso abusivo da ONU.')
                msgs += aplicar(mapa, regras, estado, 'onu_condenar', reino, 'abuso', registrar=False)
        else:
            raise SystemExit('no campo detalhe, escreva procedente ou negado')
    elif acao == 'onu_arquivar':
        if not f['caucao']:
            raise SystemExit(f'{reino} não tem pedido em andamento na ONU')
        _cobrar(estado, reino, -f['caucao'])
        msgs.append(f'A caução de {num(f["caucao"])} Coroas foi devolvida a {reino}.')
        f['caucao'] = 0
    elif acao == 'onu_condenar':
        m = re.match(r'^grave\D*(\d)?', detalhe.strip().lower())
        grave = bool(m)
        n = f['condenacoes'] + 1
        if grave:
            n = max(n, min(5, max(3, int(m.group(1) or 3))))
        f['condenacoes'] = n
        pena = ESCADA.get(min(n, 5))
        cab = f'Condenação nº {n} de {reino} pela ONU' + (' (ofensa grave)' if grave else '') + ': '
        if pena == 'advertencia':
            msgs.append(cab + 'Advertência formal.')
        elif pena == 'multa':
            _cobrar(estado, reino, p['multa'])
            msgs.append(cab + f'multa de {num(p["multa"])} Coroas, descontada do Tesouro (o que faltar sai da Produção seguinte).')
        elif pena == 'congelamento':
            de, ate = _congelar(estado, reino, 1)
            msgs.append(cab + f'congelamento do Reino no Turno {de}: Unidades estacionárias e nenhuma ordem da Fase 4.')
        elif pena == 'perda_pv':
            f['pv'] += p['perda_pv']
            de, ate = _congelar(estado, reino, 2)
            msgs.append(cab + f'perda de {num(p["perda_pv"])} Pontos de Vitória e congelamento nos Turnos {de} e {ate}.')
        else:
            msgs.append(cab + 'Deposição Real.')
            msgs += economia.depor(estado, reino, regras)
    elif acao == 'depor':
        msgs += economia.depor(estado, reino, regras)
    else:
        raise SystemExit(f'ação desconhecida: {acao}')
    if registrar:
        estado.acoes_central.append({'acao': acao, 'reino': reino, 'detalhe': detalhe,
                                     'turno': estado.turno, 'fase': estado.fase})
    return msgs


def reaplicar(mapa, regras, estado, acoes):
    """Reaplica, em silêncio, ações da Central registradas depois de um ponto restaurado."""
    for a in acoes:
        try:
            aplicar(mapa, regras, estado, a['acao'], a['reino'], a.get('detalhe', ''))
        except SystemExit:
            pass
