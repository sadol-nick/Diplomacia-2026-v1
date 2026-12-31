"""Rotina que o GitHub roda a cada hora.

  evento                      o que o GitHub chama: lê qual botão foi apertado e com quais campos
  enviar                      manda os e-mails que estão na fila (depois de a partida ter sido gravada)

  rodar                       confere e-mails novos, manda lembretes e resolve a fase vencida (ou antes do prazo,
                              se todos os Reinos marcaram PRONTO) e cuida dos casos da ONU (motor/casos_onu.py);
                              antes da partida, recebe inscrições e códigos
  sorteio                     sorteia os Reinos entre os inscritos e avisa cada um em particular
  voltar_fase VOLTAR [DATA]   desfaz a última fase resolvida (repetível); todos reenviam as ordens
  prorrogar N                 acrescenta N turnos à partida (decisão unânime dos jogadores)
  cadastrar REINO EMAIL       registra à mão o Gmail do Reino (alternativa ao código do sorteio)
  iniciar [DATA]              começa a partida; DATA é o primeiro prazo (sem ela, a duração padrão)
  adiar DIAS                  adia o prazo da fase atual
  prazo DATA                  marca o prazo da fase atual (antecipar só com 24 h de antecedência)
  duracoes TEXTO              muda as durações padrão, ex.: "Primavera 4 1; Outono 5 2"
  ritmo_normal                passa às durações padrão (a partida começa no ritmo rápido: 1 dia de ordens)
  ritmo_rapido                volta ao ritmo rápido
  depor REINO                 Deposição Real
  nova_partida APAGAR         arquiva a partida e começa o cadastro de uma nova
  chave                       gera uma CHAVE_ESTADO nova (para criar o segredo)

Segredos lidos do ambiente: CHAVE_ESTADO, GMAIL_ENDERECO, GMAIL_SENHA_APP; opcional: CENTRAL_EMAIL.
Os e-mails dos Reinos são cadastrados pelo código do sorteio e ficam no cofre criptografado.
Nada sigiloso é impresso: o registro do GitHub de um repositório público é visível para todos.

Nenhum e-mail sai durante a rotina: todos entram numa fila guardada no cofre. O GitHub grava a partida e só
depois chama "enviar". Assim, se o Gmail falhar, nada se perde: a fila é tentada de novo na hora seguinte, e
um sorteio ou uma fase nunca são refeitos porque um e-mail não saiu.
"""
import hashlib
import os
import re
import secrets
import sys
import traceback
from collections import namedtuple
from datetime import datetime, timedelta

from . import calendario, cofre, conferencia, correio, relatorio, saidas, site, turno
from . import onu
from .casos_onu import CasosONU
from .dados import (RAIZ, carregar_mapa, carregar_regras, conta, gravar_json as _gravar_json, ler_json as _ler_json, normalizar,
                    normalizar_frase, num, resolver_reino)
from .estado import Estado, estado_inicial
from .ordens import separar

ESTADO = os.path.join(RAIZ, 'partida', 'estado')
ATUAL = os.path.join(ESTADO, 'atual.json')
CONFERIDAS = os.path.join(ESTADO, 'conferidas.json')
JOGADORES = os.path.join(ESTADO, 'jogadores.json')
INSCRITOS = os.path.join(ESTADO, 'inscritos.json')
HIST = os.path.join(ESTADO, 'historico')          # estados antes de cada fase resolvida (botão voltar_fase)
SORTEIO = os.path.join(ESTADO, 'sorteio.json')
PRE = os.path.join(ESTADO, 'pre.json')
FILA = os.path.join(ESTADO, 'fila.json')          # e-mails escritos e ainda não enviados
GUARDAR_FASES = 8                                 # quantas fases o botão voltar_fase consegue desfazer
MAX_TENTATIVAS = 72                               # uma por hora; depois disso o e-mail é descartado
LETRAS_CODIGO = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
EMAIL_OK = re.compile(r'^[^@\s,;]+@[^@\s,;]+\.[a-z]{2,}$', re.I)
ASSUNTO = '[Diplomacia]'
MAX_ANEXOS = 18_000_000                           # o Gmail recusa mensagens de mais de 25 MB já codificadas
ANTECIPADA = 'Todos os Reinos marcaram PRONTO, e a fase foi resolvida antes do prazo.\n\n'


# ------------------------------------------------------------------ apoio
def carregar_jogadores():
    """{reino: [emails]} cadastrados pela Central. Devolve ({email: reino}, {reino: [emails]})."""
    por_reino = _ler_json(JOGADORES, {})
    por_email = {x: r for r, v in por_reino.items() for x in v}
    return por_email, por_reino


# o que vale para um Reino na fase: o texto da última mensagem com ordens e se ele está pronto
Valida = namedtuple('Valida', 'texto remetente recebida pronto')


_RITMO = {'normal': 'normal', 'rapido': 'rápido'}


def _empilhar(e, automatica=False):
    os.makedirs(HIST, exist_ok=True)
    pilha = sorted(os.listdir(HIST))
    n = int(pilha[-1][:-5]) + 1 if pilha else 1
    _gravar_json(os.path.join(HIST, f'{n:04d}.json'), {'automatica': automatica, 'estado': e.para_dict()}, compacto=True)
    for velho in pilha[:max(0, len(pilha) + 1 - GUARDAR_FASES)]:
        os.remove(os.path.join(HIST, velho))


def _limpar_saidas(e):
    """Apaga relatórios, mapas, extratos e ordens guardadas das fases desfeitas."""
    import shutil

    def fica(nome):
        m = re.match(r'T(\d+)_', nome)
        if not m:
            return True
        t = int(m.group(1))
        if t != e.turno:
            return t < e.turno
        return '_inicio' in nome or (e.fase == 'retiradas' and '_fase2' in nome)
    for pasta in (os.path.join(RAIZ, 'partida', 'relatorios'), os.path.join(RAIZ, 'partida', 'privado'),
                  os.path.join(site.DOCS, 'turnos')):
        if os.path.isdir(pasta):
            for nome in os.listdir(pasta):
                if not fica(nome):
                    os.remove(os.path.join(pasta, nome))
    pt = os.path.join(RAIZ, 'partida', 'turnos')
    if os.path.isdir(pt):
        for nome in os.listdir(pt):
            m = re.match(r'T(\d+)$', nome)
            if not m:
                continue
            t = int(m.group(1))
            if t > e.turno:
                shutil.rmtree(os.path.join(pt, nome))
            elif t == e.turno:
                for etapa in (('ordens', 'retiradas') if e.fase == 'ordens' else ('retiradas',)):
                    shutil.rmtree(os.path.join(pt, nome, etapa), ignore_errors=True)


def linha_do_sorteio(s):
    """A linha exata de onde sai a impressão digital do sorteio."""
    return '; '.join(f'{r} = {v["nome"]}, {mascarar(v["pessoal"])}' for r, v in sorted(s['reinos'].items())) + f'; sal {s["sal"]}'


def impressao_digital(linha):
    return hashlib.sha256(linha.encode('utf-8')).hexdigest()[:16]


