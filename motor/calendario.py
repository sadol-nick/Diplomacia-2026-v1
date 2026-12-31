"""Prazos das fases.

Cada fase dura um número fixo de dias (por estação), contado a partir do prazo anterior, e vence sempre
no mesmo horário (23h59). A Central ajusta pelo botão do GitHub: adia, marca outra data ou muda as durações.
As durações alteradas ficam em partida/calendario.json, público, para todos verem.
A partida começa em ritmo rápido (inicio_rapido, em regras/parametros.yaml): 1 dia de ordens até a Central passar ao ritmo normal.
"""
import json
import os
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .dados import RAIZ, conta, num

AJUSTES = os.path.join(RAIZ, 'partida', 'calendario.json')
NOMES = ['segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo']


def fuso(regras):
    return ZoneInfo(regras.p['calendario']['fuso'])


def agora(regras):
    """Relógio da rotina; DIP_AGORA (ISO) permite simular datas nos testes."""
    if os.environ.get('DIP_AGORA'):
        t = datetime.fromisoformat(os.environ['DIP_AGORA'])
        return t if t.tzinfo else t.replace(tzinfo=fuso(regras))
    return datetime.now(fuso(regras))


def _hora(regras):
    h, m = (int(x) for x in str(regras.p['calendario']['hora']).split(':'))
    return h, m


def _ajustes():
    if os.path.exists(AJUSTES):
        with open(AJUSTES, encoding='utf-8') as fh:
            return json.load(fh)
    return {}


def ritmo(regras):
    """'rapido' ou 'normal'. Toda partida começa no rápido, se as regras tiverem inicio_rapido."""
    return _ajustes().get('ritmo') or ('rapido' if regras.p['calendario'].get('inicio_rapido') else 'normal')


def hora_de_perguntar(regras, turno, estacao):
    """No Outono do último ano rápido, e de cada ano seguinte enquanto o ritmo não mudar."""
    r = regras.p['calendario'].get('inicio_rapido')
    return bool(r) and ritmo(regras) == 'rapido' and estacao == 'Outono' and turno >= 2 * int(r['anos'])


def duracoes(regras, qual=None):
    """{estacao: {'ordens': dias, 'retiradas': dias}}, já com os ajustes da Central. qual: 'rapido' ou 'normal' (padrão: o atual)."""
    d = {e: dict(v) for e, v in regras.p['calendario']['duracoes'].items()}
    for e, v in _ajustes().get('duracoes', {}).items():
        d.setdefault(e, {}).update({k: int(x) for k, x in v.items()})
    if (qual or ritmo(regras)) == 'rapido':
        for v in d.values():
            v['ordens'] = int(regras.p['calendario']['inicio_rapido']['ordens'])
    return d


def proximo_prazo(regras, fase, estacao, base):
    """fase: 'ordens' ou 'retiradas'. Conta os dias a partir da data de base e fecha no horário padrão."""
    dias = duracoes(regras)[estacao][fase]
    h, m = _hora(regras)
    b = base.astimezone(fuso(regras))
    return (b + timedelta(days=dias)).replace(hour=h, minute=m, second=0, microsecond=0)


def ler_data(regras, texto):
    """'AAAA-MM-DD' (vale o horário padrão) ou 'AAAA-MM-DD HH:MM'; também aceita DD/MM/AAAA."""
    t = texto.strip()
    m = re.match(r'^(\d{1,2})/(\d{1,2})/(\d{4})(.*)$', t)
    if m:
        t = f'{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}{m.group(4)}'
    if re.match(r'^\d{4}-\d{2}-\d{2}$', t):
        h, mi = _hora(regras)
        t += f' {h:02d}:{mi:02d}'
    try:
        return datetime.strptime(t, '%Y-%m-%d %H:%M').replace(tzinfo=fuso(regras))
    except ValueError:
        raise SystemExit(f'data fora do formato: "{texto}" (use AAAA-MM-DD ou AAAA-MM-DD HH:MM)')


def validar_novo_prazo(regras, atual, novo, agora_):
    """Adiar é livre; antecipar só com a antecedência mínima. Devolve o motivo da recusa, ou ''."""
    if novo <= agora_:
        return 'o novo prazo já passou'
    minimo = float(regras.p['calendario'].get('antecedencia_para_encurtar_horas', 24))
    if atual and novo < atual and novo < agora_ + timedelta(hours=minimo):
        return f'um prazo só pode ser antecipado com pelo menos {num(minimo)} h de antecedência'
    return ''


def ler_duracoes(texto):
    """'Primavera 4 1; Outono 5 2' -> {'Primavera': {'ordens': 4, 'retiradas': 1}, ...}"""
    out = {}
    for parte in re.split(r'[;\n]+', texto):
        m = re.match(r'^\s*(primavera|outono)\D*(\d+)\D+(\d+)\s*$', parte.strip(), re.I)
        if parte.strip() and not m:
            raise SystemExit(f'durações fora do formato: "{parte.strip()}" (use: Primavera 4 1; Outono 5 2)')
        if m:
            out[m.group(1).capitalize()] = {'ordens': int(m.group(2)), 'retiradas': int(m.group(3))}
    if not out:
        raise SystemExit('nenhuma duração informada')
    for v in out.values():
        if min(v.values()) < 1:
            raise SystemExit('cada fase precisa de pelo menos 1 dia')
    return out


def gravar_duracoes(novas=None, novo_ritmo='normal'):
    """Durações escolhidas à mão valem como estão: por isso também encerram o ritmo rápido."""
    atual = _ajustes()
    atual['ritmo'] = novo_ritmo
    if novas:
        atual.setdefault('duracoes', {}).update(novas)
    os.makedirs(os.path.dirname(AJUSTES), exist_ok=True)
    with open(AJUSTES, 'w', encoding='utf-8') as fh:
        json.dump(atual, fh, ensure_ascii=False, indent=1)


def por_extenso(t):
    return f"{NOMES[t.weekday()]}, {t:%d/%m/%Y} às {t:%H:%M}"


def nota_ritmo(regras):
    if ritmo(regras) != 'rapido':
        return ''
    return (f' Este é o ritmo rápido dos {regras.p["calendario"]["inicio_rapido"]["anos"]} primeiros anos; '
            'depois deles a Central decide se os prazos aumentam, e todos são avisados.')


def resumo_duracoes(regras, qual=None):
    d = duracoes(regras, qual)
    dias = lambda n: conta(n, 'dia', 'dias')
    return '; '.join(f'{e}: {dias(v["ordens"])} para a Fase 2 e {dias(v["retiradas"])} para {"as Fases 3 e 4" if e == "Outono" else "a Fase 3"}'
                     for e, v in d.items())
