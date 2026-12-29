"""Estado da partida: unidades, donos dos Feudos, níveis dos Castelos, Tesouros."""
import copy
import csv
import json
import os
from dataclasses import dataclass, asdict, field
from typing import Optional

from .dados import RAIZ

ESTACOES = ('Primavera', 'Outono')


@dataclass
class Unidade:
    reino: Optional[str]          # None = neutra
    tipo: str
    local: str
    merc: bool = False
    passagem: bool = False

    @property
    def neutra(self):
        return self.reino is None

    def rotulo(self):
        r = self.reino or 'Neutro'
        return f'{self.tipo}{" M" if self.merc else ""} {self.local} ({r})'


@dataclass
class Estado:
    turno: int = 1
    estacao: str = 'Primavera'
    ano: int = 1187
    fase: str = 'ordens'          # ordens | retiradas | atualizacao | encerrada
    unidades: list = field(default_factory=list)
    donos: dict = field(default_factory=dict)       # feudo -> reino (None = neutro)
    niveis: dict = field(default_factory=dict)      # feudo -> nível do castelo (0, 1, 2)
    tesouro: dict = field(default_factory=dict)     # reino -> Coroas (sigiloso)
    tesouro_estimado: dict = field(default_factory=dict)  # público: Produção acumulada menos gastos visíveis
    pilhados: dict = field(default_factory=dict)    # território -> reino beneficiado (último fim de Fase 3)
    retiradas: list = field(default_factory=list)   # unidades desalojadas aguardando a Fase 3
    regioes_empate: list = field(default_factory=list)
    elevado_neste_turno: list = field(default_factory=list)
    depostos: list = field(default_factory=list)
    eliminados: list = field(default_factory=list)
    registro: list = field(default_factory=list)    # histórico resumido por turno
    aberta_em: str = ''           # quando a fase atual começou (ISO, com fuso)
    prazo: str = ''               # fim do prazo da fase atual (ISO, com fuso)
    lembrete_enviado: bool = False
    sem_jogador: list = field(default_factory=list)   # Reinos sem jogador nesta partida (viram neutros)
    mapa: str = 'mapa'                                 # pasta das tabelas do mapa desta partida
    turnos_total: int = 0                              # 0 = o valor das regras; a prorrogação muda isto
    onu: dict = field(default_factory=dict)            # reino -> caução pendente, pedidos negados, condenações, congelamento
    acoes_central: list = field(default_factory=list)  # ONU e Deposições, reaplicadas se a Central voltar uma fase
    transferencias: list = field(default_factory=list) # registro sigiloso, revelado no fim da partida

    # ---------------------------------------------------------------
    def unidade_em(self, local):
        for u in self.unidades:
            if u.local == local:
                return u
        return None

    def mapa_unidades(self):
        return {u.local: u for u in self.unidades}

    def reinos(self):
        return sorted(self.tesouro)

    def feudos_de(self, reino):
        return sorted(f for f, r in self.donos.items() if r == reino)

    def copia(self):
        return copy.deepcopy(self)

    # ---------------------------------------------------------------
    def para_dict(self):
        d = asdict(self)
        return d

    @staticmethod
    def de_dict(d):
        d = dict(d)
        d['unidades'] = [Unidade(**u) for u in d.get('unidades', [])]
        return Estado(**d)

    def salvar(self, caminho):
        os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
        with open(caminho, 'w', encoding='utf-8') as fh:
            json.dump(self.para_dict(), fh, ensure_ascii=False, indent=1)

    @staticmethod
    def abrir(caminho):
        with open(caminho, encoding='utf-8') as fh:
            return Estado.de_dict(json.load(fh))


def estado_inicial(mapa, regras, arquivo='partida/posicao_inicial.csv', sem_jogador=(), guarnicoes=None):
    """Posição inicial. sem_jogador: Reinos que viram neutros; guarnicoes: CSV (local,tipo) que troca guarnições neutras."""
    e = Estado()
    e.mapa = getattr(mapa, 'pasta', 'mapa')
    e.ano = regras.p['partida']['primeiro_ano']
    for f in mapa.feudos.values():
        e.donos[f.sigla] = f.reino_origem
        e.niveis[f.sigla] = 0
    for r in mapa.reinos:
        e.tesouro[r] = float(regras.p['partida']['tesouro_inicial'])
        e.tesouro_estimado[r] = float(regras.p['partida']['tesouro_inicial'])
    with open(os.path.join(RAIZ, arquivo), encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            reino = r['reino'].strip() or None
            if reino == 'Neutro':
                reino = None
            e.unidades.append(Unidade(reino, r['tipo'].strip(), r['local'].strip(), r.get('mercenario', 'N').strip() == 'S'))
    for r in sem_jogador:
        for f in mapa.feudos.values():
            if f.reino_origem == r:
                e.donos[f.sigla] = None
        for u in e.unidades:
            if u.reino == r:
                u.reino = None
        e.sem_jogador.append(r)
        e.eliminados.append(r)
    if guarnicoes:
        with open(os.path.join(RAIZ, guarnicoes), encoding='utf-8') as fh:
            for r in csv.DictReader(fh):
                loc = r['local'].strip()
                e.unidades = [u for u in e.unidades if u.local != loc]
                if r['tipo'].strip() != '-':                  # '-' deixa o território vazio
                    e.unidades.append(Unidade(None, r['tipo'].strip(), loc, False))
    return e