def mascarar(email):
    """ana.silva@gmail.com -> an***@gmail.com, para revelar o sorteio sem espalhar o endereço de ninguém."""
    nome, _, dominio = email.partition('@')
    return f'{nome[:2]}***@{dominio}'


def _site_url():
    if os.environ.get('SITE_URL'):
        return os.environ['SITE_URL']
    repo = os.environ.get('GITHUB_REPOSITORY', '')
    if '/' in repo:
        dono, nome = repo.split('/', 1)
        return f'https://{dono.lower()}.github.io/{nome}/'
    return ''


def _salvar(e, sufixo):
    e.salvar(os.path.join(ESTADO, f'T{e.turno:02d}_{e.estacao}_{e.ano}_{sufixo}.json'))
    e.salvar(ATUAL)


def _rotulo(e):
    return f'Turno {e.turno} · {e.estacao} de {e.ano}'


class Rotina(CasosONU):
    def __init__(self):
        self.regras = carregar_regras()
        # a partida em andamento diz qual mapa usa (o de 4 jogadores é outro)
        self.mapa = carregar_mapa(Estado.abrir(ATUAL).mapa if os.path.exists(ATUAL) else 'mapa')
        self.correio = correio.do_ambiente()
        self.agora = calendario.agora(self.regras)
        self.por_email, self.por_reino = carregar_jogadores()
        self.site = _site_url()
        self.endereco = os.environ.get('GMAIL_ENDERECO', '').strip()
        self.central = [x.strip().lower() for x in os.environ.get('CENTRAL_EMAIL', '').split(',') if x.strip()]
        self.diario = []          # o que vai para o registro público do GitHub

    # -------------------------------------------------------------- e-mail
    salvar = staticmethod(_salvar)

    @staticmethod
    def sorteio_guardado():
        return _ler_json(SORTEIO, {})

    def _na_fila(self, para, assunto, texto, anexos=(), cco=(), responde=None, anexos_de=()):
        fila = _ler_json(FILA, [])
        fila.append({'para': list(para), 'cco': list(cco), 'assunto': f'{ASSUNTO} {assunto}', 'texto': texto,
                     'anexos': [os.path.relpath(a, RAIZ) for a in anexos], 'responde': responde,
                     **({'anexos_de': list(anexos_de)} if anexos_de else {})})
        _gravar_json(FILA, fila)

    def _todos(self):
        return sorted({x for v in self.por_reino.values() for x in v} | set(self.central))

    def publico(self, assunto, texto, anexos=(), anexos_de=()):
        if self._todos():
            self._na_fila([], assunto, texto + self.rodape(), anexos, cco=self._todos(), anexos_de=anexos_de)

    def particular(self, reino, assunto, texto, responde=None):
        if self.por_reino.get(reino):
            self._na_fila(self.por_reino[reino], assunto, texto + self.rodape(), responde=responde)

    def pessoal(self, email, assunto, texto, responde=None):
        self._na_fila([email], assunto, texto + self.rodape(), responde=responde)

    def rodape(self):
        L = ['', '', '—']
        if self.endereco:
            L.append(f'Ordens para: {self.endereco}')
        if self.site:
            L.append(f'Mapa, tabelas, formulário de ordens e simulador: {self.site}')
        return '\n'.join(L) if len(L) > 3 else ''

    # -------------------------------------------------------------- mensagens recebidas
    def ler(self, desde):
        """Mensagens de gente chegadas até agora. O que chegar durante a execução fica para a próxima hora."""
        return [m for m in self.correio.recebidas(desde)
                if m.recebida <= self.agora and not m.automatica and m.remetente != self.endereco.lower()]

    def _de_outra_fase(self, e, m):
        """O formulário põe a fase no assunto. Uma mensagem montada para outra fase não pode valer nesta."""
        t = conferencia.etiqueta_do_assunto(m.assunto)
        return bool(t) and t != conferencia.etiqueta(e) and not re.match(r'^\s*(re|res|enc|fwd?)\s*:', m.assunto, re.I)

    def triar(self, e, msgs, ate):
        """Classifica as mensagens da fase. Devolve ([(mensagem, reino, situação, o que valia antes dela)], {reino: Valida}).

        Vale a última mensagem com ordens recebida até o prazo. Uma mensagem sem nenhuma ordem não apaga a anterior;
        se ela só diz PRONTO, confirma a anterior."""
        vale, out = {}, []
        for m in msgs:
            r = self.por_email.get(m.remetente)
            antes = vale.get(r)
            if not r:
                sit = 'desconhecida'
            elif not m.autenticada:
                sit = 'falsa'
            elif m.recebida > ate:
                sit = 'atrasada'
            elif self._de_outra_fase(e, m):
                sit = 'outra fase'
            else:
                pronto = conferencia.tem_pronto(m.texto)
                if separar(m.texto, r, self.mapa)[0]:
                    sit, vale[r] = 'ordens', Valida(m.texto, m.remetente, m.recebida, pronto)
                elif pronto:
                    sit = 'pronto'
                    vale[r] = Valida(antes.texto if antes else '', m.remetente, m.recebida, True)
                else:
                    sit = 'vazia'
            out.append((m, r, sit, antes))
        return out, vale

    def conferir(self, e, triadas):
        feitas = set(_ler_json(CONFERIDAS, []))
        pessoais = {v['pessoal'] for v in _ler_json(SORTEIO, {}).get('reinos', {}).values()}
        novas = 0
        for m, r, sit, antes in triadas:
            if m.id in feitas:
                continue
            feitas.add(m.id)
            if sit == 'desconhecida':
                if m.remetente in pessoais and m.autenticada:
                    self.pessoal(m.remetente, 'Use o Gmail do Reino',
                                 'Esta mensagem veio do seu e-mail pessoal e não foi lida como ordem. Durante a partida, '
                                 'mande tudo do Gmail que você criou para o seu Reino.', responde=m.id)
                continue                      # os demais desconhecidos são ignorados sem resposta
            if sit == 'falsa':
                self.particular(r, 'Mensagem recusada',
                                'Chegou uma mensagem em seu nome que o Gmail não conseguiu autenticar. '
                                'Ela foi descartada. Se não foi você, avise a Central.')
                continue
            self.particular(r, f'Ordens recebidas · {_rotulo(e)}', self.texto_conferencia(e, r, m, sit, antes), responde=m.id)
            novas += 1
        if sorted(feitas) != _ler_json(CONFERIDAS, []):
            _gravar_json(CONFERIDAS, sorted(feitas))
        if novas:
            self.diario.append(conta(novas, 'conferência escrita', 'conferências escritas'))

    def _hora(self, quando):
        return f'{quando.astimezone(calendario.fuso(self.regras)):%d/%m às %H:%M}'

    def texto_conferencia(self, e, reino, m, sit='ordens', antes=None):
        fase = 'Fase 2' if e.fase == 'ordens' else 'Fases 3 e 4' if e.estacao == 'Outono' else 'Fase 3'
        da_fase = ('das ' if fase.startswith('Fases') else 'da ') + fase
        vigente = (f'Continua valendo a sua mensagem de {self._hora(antes.recebida)}.' if antes and antes.texto else
                   'Você ainda não tem ordens nesta fase.')
        if sit == 'atrasada':
            return (f'Sua mensagem chegou em {self._hora(m.recebida)}, depois do prazo {da_fase} do {_rotulo(e)} '
                    f'({calendario.por_extenso(datetime.fromisoformat(e.prazo))}), e não vale. {vigente}')
        if sit == 'outra fase':
            return (f'Sua mensagem foi montada no formulário para outra fase (o assunto diz '
                    f'{conferencia.etiqueta_do_assunto(m.assunto)}, e a fase atual é {conferencia.etiqueta(e)}), por isso não vale. '
                    f'{vigente} Abra o formulário de novo e monte as ordens para a posição atual.')
        if onu.congelado(e, reino) and e.fase == 'ordens':
            return (f'O Reino {reino} está congelado pela ONU no {_rotulo(e)}: suas ordens são ignoradas e todas as '
                    'unidades ficam estacionárias. Nas retiradas, você ainda pode mandar ordens.')
        L = [f'Mensagem de {self._hora(m.recebida)} · {reino} · {fase} do {_rotulo(e)}.',
             f'Prazo: {calendario.por_extenso(datetime.fromisoformat(e.prazo))}.', '']
        if sit == 'vazia':
            L.append(f'Nenhuma ordem reconhecida nesta mensagem. {vigente}')
            texto = ''
        elif sit == 'pronto':
            L.append('PRONTO registrado. ' + (vigente if antes and antes.texto else
                     'Atenção: você não mandou nenhuma ordem nesta fase, e suas unidades ficarão estacionárias.'))
            texto = ''
        else:
            texto = m.texto
            L.append('Esta mensagem substitui qualquer outra que você tenha mandado antes nesta fase. Suas ordens, na posição atual:')
            L.append('')
        c = conferencia.conferir(self.mapa, self.regras, e, reino, texto or m.texto)
        if texto:
            como = {'valida': 'lida e válida na posição atual', 'depende': 'lida; ', 'sem efeito': 'SEM EFEITO: ', 'anulada': 'ANULADA: '}
            for l in c['linhas']:
                L.append(f"  {l['ordem']}  ->  {como[l['situacao']]}{l['motivo'] if l['situacao'] != 'valida' else ''}")
            if c['sem_ordem']:
                L += ['', ('Unidades sem ordem nesta mensagem, que ficam estacionárias: ' if e.fase == 'ordens' else
                           'Unidades em retirada sem ordem, que serão dispensadas: ') + ', '.join(c['sem_ordem']) + '.']
            if e.fase != 'ordens' and e.estacao == 'Outono' and not onu.congelado(e, reino):
                L += ['', f"Tesouro previsto depois destas ordens: {num(c['tesouro_final'])} Coroas, sem contar Transferências que você receba."]
        if c['ignoradas']:
            L += ['', 'Linhas que não parecem ordens e foram ignoradas (não aparecem em nenhum relatório):']
            L += [f'  {x}' for x in c['ignoradas']]
        if c['pronto']:
            L += ['', 'Você está PRONTO: se todos os Reinos marcarem, a fase é resolvida sem esperar o prazo. '
                      'Para desistir, mande as ordens de novo sem a palavra PRONTO.']
        elif texto:
            L += ['', 'Se já terminou, mande uma linha com a palavra PRONTO. Quando todos os Reinos marcarem, a fase é resolvida '
                      'sem esperar o prazo.']
        return '\n'.join(L)

    # -------------------------------------------------------------- lembrete
    def lembrar(self, e, vale):
        cal = self.regras.p['calendario']
        h = float(cal.get('lembrete_horas_antes', 0) or 0)
        prazo = datetime.fromisoformat(e.prazo)
        if h and prazo - datetime.fromisoformat(e.aberta_em) <= timedelta(hours=40):
            h = min(h, float(cal.get('lembrete_horas_antes_fase_curta', h)))
        if not h or e.lembrete_enviado or not (prazo - timedelta(hours=h) <= self.agora < prazo):
            return
        if e.fase == 'ordens':
            sem = 'Sem ordens, todas as suas unidades ficam estacionárias.'
        elif e.estacao == 'Outono':
            sem = ('Sem ordens, as unidades em retirada são dispensadas e nada é criado, elevado ou transferido na Fase 4.')
        else:
            sem = 'Sem ordens, as unidades em retirada são dispensadas.'
        for r in conferencia.devem_mandar(self.mapa, e):
            if r not in vale:
                self.particular(r, f'Lembrete · prazo {calendario.por_extenso(prazo)}',
                                f'Ainda não chegaram as ordens de {r} para o {_rotulo(e)}. {sem}')
        e.lembrete_enviado = True
        _salvar(e, 'atual')
        self.diario.append('lembretes escritos')

    # -------------------------------------------------------------- resolução
    def guardar_textos(self, e, etapa, vale):
        pasta = os.path.join(RAIZ, 'partida', 'turnos', f'T{e.turno:02d}', etapa)
        os.makedirs(pasta, exist_ok=True)
        textos = {}
        for r, v in vale.items():
            if not v.texto:
                continue                      # só disse PRONTO: fica como quem não mandou ordens
            textos[r] = v.texto
            with open(os.path.join(pasta, f'{normalizar(r)}.txt'), 'w', encoding='utf-8') as fh:
                fh.write(f'# {v.remetente} · {v.recebida.isoformat()}\n{v.texto}\n')
        return textos

    def fase2(self, e, vale, antecipada=False):
        _empilhar(e)
        textos = self.guardar_textos(e, 'ordens', vale)
        base = min(datetime.fromisoformat(e.prazo), self.agora)
        novo, rel = turno.fase_ordens(self.mapa, self.regras, e, textos)
        arq = relatorio.escrever(rel, None, novo, self.mapa, self.regras, 'fase2')
        novo.aberta_em, novo.lembrete_enviado = self.agora.isoformat(), False
        direto = (novo.estacao == 'Primavera' and not novo.retiradas
                  and self.regras.p['calendario'].get('primavera_sem_retiradas_segue_direto', True))
        novo.prazo = (base if direto else
                      calendario.proximo_prazo(self.regras, 'retiradas', novo.estacao, base)).isoformat()
        _salvar(novo, 'apos_ordens')
        self.diario.append(f'{_rotulo(e)}: Fase 2 resolvida ({len(textos)} Reinos com ordens)')
        if direto:
            return self.fase3(novo, {}, rel2=rel, antecipada=antecipada)
        jpg = saidas.mapa_fase2(self.mapa, self.regras, novo, rel, arq)
        with open(arq + '.md', encoding='utf-8') as fh:
            md = relatorio.texto_simples(fh.read())
        quem = sorted({p['reino'] for p in novo.retiradas})
        instr = (ANTECIPADA if antecipada else '') + (
            'Prazo das retiradas' + (' e das ordens da Fase 4' if novo.estacao == 'Outono' else '')
            + f': {calendario.por_extenso(datetime.fromisoformat(novo.prazo))}.')
        if quem:
            instr += ' Devem mandar retiradas: ' + ', '.join(quem) + '.'
        self.publico(f'{_rotulo(e)} · resultado dos movimentos', instr + '\n\n' + md,
                     [site.reduzir(jpg, arq + '_mapa_email.jpg', 1600)])
        return novo

    def fase3(self, e, vale, rel2=None, antecipada=False):
        if e.turno >= (e.turnos_total or self.regras.p['partida']['turnos']):
            self.encerrar_onu(e)
        _empilhar(e, automatica=rel2 is not None)       # Primavera sem retiradas: fase que ninguém jogou
        textos = self.guardar_textos(e, 'retiradas', vale)
        base = min(datetime.fromisoformat(e.prazo), self.agora)
        novo, rel, priv = turno.fase_retiradas_e_atualizacao(self.mapa, self.regras, e, textos)
        arq = relatorio.escrever(rel, priv, novo, self.mapa, self.regras, 'fase3')
        novo.aberta_em, novo.lembrete_enviado = self.agora.isoformat(), False
        if novo.fase != 'encerrada':
            novo.prazo = calendario.proximo_prazo(self.regras, 'ordens', novo.estacao, base).isoformat()
        _salvar(novo, 'inicio')
        arqs = saidas.fechar_turno(self.mapa, self.regras, novo, rel, arq)
        self.diario.append(f'{_rotulo(e)}: turno encerrado')
        ultimo = novo.turnos_total or self.regras.p['partida']['turnos']
        if novo.fase == 'ordens' and novo.turno < ultimo and calendario.hora_de_perguntar(self.regras, novo.turno, novo.estacao):
            self.perguntar_ritmo(novo)
        if novo.fase == 'encerrada':
            rev = rel.get('revelacao', {})
            txt = ('A partida terminou.\n\nClassificação final:\n'
                   + '\n'.join(f"  {str(d['posicao']) + 'º' if d['posicao'] else 'fora da disputa'}  {r}: {num(d['pv'])} Pontos de Vitória"
                               for r, d in rel['placar'].items())
                   + '\n\nO relatório em anexo traz a conta completa.\n\nTesouros reais no fim da partida:\n'
                   + '\n'.join(f'  {r}: {num(v)} Coroas' for r, v in rev.get('tesouros', {}).items())
                   + '\n\nTransferências feitas durante a partida:\n'
                   + ('\n'.join(f"  Turno {t['turno']}: {t['de']} para {t['para']}, {num(t['valor'])} Coroas"
                                for t in rev.get('transferencias', [])) or '  nenhuma')
                   + self.revelar_sorteio())
        else:
            txt = ((ANTECIPADA if antecipada else '')
                   + f'Relatório do {_rotulo(e)} em anexo. Próximo turno: {_rotulo(novo)}. '
                   f'Prazo das ordens: {calendario.por_extenso(datetime.fromisoformat(novo.prazo))}.')
        self.publico(f'{_rotulo(e)} · relatório do turno', txt, [arqs['pdf']])
        for r in self.mapa.reinos:
            if r in novo.eliminados or r in novo.depostos:
                continue
            linhas = list(priv.get(r, []))
            if not any(x.startswith('Tesouro atual') for x in linhas):
                linhas.append(f'Tesouro atual: {num(novo.tesouro.get(r, 0))} Coroas')
            self.particular(r, f'Extrato sigiloso de {r} · {_rotulo(e)}',
                            'Só você recebe esta mensagem.\n\n' + '\n'.join(linhas))
        return novo

    # -------------------------------------------------------------- entrada
    def diretorio(self):
        if not self.por_reino:
            return ''
        return 'E-mails dos Reinos nesta partida:\n' + '\n'.join(
            f'  {r}: {", ".join(v)}' for r, v in sorted(self.por_reino.items())) + '\n'

    def iniciar(self, data=''):
        if os.path.exists(ATUAL):
            raise SystemExit('já existe uma partida em andamento; para outra, use nova_partida')
        if not self.por_reino:
            raise SystemExit('nenhum Reino cadastrado: faça o sorteio (ou use cadastrar) antes de iniciar')
        sorteio = _ler_json(SORTEIO, {})
        faltam = [r for r, v in sorteio.get('reinos', {}).items() if not v.get('cadastrado')]
        if faltam:
            raise SystemExit(conta(len(faltam), 'Reino sorteado', 'Reinos sorteados') + ' ainda sem e-mail cadastrado')
        n = len(self.por_reino)
        cfg = self.regras.p.get('jogadores', {}).get(f'com_{n}', {})
        self.mapa = carregar_mapa(sorteio.get('mapa') or cfg.get('mapa') or 'mapa')
        sem = sorted(r for r in self.mapa.reinos if r not in self.por_reino)
        if sem and sorted(cfg.get('sem_jogador', [])) != sem:
            raise SystemExit('Reinos sem e-mail cadastrado: ' + ', '.join(sem))
        e = estado_inicial(self.mapa, self.regras, arquivo=cfg.get('posicao', 'partida/posicao_inicial.csv'),
                           sem_jogador=sem, guarnicoes=cfg.get('guarnicoes'))
        e.aberta_em = self.agora.isoformat()
        if data.strip():
            primeiro = calendario.ler_data(self.regras, data)
            motivo = calendario.validar_novo_prazo(self.regras, None, primeiro, self.agora)
            if motivo:
                raise SystemExit(motivo)
        else:
            primeiro = calendario.proximo_prazo(self.regras, 'ordens', e.estacao, self.agora)
        e.prazo = primeiro.isoformat()
        _salvar(e, 'inicio')
        from . import desenho
        pasta = os.path.join(RAIZ, 'partida', 'relatorios')
        os.makedirs(pasta, exist_ok=True)
        jpg = os.path.join(pasta, f'T01_{e.estacao}_{e.ano}_inicio_mapa.jpg')
        desenho.desenhar(self.mapa, self.regras, e, jpg, f'{_rotulo(e)} · posição inicial')
        self.publico('A partida começou',
                     f'Começa o {_rotulo(e)}. Prazo das ordens: {calendario.por_extenso(primeiro)}.\n'
                     'Monte as ordens no formulário da página e mande do Gmail do seu Reino, ou escreva direto no e-mail, uma por '
                     'linha, no formato das regras. Você recebe uma conferência de volta em até uma hora, e vale a última '
                     'mensagem com ordens recebida até o prazo.\n\n'
                     + self.diretorio()
                     + (f'\nSem jogador nesta partida, tratado como neutro: {", ".join(sem)}.\n' if sem else '')
                     + '\nDurações das fases: ' + calendario.resumo_duracoes(self.regras) + '.' + calendario.nota_ritmo(self.regras),
                     [site.reduzir(jpg, jpg[:-4] + '_email.jpg', 1600)])
        self.diario.append('partida iniciada')
        return e

    def cadastrar(self, reino_txt, emails_txt):
        reino = resolver_reino(self.mapa, reino_txt)
        emails = [x.strip().lower() for x in re.split(r'[\s,;]+', emails_txt) if x.strip()]
        # o registro do GitHub é público: os endereços não são repetidos nas mensagens de erro
        if not emails or not all(EMAIL_OK.match(x) for x in emails):
            raise SystemExit('e-mail inválido no campo do cadastro')
        dono = sorted({r for x, r in self.por_email.items() if x in emails and r != reino})
        if dono:
            raise SystemExit('e-mail já cadastrado para outro Reino: ' + ', '.join(dono))
        anteriores = self.por_reino.get(reino, [])
        self.por_reino[reino] = emails
        self.por_email = {x: r for r, v in self.por_reino.items() for x in v}
        self._gravar_jogadores()
        sorteio = _ler_json(SORTEIO, {})
        if reino in sorteio.get('reinos', {}):
            sorteio['reinos'][reino]['cadastrado'] = True
            _gravar_json(SORTEIO, sorteio)
        self.particular(reino, f'Cadastro do Reino {reino}',
                        f'Este endereço foi cadastrado como e-mail do Reino {reino} na partida de Diplomacia. '
                        'É dele que você deve mandar ordens e por ele que recebe conferências, relatórios e o '
                        'extrato sigiloso do seu Tesouro. Se você não pediu este cadastro, avise a Central.')
        if os.path.exists(ATUAL) and anteriores != emails:
            self.publico(f'Novo e-mail do Reino {reino}', self.diretorio())
        self.diario.append(f'Reino cadastrado: {reino}')

    def _gravar_jogadores(self):
        _gravar_json(JOGADORES, self.por_reino)

    def _avisar_central(self, assunto, texto):
        if self.central:
            self._na_fila(self.central, assunto, texto + self.rodape())

    @staticmethod
    def _pedido(m):
        """'inscrição', 'cancelar' ou None. Vale o assunto ou a primeira linha, para não confundir com conversa."""
        linhas = [m.assunto] + [l for l in m.texto.split('\n') if l.strip()][:1]
        if ASSUNTO.lower() in m.assunto.lower():
            linhas = linhas[1:]                  # resposta a uma mensagem do programa: só o corpo conta
        frases = [normalizar_frase(re.sub(r'^(\s*(re|res|enc|fwd?)\s*:)+', '', l, flags=re.I)) for l in linhas]
        if any(re.match(r'^(cancelar|cancela|cancele|desistir)\b.*\binscri', f) for f in frases):
            return 'cancelar'
        if any(len(f) <= 70 and re.match(r'^(diplomacia\s+)?(quero\s+(me\s+|fazer\s+(a\s+)?)?|minha\s+|pedido\s+de\s+)?'
                                         r'(inscricao|inscricoes|inscrever)\b', f) for f in frases):
            return 'inscrição'
        return None

    def pre_partida(self):
        """Antes da partida: inscrições (assunto INSCRIÇÃO, do e-mail pessoal) e, depois do sorteio, os códigos."""
        pre = _ler_json(PRE, {})
        desde = datetime.fromisoformat(pre['desde']) if pre.get('desde') else self.agora - timedelta(days=60)
        feitas = set(_ler_json(CONFERIDAS, []))
        insc = _ler_json(INSCRITOS, {})
        sorteio = _ler_json(SORTEIO, {})
        pend = {v['codigo'].lower(): r for r, v in sorteio.get('reinos', {}).items() if not v.get('cadastrado')}
        mudou_insc = novos = 0
        for m in self.ler(desde):
            if m.id in feitas:
                continue
            feitas.add(m.id)
            if not m.autenticada:
                continue
            pedido = self._pedido(m)
            if not sorteio:
                if pedido == 'inscrição':
                    if m.remetente not in insc:
                        insc[m.remetente] = {'quando': m.recebida.isoformat(), 'nome': m.nome}
                        mudou_insc += 1
                    self.pessoal(m.remetente, 'Inscrição recebida',
                                 'Sua inscrição na próxima partida de Diplomacia foi recebida. Quando todos estiverem '
                                 'inscritos, a Central faz o sorteio pelo programa, e você recebe aqui, só você, o seu '
                                 'Reino e um código.\n\nPara desistir antes do sorteio, responda com CANCELAR INSCRIÇÃO na '
                                 'primeira linha.', responde=m.id)
                elif pedido == 'cancelar' and m.remetente in insc:
                    del insc[m.remetente]
                    mudou_insc += 1
                    self.pessoal(m.remetente, 'Inscrição cancelada', 'Sua inscrição foi cancelada. Para voltar, mande '
                                 'INSCRIÇÃO de novo antes do sorteio.', responde=m.id)
                continue
            palavras = re.findall(r'[a-z0-9]+', normalizar_frase(m.assunto + ' ' + m.texto))
            achou = [c for c in pend if c in palavras]
            if achou:
                reino = pend[achou[0]]
                if m.remetente in insc:
                    self.pessoal(m.remetente, 'Use o Gmail do Reino',
                                 'O código precisa ser enviado do Gmail novo que você criou para o Reino, e não do seu '
                                 'e-mail pessoal, para preservar o anonimato. Crie a conta e mande o código de lá.', responde=m.id)
                    continue
                if m.remetente in self.por_email:
                    self.pessoal(m.remetente, 'Endereço já cadastrado',
                                 'Este endereço já está cadastrado para outro Reino. Crie um Gmail novo para este Reino.',
                                 responde=m.id)
                    continue
                self.por_reino[reino] = [m.remetente]
                self.por_email = {x: r for r, v in self.por_reino.items() for x in v}
                sorteio['reinos'][reino]['cadastrado'] = True
                del pend[achou[0]]
                self._gravar_jogadores()
                self.particular(reino, f'Cadastro do Reino {reino}',
                                f'Este endereço foi cadastrado como o e-mail do Reino {reino}. É dele que você manda ordens '
                                'e por ele que recebe conferências, relatórios e o extrato sigiloso do seu Tesouro. '
                                'Use-o também para negociar com os outros Reinos, sem revelar quem você é.', responde=m.id)
                novos += 1
            elif pedido == 'inscrição' and m.remetente not in insc:
                self.pessoal(m.remetente, 'Inscrições encerradas',
                             'O sorteio desta partida já foi feito, e as inscrições estão encerradas.', responde=m.id)
        if sorted(feitas) != _ler_json(CONFERIDAS, []):
            _gravar_json(CONFERIDAS, sorted(feitas))
        if mudou_insc:
            _gravar_json(INSCRITOS, insc)
        if novos:
            _gravar_json(SORTEIO, sorteio)
        if mudou_insc:
            self._avisar_central(f'Inscrições: {len(insc)}',
                                 f'Inscritos até agora ({len(insc)}):\n' + '\n'.join(
                                     f'  {v.get("nome") or "sem nome"} · {mascarar(x)}' for x, v in insc.items())
                                 + '\n\nSe aparecer alguém de fora do grupo, avise os jogadores antes de sortear: o botão '
                                 'nova_partida zera as inscrições. Com 4, 5 ou 6 inscritos, o botão sorteio pode ser apertado.')
            self.diario.append(f'inscrições: {len(insc)}')
        if novos:
            self.diario.append(conta(novos, 'Reino cadastrado', 'Reinos cadastrados'))
            if not pend:
                self._avisar_central('Todos os Reinos cadastrados',
                                     'Todos os Reinos sorteados já têm o seu Gmail cadastrado. A partida pode começar: '
                                     'use o botão iniciar, com a data do primeiro prazo se quiser.')

    def sortear(self):
        if os.path.exists(ATUAL):
            raise SystemExit('a partida já começou')
        if _ler_json(SORTEIO, {}):
            raise SystemExit('o sorteio desta partida já foi feito; para refazer, use nova_partida')
        insc = _ler_json(INSCRITOS, {})
        cfg = self.regras.p.get('jogadores', {})
        n = len(insc)
        if not (cfg.get('minimo', 6) <= n <= cfg.get('maximo', 6)):
            raise SystemExit(f'{conta(n, "inscrito", "inscritos")}; o sorteio precisa de {cfg.get("minimo")} a {cfg.get("maximo")}')
        variante = cfg.get(f'com_{n}', {})
        pasta_mapa = variante.get('mapa', 'mapa')            # 4 jogadores: mapa reduzido, com outros Reinos
        reinos = sorted(carregar_mapa(pasta_mapa).reinos)
        sem = sorted(variante.get('sem_jogador', []))
        reinos = [r for r in reinos if r not in sem]
        if len(reinos) != n:
            raise SystemExit(f'a configuração para {n} jogadores tem {len(reinos)} Reinos')
        rng = secrets.SystemRandom()
        pessoas = sorted(insc)
        rng.shuffle(pessoas)
        codigos = set()
        while len(codigos) < len(reinos):
            codigos.add(''.join(rng.choice(LETRAS_CODIGO) for _ in range(6)))
        codigos = sorted(codigos)
        rng.shuffle(codigos)
        sorteio = {'feito_em': self.agora.isoformat(), 'sem_jogador': sem, 'mapa': pasta_mapa, 'sal': secrets.token_hex(16),
                   'reinos': {r: {'pessoal': p, 'nome': insc[p].get('nome') or 'sem nome', 'codigo': c, 'cadastrado': False}
                              for r, p, c in zip(reinos, pessoas, codigos)}}
        sorteio['impressao'] = impressao = impressao_digital(linha_do_sorteio(sorteio))
        _gravar_json(SORTEIO, sorteio)
        for r, v in sorteio['reinos'].items():
            self.pessoal(v['pessoal'], 'Seu Reino',
                         f'Você foi sorteado para o Reino {r}. Não conte a ninguém.\n\n'
                         f'1. Crie uma conta nova no Gmail para o seu Reino, com um nome que faça sentido '
                         f'(por exemplo, {normalizar(r)}.diplo{self.agora.year}@gmail.com).\n'
                         f'2. Dessa conta nova, mande para {self.endereco or "o e-mail do jogo"} uma mensagem com o código '
                         f'{v["codigo"]}.\n\nO programa cadastra o endereço e responde para ele confirmando. Daí em '
                         'diante, use só o Gmail do Reino no jogo.')
        self._na_fila([], 'Sorteio dos Reinos',
                      f'O sorteio foi feito entre {n} inscritos. Cada um recebeu, em particular, o seu Reino e um código.\n'
                      + (f'Reino sem jogador nesta partida, tratado como neutro: {", ".join(sem)}.\n' if sem else '')
                      + (f'Com {n} jogadores a partida usa o mapa reduzido, com os Reinos {", ".join(reinos)}.\n'
                         if pasta_mapa != 'mapa' else '')
                      + f'Impressão digital do sorteio: {impressao}. Ao fim da partida o sorteio completo é revelado, '
                      'e qualquer um pode conferir que ele não foi alterado.' + self.rodape(),
                      cco=sorted(set(insc) | set(self.central)))
        self.diario.append('sorteio feito')

    def revelar_sorteio(self):
        s = _ler_json(SORTEIO, {})
        if not s:
            return ''
        return ('\n\nQuem era quem:\n' + '\n'.join(f'  {r}: {v["nome"]} ({mascarar(v["pessoal"])})'
                                                  for r, v in sorted(s['reinos'].items()))
                + f'\n\nImpressão digital anunciada no sorteio: {s["impressao"]}\nPara conferir que o sorteio não foi alterado, '
                'copie a linha abaixo inteira para qualquer calculadora de SHA-256: os 16 primeiros caracteres do resultado têm '
                f'de ser iguais à impressão digital.\n\n{linha_do_sorteio(s)}')

    def _novo_prazo(self, e, novo, motivo_txt):
        atual = datetime.fromisoformat(e.prazo)
        if e.fase == 'encerrada':
            raise SystemExit('a partida já terminou')
        if self.agora >= atual:
            raise SystemExit('o prazo desta fase já venceu; ela será resolvida na próxima execução, com o que chegou até o prazo')
        motivo = calendario.validar_novo_prazo(self.regras, atual, novo, self.agora)
        if motivo:
            raise SystemExit(motivo)
        e.prazo, e.lembrete_enviado = novo.isoformat(), False
        _salvar(e, 'prazo')
        fase = 'das ordens (Fase 2)' if e.fase == 'ordens' else ('das retiradas e da Fase 4' if e.estacao == 'Outono' else 'das retiradas')
        self.publico(f'Novo prazo · {_rotulo(e)}',
                     f'{motivo_txt} O prazo {fase} do {_rotulo(e)} passa a ser {calendario.por_extenso(novo)} '
                     f'(antes: {calendario.por_extenso(atual)}).')
        self.diario.append(f'prazo alterado para {novo.isoformat()}')

    def adiar(self, dias):
        e = Estado.abrir(ATUAL)
        dias = int(str(dias).strip() or 0)
        if dias < 1:
            raise SystemExit('informe quantos dias adiar')
        self._novo_prazo(e, datetime.fromisoformat(e.prazo) + timedelta(days=dias), f'A Central adiou o prazo em {conta(dias, "dia", "dias")}.')

    def marcar_prazo(self, data):
        e = Estado.abrir(ATUAL)
        self._novo_prazo(e, calendario.ler_data(self.regras, data), 'A Central marcou um novo prazo.')

    def mudar_duracoes(self, texto):
        novas = calendario.ler_duracoes(texto)
        calendario.gravar_duracoes(novas)
        if self.por_reino:
            self.publico('Novas durações das fases',
                         'A Central mudou as durações padrão. Valem a partir da próxima fase; o prazo atual não muda.\n'
                         + calendario.resumo_duracoes(self.regras) + '.')
        self.diario.append('durações alteradas')

    def mudar_ritmo(self, novo):
        if calendario.ritmo(self.regras) == novo:
            self.diario.append(f'o ritmo já é o {_RITMO[novo]}; nada mudou')
            return
        calendario.gravar_duracoes(novo_ritmo=novo)
        if self.por_reino:
            self.publico(f'Ritmo {_RITMO[novo]} dos prazos',
                         f'A Central passou a partida para o ritmo {_RITMO[novo]}. Vale a partir da próxima fase; o prazo atual não muda.\n'
                         + calendario.resumo_duracoes(self.regras) + '.')
        self.diario.append(f'ritmo {_RITMO[novo]}')

    def perguntar_ritmo(self, e):
        self._avisar_central(f'Aumentar os prazos a partir do Ano {e.turno // 2 + 1}?',
                             f'Começou o {_rotulo(e)}, o último turno do Ano {e.turno // 2} da partida, ainda no ritmo rápido.\n\n'
                             f'Hoje: {calendario.resumo_duracoes(self.regras)}.\n'
                             f'No ritmo normal: {calendario.resumo_duracoes(self.regras, "normal")}.\n\n'
                             'Para passar ao ritmo normal, aperte o botão ritmo_normal (GitHub, Actions, turno, Run workflow) antes de este '
                             'turno terminar. Para outras durações, use o botão duracoes. Todos os Reinos são avisados da mudança.\n\n'
                             'Para continuar no ritmo rápido, não faça nada: eu pergunto de novo no ano que vem.')
        self.diario.append('pergunta sobre o ritmo enviada à Central')

    # -------------------------------------------------------------- correções
    def voltar_fase(self, confirmacao, data=''):
        if confirmacao.strip().upper() != 'VOLTAR':
            raise SystemExit('para desfazer a última fase resolvida, escreva VOLTAR no campo de confirmação')
        atual = Estado.abrir(ATUAL)
        if atual.fase != 'encerrada':                # o que chegou para a ONU desde a última hora não se perde com a volta
            self.rodar_onu(atual, self.separar_onu(self.ler(self.inicio_da_leitura(atual)))[0])
        pilha = sorted(os.listdir(HIST)) if os.path.isdir(HIST) else []
        while pilha:
            arq = os.path.join(HIST, pilha.pop())
            snap = _ler_json(arq, {})
            os.remove(arq)
            if not snap.get('automatica'):
                break
        else:
            raise SystemExit('não há fase resolvida para desfazer')
        e = Estado.de_dict(snap['estado'])
        onu.reaplicar(self.mapa, self.regras, e, atual.acoes_central[len(e.acoes_central):])
        e.turnos_total = atual.turnos_total
        if data.strip():
            novo = calendario.ler_data(self.regras, data)
            motivo = calendario.validar_novo_prazo(self.regras, None, novo, self.agora)
            if motivo:
                raise SystemExit(motivo)
        else:
            novo = calendario.proximo_prazo(self.regras, e.fase, e.estacao, self.agora)
        e.aberta_em, e.prazo, e.lembrete_enviado = self.agora.isoformat(), novo.isoformat(), False
        _limpar_saidas(e)
        _salvar(e, 'voltar')
        fase = 'Fase 2 (ordens de movimento)' if e.fase == 'ordens' else (
            'Fase 3 (retiradas) e Fase 4' if e.estacao == 'Outono' else 'Fase 3 (retiradas)')
        self.publico(f'Fase desfeita · {_rotulo(e)}',
                     f'A Central desfez a última fase resolvida para corrigir um erro. A partida volta para a {fase} do '
                     f'{_rotulo(e)}, como estava antes da resolução, e o resultado anunciado depois disso fica anulado.\n\n'
                     'As ordens mandadas antes deixam de valer: todos os Reinos devem mandar as ordens desta fase de novo, '
                     f'até {calendario.por_extenso(novo)}. Quem não mandar fica com as unidades estacionárias.')
        self.diario.append(f'fase desfeita: volta a {_rotulo(e)}, {e.fase}')

    def depor(self, reino_txt):
        e = Estado.abrir(ATUAL)
        reino = resolver_reino(self.mapa, reino_txt)
        msgs = onu.aplicar(self.mapa, self.regras, e, 'depor', reino)
        _salvar(e, 'deposicao')
        self.publico(f'Deposição Real · {reino}', '\n'.join(msgs))
        self.diario.append(f'Deposição Real: {reino}')

    def prorrogar(self, n):
        e = Estado.abrir(ATUAL)
        if e.fase == 'encerrada':
            raise SystemExit('a partida já terminou; a prorrogação tem de ser decidida antes do último turno')
        try:
            n = int(str(n).strip())
        except ValueError:
            raise SystemExit('informe quantos turnos acrescentar, no campo detalhe')
        if n < 1:
            raise SystemExit('informe quantos turnos acrescentar')
        total = (e.turnos_total or self.regras.p['partida']['turnos']) + n
        e.turnos_total = total
        _salvar(e, 'prorrogacao')
        self.publico('Partida prorrogada',
                     f'Por decisão unânime dos jogadores, a partida foi prorrogada por {conta(n, "turno", "turnos")} e agora termina no '
                     f'Turno {total}.')
        self.diario.append(f'partida prorrogada até o turno {total}')

    def nova_partida(self, confirmacao):
        if confirmacao.strip().upper() != 'APAGAR':
            raise SystemExit('para arquivar a partida atual, escreva APAGAR no campo de confirmação')
        fila = _ler_json(FILA, [])
        carimbo = self.agora.strftime('%Y-%m-%d_%H%M')
        destino = os.path.join(RAIZ, 'partida', 'arquivo', carimbo)
        import shutil
        for p in ('estado', 'privado', 'turnos', 'relatorios'):
            origem = os.path.join(RAIZ, 'partida', p)
            if os.path.exists(origem):
                os.makedirs(destino, exist_ok=True)
                shutil.move(origem, os.path.join(destino, p))
        site.arquivar(carimbo)
        if os.path.exists(calendario.AJUSTES):
            os.remove(calendario.AJUSTES)
        self.por_email, self.por_reino = {}, {}
        if fila:
            _gravar_json(FILA, fila)                  # e-mails ainda não enviados não se perdem com o arquivamento
        _gravar_json(PRE, {'desde': self.agora.isoformat()})
        self.diario.append(f'partida arquivada em {carimbo}; inscrições, sorteio e cadastro zerados')

    def rodar(self):
        e = Estado.abrir(ATUAL)
        if e.fase == 'encerrada':
            self.diario.append('partida encerrada; nada a fazer')
            return e
        prazo = datetime.fromisoformat(e.prazo)
        aberta = datetime.fromisoformat(e.aberta_em)
        da_onu, msgs = self.separar_onu(self.ler(self.inicio_da_leitura(e)))
        self.rodar_onu(e, da_onu)
        triadas, vale = self.triar(e, [m for m in msgs if m.recebida >= aberta], prazo)
        self.conferir(e, triadas)
        antecipada = False
        if self.agora < prazo:
            # PRONTO só vale por unanimidade: basta um Reino não marcar para o prazo normal continuar
            devem = conferencia.devem_mandar(self.mapa, e)
            antecipada = bool(devem) and all(r in vale and vale[r].pronto for r in devem)
            if not antecipada:
                self.lembrar(e, vale)
                return e
        if e.fase == 'ordens':
            return self.fase2(e, vale, antecipada)
        return self.fase3(e, vale, antecipada=antecipada)


