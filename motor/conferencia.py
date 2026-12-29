"""Conferência das ordens de um Reino: como cada linha foi lida e se vale na posição atual.

É usada em dois lugares: na resposta que o programa manda por e-mail e no formulário de ordens da página,
que roda este mesmo código no celular do jogador. Assim os dois sempre dizem a mesma coisa.

Cada linha recebe uma situação:
  valida       vale na posição atual
  depende      está bem escrita, mas só tem efeito se outro Reino fizer a parte dele (comboio, movimento apoiado)
  sem efeito   está bem escrita, mas não combina com outra ordem do próprio Reino
  anulada      não vale; o motivo vem junto
"""
import re

from . import onu, turno
from .dados import normalizar
from .ordens import separar
from .resolver import Resolvedor

PRONTO = re.compile(r'^(estou\s+)?pronto[.!]*$', re.I)


def tem_pronto(texto):
    """O jogador aceita que a fase seja resolvida antes do prazo, se todos aceitarem."""
    return any(PRONTO.match(l.strip()) for l in re.split(r'[\n;]', texto))


def _nomes(reinos):
    rs = sorted(x or 'Neutro' for x in reinos)
    return rs[0] if len(rs) == 1 else ', '.join(rs[:-1]) + ' e ' + rs[-1]


def _rotulo(u):
    return f'{u.tipo}{" M" if u.merc else ""} {u.local}'


def fase2(mapa, regras, e, reino, texto):
    ords, ignoradas = separar(texto, reino, mapa)
    ignoradas = [x for x in ignoradas if not PRONTO.match(x)]
    rs = Resolvedor(mapa, regras, e, [o for o in ords if o.acao != 'TRANSF'])
    rs.validar()
    un = rs.un
    minhas = {o.local: o for o in ords if o.acao in ('E', 'M', 'S', 'C') and getattr(o, 'status', '') != 'anulada'}

    def frota_possivel(origem, destino):
        """Naus que podem formar o comboio: as minhas que receberam essa ordem e as dos outros Reinos."""
        livres = set()
        for u in e.unidades:
            if u.tipo != 'N' or not mapa.eh_mar(u.local):
                continue
            if u.reino == reino:
                c = next((o for o in ords if o.acao == 'C' and o.local == u.local), None)
                if not c or c.alvo_local != origem or c.alvo_destino != destino:
                    continue
            elif u.reino is None or u.reino in e.depostos:
                continue
            livres.add(u.local)
        if not rs._rota(origem, destino, livres):
            return None
        # quais Reinos são mesmo necessários: tira um de cada vez
        fora = {un[n].reino for n in livres if un[n].reino != reino}
        precisa = [r for r in fora if not rs._rota(origem, destino, {n for n in livres if un[n].reino != r})]
        return precisa or sorted(fora)

    linhas = []
    for o in ords:
        if o.acao == 'TRANSF':
            linhas.append({'ordem': o.texto, 'situacao': 'anulada', 'motivo': 'Transferência só vale na Fase 4 (Outono)'})
            continue
        st, mot = getattr(o, 'status', '') or 'valida', getattr(o, 'motivo', '') or o.erro
        u = un.get(o.local)
        if st == 'anulada' and o.acao == 'M' and u and u.reino == reino and u.tipo == o.tipo and u.tipo != 'N' \
                and 'comboio ordenado' in mot:
            quem = frota_possivel(o.local, o.destino)
            if quem:
                st, mot = 'depende', f'só acontece com o comboio de {_nomes(quem)}'
        elif st == 'sem efeito':
            alvo = un.get(o.alvo_local)
            if alvo is not None and alvo.reino is None and o.alvo_destino:
                st, mot = 'anulada', 'Unidade neutra não se move'
            elif alvo is not None and alvo.reino != reino:
                faz = f'mover para {o.alvo_destino}' if o.alvo_destino else 'ficar onde está'
                st, mot = 'depende', f'depende de {_nomes([alvo.reino])} {faz} com {_rotulo(alvo)}'
            elif o.acao == 'C' and 'não ligam' in mot:
                quem = frota_possivel(o.alvo_local, o.alvo_destino)
                if quem:
                    st, mot = 'depende', f'precisa também do comboio de {_nomes(quem)}'
        elif st != 'anulada':
            st, mot = 'valida', ''
        linhas.append({'ordem': o.texto, 'situacao': st, 'motivo': mot})
    sem = [_rotulo(u) for u in e.unidades if u.reino == reino and u.local not in minhas
           and not any(l['situacao'] == 'depende' and o.local == u.local for l, o in zip(linhas, ords))]
    return {'linhas': linhas, 'ignoradas': ignoradas, 'sem_ordem': sorted(sem), 'pronto': tem_pronto(texto)}


