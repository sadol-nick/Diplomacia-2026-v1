"""Fase 2: validação das ordens e resolução dos movimentos.

Algoritmo de resolução no estilo de L. B. Kruijswijk (usado nos adjudicadores
de Diplomacy testados pelo DATC), adaptado às regras do Diplomacia Idade Média:
- forças diferentes por tipo de unidade (tabela regras/unidades.csv);
- o Suporte soma a força da unidade que apoia;
- bônus de defesa dos Castelos (tabela regras/castelos.csv), que age como um
  Suporte que não pode ser quebrado, só para unidade que não recebeu ordem de mover;
- um Reino não desaloja nem apoia o desalojamento de unidade própria;
- unidades neutras só se defendem;
- movimento "de Passagem" não ataca região ocupada.
"""
from dataclasses import dataclass, field

from .dados import num

UNRES, GUESS, RES = 0, 1, 2


@dataclass
class Resultado:
    ordens: list                     # Ordem com .status/.motivo preenchidos
    movidos: dict                    # origem -> destino (movimentos executados)
    desalojados: dict                # local -> origem do atacante
    regioes_empate: list
    unidades_finais: dict            # local -> Unidade (desalojadas fora)
    retiradas: list                  # [(Unidade, local_original, origem_atacante)]
    log: list = field(default_factory=list)


def _status(o, st, motivo=''):
    o.status = st
    o.motivo = motivo