# ------------------------------------------------------------------ envio da fila
def despachar():
    """Manda os e-mails da fila; os que falharem ficam para a próxima hora. Devolve (enviados, restantes, erro)."""
    fila = _ler_json(FILA, [])
    restam, enviados, erro = [], 0, ''
    if not fila:
        return 0, 0, ''
    try:
        with correio.do_ambiente().sessao() as enviar:
            while fila:
                m = fila[0]
                anexos = [a for a in (os.path.join(RAIZ, x) for x in m['anexos']) if os.path.exists(a)]
                texto = m['texto']
                if len(anexos) < len(m['anexos']):
                    texto += '\n\n(O anexo desta mensagem está na página da partida.)'
                try:
                    if m.get('anexos_de'):                # provas da ONU: buscadas agora no Gmail do jogo
                        cabem = 0
                        provas = correio.do_ambiente().provas(m['anexos_de'])
                        if not provas:
                            texto += '\n\n(As provas não estão mais na caixa do jogo.)'
                        for nome, dados in provas:
                            cabem += len(dados)
                            if cabem > MAX_ANEXOS:
                                texto += f'\n\n({nome} não coube nesta mensagem.)'
                            else:
                                anexos.append((nome, dados))
                    enviar(para=m['para'], assunto=m['assunto'], texto=texto, anexos=anexos, cco=m['cco'], responde=m['responde'])
                    enviados += 1
                except Exception as ex:                  # só o tipo do erro: o texto dele pode trazer endereços
                    erro = type(ex).__name__
                    m['tentativas'] = m.get('tentativas', 0) + 1
                    if m['tentativas'] < MAX_TENTATIVAS:
                        restam.append(m)
                fila.pop(0)
    except Exception as ex:
        erro = type(ex).__name__
    restam += fila
    if restam:
        _gravar_json(FILA, restam)
    elif os.path.exists(FILA):
        os.remove(FILA)
    return enviados, len(restam), erro