def fase3(mapa, regras, e, reino, texto, tesouro=None):
    """Fase 3 (e 4, no Outono): resolve uma cópia da posição só com as ordens deste Reino e conta o que aconteceria."""
    ords, ignoradas = separar(texto, reino, mapa)
    ignoradas = [x for x in ignoradas if not PRONTO.match(x)]
    c = e.copia()
    if tesouro is not None:
        c.tesouro[reino] = tesouro
    # o Tesouro alheio nunca entra na conta: a resposta não pode deixar escapar quanto outro Reino tem
    c.tesouro = {r: (v if r == reino else 0.0) for r, v in c.tesouro.items()}
    detalhes = {}
    novo, _, _ = turno.fase_retiradas_e_atualizacao(mapa, regras, c, {reino: texto}, detalhes=detalhes)
    linhas = []
    for txt, st, mot in detalhes.get(reino, []):
        linhas.append({'ordem': txt, 'situacao': 'valida' if st == 'executada' else 'anulada', 'motivo': mot})
    vistas = {l['ordem'] for l in linhas}
    for o in ords:                                   # ordens que a fase nem chega a ler
        if o.texto not in vistas:
            if onu.congelado(e, reino):
                mot = 'Reino congelado pela ONU: neste turno só valem as retiradas'
            elif e.estacao == 'Primavera':
                mot = 'na Primavera só há retiradas'
            else:
                mot = 'no último turno não há Fase 4'
            linhas.append({'ordem': o.texto, 'situacao': 'anulada', 'motivo': o.erro or mot})
    pend = [p for p in e.retiradas if p['reino'] == reino]
    sem = [f"{p['tipo']} {p['local']}" for p in pend
           if not any(o.local == p['local'] and o.acao in ('M', 'D') and not o.erro for o in ords)]
    return {'linhas': linhas, 'ignoradas': ignoradas, 'sem_ordem': sem, 'pronto': tem_pronto(texto),
            'tesouro_final': novo.tesouro.get(reino, 0)}


def conferir(mapa, regras, e, reino, texto, tesouro=None):
    if e.fase == 'ordens':
        return fase2(mapa, regras, e, reino, texto)
    return fase3(mapa, regras, e, reino, texto, tesouro)


# ------------------------------------------------------------------ quem falta e quem está pronto
def devem_mandar(mapa, e):
    """Reinos que têm alguma ordem a dar na fase atual."""
    ativos = [r for r in mapa.reinos if r not in e.eliminados and r not in e.depostos and r not in e.sem_jogador]
    pend = {p['reino'] for p in e.retiradas}
    if e.fase == 'ordens':
        return [r for r in ativos if not onu.congelado(e, r)]
    if e.estacao == 'Outono':
        return [r for r in ativos if not onu.congelado(e, r) or r in pend]
    return [r for r in ativos if r in pend]


def etiqueta(e):
    """Marca que o formulário põe no assunto, para uma mensagem atrasada não valer na fase seguinte."""
    return f"T{e.turno}-{'P' if e.estacao == 'Primavera' else 'O'}-F{2 if e.fase == 'ordens' else 3}"


def etiqueta_do_assunto(assunto):
    m = re.search(r'\bT(\d+)-([PO])-F([23])\b', assunto or '')
    return m.group(0) if m else None


def reino_valido(mapa, nome):
    return mapa.apelidos_reino.get(normalizar(nome))