class Resolvedor:
    def __init__(self, mapa, regras, estado, ordens):
        self.m, self.r, self.e = mapa, regras, estado
        self.un = estado.mapa_unidades()
        self.todas = ordens
        self.ord = {}          # local -> Ordem válida da unidade ali
        self.log = []

    # ------------------------------------------------------------------ utilidades
    def meio(self, u):
        return self.r.unidades[u.tipo].meio

    def forca(self, u):
        return self.r.forca(u.tipo)

    def pode(self, u, a, b):
        return self.m.pode_ir(self.meio(u), a, b)

    # ------------------------------------------------------------------ validação
    def validar(self):
        exigir_reino = self.r.p['ordens']['exigir_reino_em_suporte_e_comboio_estrangeiro']
        exigir_m = self.r.p['ordens']['exigir_m_de_mercenario']
        for o in self.todas:
            o.status, o.motivo = '', ''
            if o.erro:
                _status(o, 'anulada', o.erro)
                continue
            if o.acao not in ('E', 'M', 'S', 'C'):
                _status(o, 'anulada', 'na Fase de Ordens só valem Estacionário, Mover, Suporte e Comboio')
                continue
            u = self.un.get(o.local)
            if not u:
                _status(o, 'anulada', f'não há unidade em {o.local}')
                continue
            if u.reino != o.reino:
                _status(o, 'anulada', f'a unidade em {o.local} não pertence a {o.reino}')
                continue
            if u.tipo != o.tipo:
                _status(o, 'anulada', f'a unidade em {o.local} é {u.tipo}, não {o.tipo}')
                continue
            if exigir_m and u.merc != o.merc:
                _status(o, 'anulada', 'indicação de Mercenário (M) não confere com a unidade')
                continue
            if o.local in self.ord:
                _status(o, 'anulada', f'mais de uma ordem para a unidade em {o.local}; vale a primeira')
                continue
            if o.acao == 'M':
                if o.destino == o.local:
                    _status(o, 'anulada', 'origem e destino iguais')
                    continue
                if self.meio(u) == 'mar':
                    if not self.pode(u, o.local, o.destino):
                        _status(o, 'anulada', f'Nau não alcança {o.destino} a partir de {o.local}'
                                + (' (corrente no sentido contrário?)' if self.m.eh_mar(o.destino) else ''))
                        continue
                else:
                    if self.m.eh_mar(o.destino):
                        _status(o, 'anulada', 'unidade terrestre não entra em região marítima')
                        continue
                    if not self.pode(u, o.local, o.destino) and not (self.m.costeiro(o.local) and self.m.costeiro(o.destino)):
                        _status(o, 'anulada', f'{o.destino} não faz fronteira com {o.local}')
                        continue
                if o.via_c is not None and self.meio(u) == 'mar':
                    _status(o, 'anulada', 'Nau não é comboiada')
                    continue
            if o.acao in ('S', 'C'):
                alvo = self.un.get(o.alvo_local)
                if not alvo:
                    _status(o, 'anulada', f'não há unidade em {o.alvo_local}')
                    continue
                if alvo.tipo != o.alvo_tipo:
                    _status(o, 'anulada', f'a unidade em {o.alvo_local} é {alvo.tipo}, não {o.alvo_tipo}')
                    continue
                if o.alvo_reino == '__proprio__':
                    if alvo.reino != o.reino and exigir_reino:
                        _status(o, 'anulada', f'a unidade em {o.alvo_local} é de {alvo.reino or "Neutro"}: o Reino precisa ser escrito na ordem')
                        continue
                elif o.alvo_reino != alvo.reino:
                    _status(o, 'anulada', f'a unidade em {o.alvo_local} não é de {o.alvo_reino or "Neutro"}')
                    continue
                if o.alvo_local == o.local:
                    _status(o, 'anulada', 'unidade não apoia a si mesma')
                    continue
            if o.acao == 'S':
                regiao = o.alvo_destino or o.alvo_local
                if regiao == o.local or not self.pode(u, o.local, regiao):
                    _status(o, 'anulada', f'{o.local} não alcançaria {regiao}; só se apoia uma ação onde a própria unidade poderia chegar')
                    continue
            if o.acao == 'C':
                if u.tipo != 'N' or not self.m.eh_mar(o.local):
                    _status(o, 'anulada', 'só Naus em região marítima (não costeira) oferecem comboio')
                    continue
                if self.r.unidades[o.alvo_tipo].meio != 'terra':
                    _status(o, 'anulada', 'Nau não comboia outra Nau')
                    continue
            self.ord[o.local] = o
        # Coerência entre ordens. Ordem anulada é como se não existisse: a unidade fica estacionária.
        # Por isso a sequência é: comboios que batem com o movimento, rotas de comboio, e só então os suportes.
        self.mov = {l: o for l, o in self.ord.items() if o.acao == 'M'}
        for l, o in list(self.ord.items()):
            if o.acao == 'C':
                alvo_o = self.mov.get(o.alvo_local)
                if not alvo_o or alvo_o.destino != o.alvo_destino:
                    _status(o, 'sem efeito', f'a unidade em {o.alvo_local} não recebeu ordem de mover para {o.alvo_destino}')
                    del self.ord[l]
        # comboios: rotas possíveis e escolha entre terra e comboio
        self.comboiado = {}
        for l, o in list(self.mov.items()):
            u = self.un[l]
            if self.meio(u) != 'terra':
                continue
            naus = [n for n, c in self.ord.items() if c.acao == 'C' and c.alvo_local == l and c.alvo_destino == o.destino]
            tem_rota = self._rota(l, o.destino, set(naus))
            por_terra = self.pode(u, l, o.destino)
            if not por_terra and not tem_rota:
                _status(o, 'anulada', f'{o.destino} não faz fronteira com {l} e não há comboio ordenado que ligue as duas regiões')
                del self.ord[l]
                del self.mov[l]
                continue
            if por_terra and tem_rota:
                propria = any(self.un[n].reino == u.reino for n in naus)
                usar = propria or (o.via_c is not None)
                self.comboiado[l] = usar
            else:
                self.comboiado[l] = not por_terra
            if self.comboiado[l]:
                o.nota = 'por comboio'
        # Naus que comboiam um movimento que não saiu ou que acabou por terra: comboio sem efeito
        for l, o in list(self.ord.items()):
            if o.acao == 'C' and not self.comboiado.get(o.alvo_local, False):
                _status(o, 'sem efeito', 'o movimento comboiado seguiu por terra' if o.alvo_local in self.mov
                        else 'as Naus ordenadas não ligam a origem ao destino')
                del self.ord[l]
        # suportes: o apoiado precisa estar fazendo exatamente o que foi apoiado
        for l, o in list(self.ord.items()):
            if o.acao != 'S':
                continue
            alvo_o = self.mov.get(o.alvo_local)
            if o.alvo_destino:
                if not alvo_o or alvo_o.destino != o.alvo_destino:
                    _status(o, 'sem efeito', f'a unidade em {o.alvo_local} não recebeu ordem válida de mover para {o.alvo_destino}')
                    del self.ord[l]
            elif alvo_o:
                _status(o, 'sem efeito', f'a unidade em {o.alvo_local} recebeu ordem de mover; o suporte para se manter não vale')
                del self.ord[l]
        self.mov = {l: o for l, o in self.ord.items() if o.acao == 'M'}
        self.sup = {l: o for l, o in self.ord.items() if o.acao == 'S'}
        self.cmb = {l: o for l, o in self.ord.items() if o.acao == 'C'}

    def _naus_do(self, l):
        o = self.mov[l]
        return [n for n, c in self.cmb.items() if c.alvo_local == l and c.alvo_destino == o.destino] if hasattr(self, 'cmb') else []

    def _rota(self, origem, destino, naus):
        """Existe cadeia de Naus (em mares) ligando origem a destino?"""
        if not self.m.costeiro(origem) or not self.m.costeiro(destino):
            return False
        ini = [n for n in naus if n in self.m.nau.get(origem, ())]
        vistos, fila = set(ini), list(ini)
        while fila:
            n = fila.pop()
            if destino in self.m.nau.get(n, ()):
                return True
            for v in self.m.nau.get(n, ()):
                if v in naus and v not in vistos:
                    vistos.add(v)
                    fila.append(v)
        return False

    # ------------------------------------------------------------------ resolução
    def resolver(self):
        self.validar()
        self.state, self.res, self.deps = {}, {}, []
        for l in self.mov:
            self.resolve(('mv', l))
        for l in self.sup:
            self.resolve(('sup', l))
        return self._montar()

    def resolve(self, d):
        st = self.state.get(d, UNRES)
        if st == RES:
            return self.res[d]
        if st == GUESS:
            if d not in self.deps:
                self.deps.append(d)
            return self.res[d]
        old = len(self.deps)
        self.res[d], self.state[d] = False, GUESS
        r1 = self.adjudicar(d)
        if len(self.deps) == old:
            if self.state[d] != RES:
                self.res[d], self.state[d] = r1, RES
            return r1
        if self.deps[old] != d:
            self.deps.append(d)
            self.res[d] = r1
            return r1
        for x in self.deps[old:]:
            self.state[x] = UNRES
        del self.deps[old:]
        self.res[d], self.state[d] = True, GUESS
        r2 = self.adjudicar(d)
        if r1 == r2:
            for x in self.deps[old:]:
                self.state[x] = UNRES
            del self.deps[old:]
            self.res[d], self.state[d] = r1, RES
            return r1
        self.regra_reserva(self.deps[old:] if len(self.deps) > old else [d])
        del self.deps[old:]
        return self.resolve(d)

    def regra_reserva(self, ciclo):
        caminhos = [x for x in ciclo if x[0] == 'path']
        if caminhos:
            # paradoxo de comboio (regra de Szykman): os comboios envolvidos falham
            alvo = caminhos
            for x in alvo:
                self.res[x], self.state[x] = False, RES
            self.log.append(f'paradoxo de comboio: comboios de {", ".join(x[1] for x in alvo)} falham')
            for x in ciclo:
                if self.state.get(x) != RES:
                    self.state[x] = UNRES
        else:
            # movimento circular: todos os movimentos do ciclo acontecem
            for x in ciclo:
                if x[0] == 'mv':
                    self.res[x], self.state[x] = True, RES
                else:
                    self.state[x] = UNRES

    def adjudicar(self, d):
        tipo, l = d
        if tipo == 'path':
            return self._rota_viva(l)
        if tipo == 'sup':
            return self._suporte_vale(l)
        return self._mover_vale(l)

    # ---- decisões
    def _desalojada_nau(self, n):
        # Naus que comboiam não se movem
        return any(self.resolve(('mv', a)) for a, o in self.mov.items() if o.destino == n)

    def _rota_viva(self, l, excluir=()):
        naus = [n for n in self._naus_do(l) if n not in excluir and not self._desalojada_nau(n)]
        return self._rota(l, self.mov[l].destino, set(naus))

    def _tem_caminho(self, l):
        if not self.comboiado.get(l):
            return True
        return self.resolve(('path', l))

    def _suporte_vale(self, s):
        o = self.sup[s]
        apoiador = self.un[s]
        alvo_regiao = o.alvo_destino or o.alvo_local
        for a, m in self.mov.items():
            if m.destino != s:
                continue
            atac = self.un[a]
            if atac.reino == apoiador.reino:
                continue            # não se quebra o próprio suporte
            if m.passagem:
                continue            # Passagem não é ataque: não entra em região ocupada nem quebra suporte
            if not self._tem_caminho(a):
                continue
            if a == alvo_regiao:
                # ataque vindo da região onde o suporte é dado: só quebra se desalojar
                if self.resolve(('mv', a)):
                    return False
                continue
            if self.comboiado.get(a):
                # ataque por comboio não quebra suporte contra Nau do próprio comboio,
                # a menos que exista rota alternativa que não dependa dessa Nau
                naus = self._naus_do(a)
                if alvo_regiao in naus:
                    if self._rota_viva(a, excluir=(alvo_regiao,)):
                        return False
                    continue
            return False
        return True

    def _apoios(self, l, excluir_reino='__nenhum__'):
        tot = 0.0
        for s, o in self.sup.items():
            if o.alvo_local == l and o.alvo_destino == (self.mov[l].destino if l in self.mov else ''):
                if self.un[s].reino == excluir_reino:
                    continue
                if self.resolve(('sup', s)):
                    tot += self.forca(self.un[s])
        return tot

    def _h2h(self, a):
        d = self.mov[a].destino
        return (d in self.mov and self.mov[d].destino == a and not self.comboiado.get(a) and not self.comboiado.get(d))

    def forca_mantem(self, l):
        u = self.un.get(l)
        if not u:
            return 0.0
        if l in self.mov:
            return 0.0 if self.resolve(('mv', l)) else self.forca(u)
        f = self.forca(u)
        if self.m.eh_castelo(l) and (not u.neutra or self.r.p['neutros']['recebem_bonus_castelo']):
            f += self.r.bonus_castelo(u.tipo, self.e.niveis[self.m.feudo_de(l)])
        for s, o in self.sup.items():
            if o.alvo_local == l and not o.alvo_destino and self.resolve(('sup', s)):
                f += self.forca(self.un[s])
        return f

    def forca_ataque(self, a):
        o = self.mov[a]
        u = self.un[a]
        if not self._tem_caminho(a):
            return 0.0
        d = o.destino
        ocup = self.un.get(d)
        saiu = ocup is not None and d in self.mov and not self._h2h(a) and self.resolve(('mv', d))
        if ocup is None or saiu:
            return self.forca(u) + self._apoios(a)
        if o.passagem:
            return 0.0
        if ocup.reino == u.reino:
            return 0.0
        return self.forca(u) + self._apoios(a, excluir_reino=ocup.reino)

    def forca_defesa(self, a):
        return self.forca(self.un[a]) + self._apoios(a)

    def forca_impede(self, a):
        if not self._tem_caminho(a):
            return 0.0
        if self._h2h(a) and self.resolve(('mv', self.mov[a].destino)):
            return 0.0
        return self.forca(self.un[a]) + self._apoios(a)

    def _mover_vale(self, a):
        o = self.mov[a]
        d = o.destino
        at = self.forca_ataque(a)
        if at <= 0:
            return False
        if self._h2h(a):
            if at <= self.forca_defesa(d):
                return False
        elif at <= self.forca_mantem(d):
            return False
        for b, ob in self.mov.items():
            if b != a and ob.destino == d and at <= self.forca_impede(b):
                return False
        return True

    # ------------------------------------------------------------------ saída
    def _montar(self):
        movidos = {a: o.destino for a, o in self.mov.items() if self.res.get(('mv', a))}
        desal = {}
        for a, d in movidos.items():
            if d in self.un and d not in movidos:
                desal[d] = a
        # regiões que ficaram vazias por empate
        empates = []
        destinos = {}
        for a, o in self.mov.items():
            destinos.setdefault(o.destino, []).append(a)
        ocupadas_fim = set(l for l in self.un if l not in movidos) | set(movidos.values())
        for d, quem in destinos.items():
            if d not in ocupadas_fim and not any(self.res.get(('mv', a)) for a in quem) and \
                    sum(1 for a in quem if self.forca_impede(a) > 0) >= 2:
                empates.append(d)
        # status das ordens
        for l, o in self.ord.items():
            u = self.un[l]
            if o.acao == 'M':
                if movidos.get(l):
                    nota = o.nota
                    if movidos[l] in desal:
                        d = movidos[l]
                        df = self.forca_defesa(d) if self._h2h(l) else self.forca_mantem(d)
                        nota = '; '.join(x for x in (nota, f'desaloja a unidade em {d}: {num(self.forca_ataque(l))} x {num(df)}') if x)
                    _status(o, 'executada', nota)
                else:
                    _status(o, 'impedida', self._motivo_mov(l))
            elif o.acao == 'S':
                if self.res.get(('sup', l)):
                    _status(o, 'executada', f'+{num(self.forca(u))} de força')
                else:
                    _status(o, 'impedida', 'suporte quebrado por ataque' + (' (unidade desalojada)' if l in desal else ''))
            elif o.acao == 'C':
                if l in desal:
                    _status(o, 'impedida', 'Nau desalojada: comboio quebrado')
                else:
                    _status(o, 'executada', '')
            else:
                _status(o, 'executada', '')
        # "(Cancelar Passagem)" vale mesmo quando o suporte ou comboio a que veio junto ficou sem efeito
        canceladas = {o.local for o in self.todas if o.cancelar_passagem and o.status == 'sem efeito'
                      and o.local in self.un and self.un[o.local].reino == o.reino}
        finais = {}
        retiradas = []
        for l, u in self.un.items():
            if l in desal:
                retiradas.append((u, l, desal[l]))
                continue
            nova = movidos.get(l, l)
            u2 = type(u)(u.reino, u.tipo, nova, u.merc, u.passagem)
            o = self.ord.get(l)
            if o and o.acao == 'M' and l in movidos:
                u2.passagem = bool(o.passagem)
            if (o and o.cancelar_passagem) or l in canceladas:
                u2.passagem = False
            finais[nova] = u2
        return Resultado(self.todas, movidos, desal, empates, finais, retiradas, self.log)

    def _motivo_mov(self, a):
        o = self.mov[a]
        d = o.destino
        if self.comboiado.get(a) and not self.res.get(('path', a), True):
            return 'comboio quebrado (Nau desalojada)'
        at = self.forca_ataque(a)
        ocup = self.un.get(d)
        if at == 0 and ocup is not None:
            if o.passagem:
                return f'{d} ocupada: movimento de Passagem não ataca'
            if ocup.reino == self.un[a].reino:
                return f'não é permitido desalojar unidade do próprio Reino em {d}'
        if self._h2h(a):
            df = self.forca_defesa(d)
            if at <= df:
                return f'troca direta com {d}: {num(at)} x {num(df)}'
        else:
            h = self.forca_mantem(d)
            if ocup is not None and at <= h:
                return f'defesa em {d} igual ou maior: {num(at)} x {num(h)}'
        rivais = [(b, self.forca_impede(b)) for b, ob in self.mov.items() if b != a and ob.destino == d]
        rivais = [(b, f) for b, f in rivais if at <= f]
        if rivais:
            return 'empate em ' + d + ': ' + ' x '.join([num(at)] + [num(f) for _, f in rivais])
        return 'impedido'


def resolver_movimentos(mapa, regras, estado, ordens):
    return Resolvedor(mapa, regras, estado, ordens).resolver()
