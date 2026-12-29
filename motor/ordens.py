"""Leitura das ordens escritas no formato das regras (texto do e-mail)."""
import re
from dataclasses import dataclass
from typing import Optional

from .dados import normalizar, resolver_regiao

UNIDADES = ('A', 'N', 'I', 'K')
# teclados de celular trocam o hífen por outros sinais parecidos, e alguns aplicativos criam listas sozinhos
_HIFENS = re.compile(r'\s*(?:-+>|→|➔|➡️?)\s*|[\u2010-\u2015\u2212\uFE58\uFE63\uFF0D]')
_INVISIVEIS = re.compile(r'[\u200b-\u200f\u2060\ufeff\u00ad]')
_MARCADOR = re.compile(r'^(?:[-*•·▪]|\d{1,2}\s*[.)])\s+')


def _limpa(s):
    s = _INVISIVEIS.sub('', s)
    s = re.sub(r'\s+', ' ', _HIFENS.sub('-', s)).strip()
    return _MARCADOR.sub('', s)


@dataclass
class Ordem:
    texto: str
    reino: Optional[str]
    acao: str = ''                 # E, M (mover), S, C, D, CRIAR, ETN, TRANSF
    tipo: str = ''
    merc: bool = False
    local: str = ''
    destino: str = ''
    alvo_tipo: str = ''
    alvo_merc: bool = False
    alvo_reino: object = '__proprio__'   # '__proprio__' quando o Reino não foi escrito
    alvo_local: str = ''
    alvo_destino: str = ''
    via_c: Optional[str] = None
    passagem: bool = False
    cancelar_passagem: bool = False
    feudo: str = ''
    valor: float = 0.0
    reino_destino: str = ''
    erro: str = ''
    nota: str = ''
    seq: int = 0

    def __str__(self):
        return self.texto


def _sem_acento(s):
    return normalizar(s)


def _reg(mapa, toks):
    if not toks:
        return None
    return resolver_regiao(mapa, ' '.join(toks))


def _mover(mapa, toks):
    """Separa 'Loc1-Loc2' (os nomes podem conter hífen). Devolve (origem, destino) ou None."""
    s = ' '.join(toks)
    achados = []
    for i, ch in enumerate(s):
        if ch == '-':
            a, b = s[:i].strip(), s[i + 1:].strip()
            ra, rb = resolver_regiao(mapa, a), resolver_regiao(mapa, b)
            if a and b and ra and rb:
                achados.append((ra, rb))
    if len(achados) == 1:
        return achados[0]
    return None


def _reino_prefixo(mapa, toks):
    """Se os primeiros tokens formam o nome de um Reino, devolve (reino, n_tokens)."""
    for n in range(min(4, len(toks) - 1), 0, -1):
        k = normalizar(' '.join(toks[:n]))
        if k in mapa.apelidos_reino:
            return mapa.apelidos_reino[k], n
    return '__proprio__', 0


def _alvo(mapa, toks, precisa_mover):
    """Interpreta 'U2 [M] [Reino] Loc2[-Loc3]'."""
    if not toks or toks[0].upper() not in UNIDADES:
        return None, 'tipo da unidade apoiada não informado'
    t = toks[0].upper()
    i = 1
    merc = False
    if len(toks) > 2 and toks[1].upper() == 'M':
        merc, i = True, 2
    reino, n = _reino_prefixo(mapa, toks[i:])
    i += n
    resto = toks[i:]
    mv = _mover(mapa, resto)
    if mv:
        return (t, merc, reino, mv[0], mv[1]), ''
    if precisa_mover:
        return None, 'comboio precisa de origem e destino (Loc2-Loc3)'
    r = _reg(mapa, resto)
    if not r:
        return None, f'região não reconhecida: {" ".join(resto)}'
    return (t, merc, reino, r, ''), ''


