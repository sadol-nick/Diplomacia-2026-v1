"""Leitura das tabelas do mapa e das regras."""
import csv
import json
import math
import os
import re
import unicodedata
from dataclasses import dataclass, field

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def _csv(*partes):
    with open(os.path.join(RAIZ, *partes), encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def num(x):
    """Número para ler em português: 3.5 -> '3,5'; 10.0 -> '10'."""
    return f'{x:g}'.replace('.', ',')


def conta(n, um, muitos):
    """conta(1, 'dia', 'dias') -> '1 dia'; conta(3, ...) -> '3 dias'."""
    return f'{num(n)} {um if n == 1 else muitos}'


def normalizar(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode()
    return ''.join(ch for ch in s.lower() if ch.isalnum())


@dataclass
class TipoUnidade:
    tipo: str
    nome: str
    forca: float
    custo_recrutamento: float
    custo_mercenario: float
    meio: str            # 'terra' ou 'mar'
    limitada_por_tn: str  # 'I', 'K' ou ''
    ordem_dispensa: int
    genero: str = 'f'     # 'm' ou 'f', só para os textos dos relatórios


@dataclass
class NivelCastelo:
    nivel: int
    titulo: str
    hierarquia: str
    castelo: str
    tn: float
    producao: float
    custo_elevacao: float
    defesa: dict


@dataclass
class Regras:
    unidades: dict
    niveis: list
    recrutamento: list
    p: dict

    def forca(self, tipo):
        return self.unidades[tipo].forca

    def bonus_castelo(self, tipo, nivel):
        return self.niveis[nivel].defesa[tipo] - self.unidades[tipo].forca

    def recrutamento_feudo(self, n_territorios):
        for faixa in self.recrutamento:
            if faixa['min'] <= n_territorios <= faixa['max']:
                return faixa['valor']
        raise ValueError(f'sem faixa de recrutamento para {n_territorios} territórios')

    def limite(self, letra, tn):
        c = self.p['limites_tn'][letra]
        return math.floor(tn / c['divisor']) + c['soma']


def _parametros(pasta):
    """regras/parametros.yaml. No simulador da página (celular) o mesmo conteúdo chega como parametros.json."""
    pj = os.path.join(RAIZ, pasta, 'parametros.json')
    if os.path.exists(pj):
        with open(pj, encoding='utf-8') as fh:
            return json.load(fh)
    import yaml
    with open(os.path.join(RAIZ, pasta, 'parametros.yaml'), encoding='utf-8') as fh:
        return yaml.safe_load(fh)


def carregar_regras(pasta='regras'):
    unidades = {}
    for r in _csv(pasta, 'unidades.csv'):
        unidades[r['tipo']] = TipoUnidade(r['tipo'], r['nome'], float(r['forca']), float(r['custo_recrutamento']),
                                          float(r['custo_mercenario_ano']), r['meio'], r['limitada_por_tn'],
                                          int(r['ordem_dispensa']), (r.get('genero') or 'f').strip())
    niveis = []
    for r in _csv(pasta, 'castelos.csv'):
        niveis.append(NivelCastelo(int(r['nivel']), r['titulo'], r['hierarquia'], r['castelo'], float(r['tn']),
                                   float(r['producao_por_territorio']), float(r['custo_elevacao']),
                                   {t: float(r['defesa_' + t]) for t in unidades}))
    niveis.sort(key=lambda n: n.nivel)
    rec = [{'min': int(r['territorios_min']), 'max': int(r['territorios_max']), 'valor': float(r['recrutamento'])}
           for r in _csv(pasta, 'recrutamento.csv')]
    return Regras(unidades, niveis, rec, _parametros(pasta))


@dataclass
class Feudo:
    sigla: str
    nome: str
    grupo: str
    reino_origem: str
    territorios: list
    castelo: str


@dataclass
class Mapa:
    pasta: str = 'mapa'                               # tabelas do motor
    fonte: str = 'mapa_fonte'                         # dados do desenho
    territorios: dict = field(default_factory=dict)   # codigo -> dict(feudo, numero, castelo, costeiro)
    mares: dict = field(default_factory=dict)         # sigla -> nome
    feudos: dict = field(default_factory=dict)        # sigla -> Feudo
    exercito: dict = field(default_factory=dict)      # origem -> set(destinos)
    nau: dict = field(default_factory=dict)           # origem -> set(destinos) (correntes já orientadas)
    reinos: dict = field(default_factory=dict)        # nome -> dict(cor, cor_clara)
    apelidos: dict = field(default_factory=dict)      # nome normalizado -> código da região
    apelidos_reino: dict = field(default_factory=dict)
    apelidos_feudo: dict = field(default_factory=dict)

    def eh_mar(self, r):
        return r in self.mares

    def eh_terra(self, r):
        return r in self.territorios

    def costeiro(self, r):
        return r in self.territorios and self.territorios[r]['costeiro']

    def feudo_de(self, r):
        return self.territorios[r]['feudo'] if r in self.territorios else None

    def eh_castelo(self, r):
        return r in self.territorios and self.territorios[r]['castelo']

    def pode_ir(self, meio, a, b):
        tab = self.exercito if meio == 'terra' else self.nau
        return b in tab.get(a, ())

    def regioes(self):
        return list(self.territorios) + list(self.mares)


def carregar_mapa(pasta='mapa'):
    """pasta: 'mapa' (6 e 5 jogadores) ou uma variante, como 'mapa_4j'; o desenho fica em mapa_fonte<sufixo>."""
    m = Mapa(pasta=pasta, fonte='mapa_fonte' + pasta[len('mapa'):])
    for r in _csv(pasta, 'territorios.csv'):
        m.territorios[r['codigo']] = {'feudo': r['feudo'], 'numero': int(r['numero']),
                                      'castelo': r['castelo'] == 'S', 'costeiro': r['costeiro'] == 'S'}
    for r in _csv(pasta, 'mares.csv'):
        m.mares[r['sigla']] = r['nome']
    for r in _csv(pasta, 'feudos.csv'):
        ts = sorted([c for c, t in m.territorios.items() if t['feudo'] == r['sigla']], key=lambda c: m.territorios[c]['numero'])
        m.feudos[r['sigla']] = Feudo(r['sigla'], r['nome'], r['grupo'], r['reino_origem'] or None, ts, r['castelo'])
    for r in _csv(pasta, 'adjacencias.csv'):
        if r['exercito'] == 'S':
            m.exercito.setdefault(r['origem'], set()).add(r['destino'])
        if r['nau'] == 'S':
            m.nau.setdefault(r['origem'], set()).add(r['destino'])
    for r in _csv(pasta, 'reinos.csv'):
        m.reinos[r['reino']] = {'cor': r['cor'], 'cor_clara': r['cor_clara']}
        m.apelidos_reino[normalizar(r['reino'])] = r['reino']
        for a in r['nomes_aceitos'].split(';'):
            if a.strip():
                m.apelidos_reino[normalizar(a)] = r['reino']
    m.apelidos_reino['neutro'] = None
    # nomes aceitos para regiões: sigla, nome completo do mar, "Nome do feudo" + número
    amb = set()

    def add(alias, cod):
        k = normalizar(alias)
        if k in m.apelidos and m.apelidos[k] != cod:
            amb.add(k)
        m.apelidos[k] = cod
    for c in m.territorios:
        add(c, c)
    for s, nome in m.mares.items():
        add(s, s)
        add(nome, s)
    for f in m.feudos.values():
        m.apelidos_feudo[normalizar(f.sigla)] = f.sigla
        m.apelidos_feudo[normalizar(f.nome)] = f.sigla
        for c in f.territorios:
            add(f.nome + str(m.territorios[c]['numero']), c)
    for k in amb:
        m.apelidos[k] = None   # ambíguo: anula a ordem
    return m


def resolver_regiao(mapa, texto):
    """Devolve o código da região, ou None se desconhecida/ambígua."""
    return mapa.apelidos.get(normalizar(texto))


def normalizar_frase(texto):
    """Minúsculas e sem acento, mantendo os espaços."""
    return ' '.join(p for p in (normalizar(x) for x in re.split(r'[^\w]+', texto)) if p)


def ler_json(p, padrao):
    if os.path.exists(p):
        with open(p, encoding='utf-8') as fh:
            return json.load(fh)
    return padrao


def gravar_json(p, dados, compacto=False):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as fh:
        json.dump(dados, fh, ensure_ascii=False, indent=None if compacto else 1)


def resolver_reino(mapa, texto):
    k = normalizar(texto)
    if k not in mapa.apelidos_reino:
        raise KeyError(texto)
    return mapa.apelidos_reino[k]