# ------------------------------------------------------------------ botões do GitHub
# botão -> campos do formulário do GitHub, na ordem em que a rotina os espera
CAMPOS = {'cadastrar': ('reino', 'email'), 'iniciar': ('data',), 'adiar': ('dias',), 'prazo': ('data',),
          'duracoes': ('duracoes',), 'depor': ('reino',), 'voltar_fase': ('confirmacao', 'data'),
          'prorrogar': ('detalhe',), 'nova_partida': ('confirmacao',)}


def _do_evento():
    """O botão apertado. Os campos vêm do arquivo do evento, e não do ambiente, para não saírem no registro público."""
    caminho = os.environ.get('GITHUB_EVENT_PATH', '')
    campos = (_ler_json(caminho, {}) if caminho else {}).get('inputs') or {}
    acao = campos.get('acao') or 'rodar'
    return [acao] + [str(campos.get(c) or '') for c in CAMPOS.get(acao, ())]


def _publicar(rot):
    if os.path.exists(ATUAL):
        site.publicar(rot.mapa, rot.regras, Estado.abrir(ATUAL), rot.endereco, rot.site)
        return
    s = _ler_json(SORTEIO, {})
    site.publicar_aguardando(rot.regras, len(_ler_json(INSCRITOS, {})), s.get('impressao'),
                             sum(1 for v in s.get('reinos', {}).values() if v.get('cadastrado')), len(s.get('reinos', {})),
                             s.get('sem_jogador', []), rot.endereco)