def interpretar(linha, reino, mapa, seq=0):
    o = Ordem(texto=_limpa(linha), reino=reino, seq=seq)
    s = o.texto.rstrip('.').strip()
    if not s:
        return None
    m = re.search(r'\(\s*cancelar\s+passagem\s*\)', s, re.I)
    if m:
        o.cancelar_passagem = True
        s = (s[:m.start()] + s[m.end():]).strip()
    m = re.search(r'\(\s*passagem\s*\)', s, re.I)
    if m:
        o.passagem = True
        s = (s[:m.start()] + s[m.end():]).strip()
    m = re.search(r'\bvia\s+c\s+(.+)$', s, re.I)
    if m:
        k = normalizar(m.group(1))
        if k not in mapa.apelidos_reino:
            o.erro = f'Reino do comboio não reconhecido: {m.group(1)}'
            return o
        o.via_c = mapa.apelidos_reino[k]
        s = s[:m.start()].strip()
    toks = s.split(' ')
    cab = _sem_acento(toks[0])
    if cab == 'etn':
        o.acao = 'ETN'
        nome = re.sub(r'\d+$', '', ' '.join(toks[1:])).strip()
        f = mapa.apelidos_feudo.get(normalizar(nome))
        if not f:
            o.erro = f'Feudo não reconhecido: {nome}'
        o.feudo = f or ''
        return o
    if cab.startswith('transfer'):
        o.acao = 'TRANSF'
        m = re.match(r'^\S+\s+(\d+(?:[.,]\d+)?)\s+coroas?\s+(?:a|ao|à|para)\s+(.+)$', s, re.I)
        if not m:
            o.erro = 'formato esperado: Transferir X Coroas a Reino'
            return o
        o.valor = float(m.group(1).replace(',', '.'))
        k = normalizar(m.group(2))
        if k not in mapa.apelidos_reino or mapa.apelidos_reino[k] is None:
            o.erro = f'Reino não reconhecido: {m.group(2)}'
            return o
        o.reino_destino = mapa.apelidos_reino[k]
        return o
    if toks[0].upper() not in UNIDADES:
        o.erro = 'a ordem deve começar pelo tipo da unidade (A, N, I ou K), por ETN ou por Transferir'
        return o
    o.tipo = toks[0].upper()
    i = 1
    if len(toks) > 2 and toks[1].upper() == 'M':
        o.merc, i = True, 2
    resto = toks[i:]
    # Estacionário / Dispensa
    if len(resto) >= 2 and resto[-1].upper() in ('E', 'D'):
        r = _reg(mapa, resto[:-1])
        if r:
            o.acao, o.local = resto[-1].upper(), r
            return o
    # Suporte / Comboio
    for k, tk in enumerate(resto):
        if k > 0 and tk.upper() in ('S', 'C'):
            r = _reg(mapa, resto[:k])
            if not r:
                continue
            o.local = r
            o.acao = tk.upper()
            alvo, err = _alvo(mapa, resto[k + 1:], precisa_mover=(o.acao == 'C'))
            if not alvo:
                o.erro = err
                return o
            o.alvo_tipo, o.alvo_merc, o.alvo_reino, o.alvo_local, o.alvo_destino = alvo
            return o
    # Mover
    mv = _mover(mapa, resto)
    if mv:
        o.acao, o.local, o.destino = 'M', mv[0], mv[1]
        return o
    # Criação (Fase 4): "U [M] Loc"; com "(Cancelar Passagem)" e sem o E, vale como estacionário
    r = _reg(mapa, resto)
    if r and o.cancelar_passagem:
        o.acao, o.local = 'E', r
        return o
    if r:
        o.acao, o.local = 'CRIAR', r
        return o
    o.erro = 'ordem fora do formato das regras (região ou ação não reconhecida)'
    return o


def ler_mensagem(texto, reino, mapa):
    """Divide o texto do e-mail em ordens (uma por linha ou separadas por ';')."""
    saida = []
    seq = 0
    for linha in re.split(r'[\n;]', texto):
        linha = linha.strip()
        if not linha or linha.startswith('#'):
            continue
        seq += 1
        o = interpretar(linha, reino, mapa, seq)
        if o:
            saida.append(o)
    return saida


def parece_ordem(linha, mapa):
    """Distingue ordem (mesmo errada) de conversa. Conversa não entra em relatório público."""
    s = _limpa(linha)
    if not s:
        return False
    toks = s.split(' ')
    cab = _sem_acento(toks[0])
    if cab == 'etn' or cab.startswith('transfer'):
        return True
    if toks[0] not in UNIDADES:          # só a letra maiúscula sozinha conta como tipo de unidade
        return False
    resto = toks[1:]
    if resto and resto[0].upper() == 'M':
        resto = resto[1:]
    if not resto:
        return False
    primeira = ' '.join(resto).split('-')[0].split(' ')
    return any(resolver_regiao(mapa, ' '.join(primeira[:n])) for n in range(1, min(5, len(primeira)) + 1))


def separar(texto, reino, mapa):
    """(ordens, linhas ignoradas). As ignoradas só aparecem na conferência particular do jogador."""
    ordens, ignoradas = [], []
    for o in ler_mensagem(texto, reino, mapa):
        if o.erro and not parece_ordem(o.texto, mapa):
            ignoradas.append(o.texto)
        else:
            ordens.append(o)
    return ordens, ignoradas