def main(argv):
    argv = list(argv) or ['rodar']
    if argv[0] == 'evento':
        argv = _do_evento()
    while len(argv) > 1 and not argv[-1].strip():
        argv.pop()
    acao, arg = argv[0], argv[1:]
    if acao == 'chave':
        print(cofre.nova_chave())
        return 0
    chave = os.environ.get('CHAVE_ESTADO', '').strip()
    if not chave or not correio.configurado():
        faltam = ([] if chave else ['CHAVE_ESTADO']) + ([] if correio.configurado() else ['GMAIL_ENDERECO e GMAIL_SENHA_APP'])
        print(f'segredos ainda não cadastrados ({", ".join(faltam)}); nada a fazer')
        return 0
    if not cofre.chave_valida(chave):
        raise SystemExit('a CHAVE_ESTADO não abre o cofre desta partida; confira o segredo')
    cofre.abrir(chave)
    antes = cofre.assinatura()
    if acao == 'enviar':
        enviados, restam, erro = despachar()
        if cofre.assinatura() != antes:
            cofre.fechar(chave)
        print(conta(enviados, 'e-mail enviado', 'e-mails enviados') + (f'; {restam} na fila para a próxima hora ({erro})' if restam else ''))
        return 1 if restam and not enviados else 0
    rot = Rotina()
    precisa_partida = ('depor', 'adiar', 'prazo', 'voltar_fase', 'prorrogar')
    if acao in precisa_partida and not os.path.exists(ATUAL):
        print('a partida ainda não foi iniciada; nada a fazer')
        return 0
    if acao == 'rodar' and not os.path.exists(ATUAL):
        acao = 'pre_partida'
    um = lambda k: arg[k] if len(arg) > k else ''
    if acao == 'pre_partida':
        rot.pre_partida()
    elif acao == 'sorteio':
        rot.sortear()
    elif acao == 'cadastrar':
        if len(arg) < 2:
            raise SystemExit('informe o Reino e o e-mail')
        rot.cadastrar(arg[0], ' '.join(arg[1:]))
    elif acao == 'iniciar':
        rot.iniciar(' '.join(arg))
    elif acao == 'adiar':
        rot.adiar(um(0))
    elif acao == 'prazo':
        rot.marcar_prazo(' '.join(arg))
    elif acao == 'duracoes':
        rot.mudar_duracoes(' '.join(arg))
    elif acao in ('ritmo_normal', 'ritmo_rapido'):
        rot.mudar_ritmo(acao[6:])
    elif acao == 'nova_partida':
        rot.nova_partida(' '.join(arg))
    elif acao == 'depor':
        if not um(0):
            raise SystemExit('informe o Reino')
        rot.depor(arg[0])
    elif acao == 'voltar_fase':
        rot.voltar_fase(um(0), ' '.join(arg[1:]))
    elif acao == 'prorrogar':
        rot.prorrogar(um(0))
    elif acao == 'rodar':
        rot.rodar()
    else:
        raise SystemExit(f'ação desconhecida: {acao}')
    mudou = cofre.assinatura() != antes
    # sem partida em andamento a página é refeita sempre: sai igual se nada mudou, e pega na hora um endereço recém-cadastrado
    if mudou or acao in ('duracoes', 'ritmo_normal', 'ritmo_rapido') or not os.path.exists(ATUAL) or not os.path.exists(os.path.join(site.DOCS, 'index.html')):
        _publicar(rot)
    if mudou:
        cofre.fechar(chave)
        rot.diario.append('cofre atualizado')
    print('\n'.join(rot.diario) or 'nada novo')
    return 0


def _principal(argv):
    """O registro do GitHub é público: de um erro inesperado só saem o tipo e o lugar, nunca o conteúdo."""
    try:
        return main(argv)
    except Exception as ex:
        onde = [q for q in traceback.extract_tb(ex.__traceback__) if RAIZ in os.path.abspath(q.filename)]
        lugar = f'{os.path.basename(onde[-1].filename)}, linha {onde[-1].lineno}' if onde else 'fora do programa'
        print(f'ERRO {type(ex).__name__} em {lugar}. Nada foi gravado nem enviado. '
              'Os detalhes não aparecem aqui porque este registro é público.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(_principal(sys.argv[1:]))
