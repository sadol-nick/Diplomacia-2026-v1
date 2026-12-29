"""Casos da ONU, do pedido à pena, sem ninguém no meio: tudo chega ao Gmail do jogo com o assunto começando por ONU.

  pedido (assunto "ONU: título")  ->  votação dos Reinos de fora, 24 h  ->  defesa do acusado, 48 h
  ->  o programa sorteia um Reino de fora, que consulta o Claude e devolve a resposta, 48 h  ->  pena e dossiê

Dispensam votação os casos em que a Central é parte. A Central escreve e responde do CENTRAL_EMAIL, para não revelar
qual é o Reino dela. As provas não entram no cofre: ficam no Gmail do jogo e são reencaminhadas na hora do envio.
Os casos em andamento ficam em partida/estado/onu.json; o efeito deles na partida é aplicado por motor/onu.py.
"""
import math
import os
import re
import secrets
from datetime import date, datetime, timedelta

from . import calendario, onu
from .dados import RAIZ, conta, gravar_json, ler_json, normalizar_frase, num, resolver_reino

CASOS = os.path.join(RAIZ, 'partida', 'estado', 'onu.json')
INSTRUCAO = os.path.join(RAIZ, 'regras', 'instrucao_onu.txt')
CENTRAL = 'Central'
MAX_TEXTO = 20000
CATEGORIAS = {'a': 'ofensa pessoal a outro jogador', 'b': 'ofensa ou desrespeito à Central',
              'c': 'desrespeito deliberado às regras de funcionamento do jogo'}
MODELO = ('Assunto: ONU: um título curto\n\nAcusado: nome do Reino (ou Central)\nCategoria: a, b ou c\nData do fato: dd/mm/aaaa\n'
          'Relato: o que aconteceu, citando as provas pelo número\n\nAnexe as provas: imagens, PDF ou texto.')
_RESPOSTA = re.compile(r'^((\s*(re|res|enc|fwd?)\s*:)|\s*\[diplomacia\])+', re.I)


def assunto_onu(assunto):
    """None se a mensagem não é da ONU; senão, (número do caso ou None, título)."""
    s = _RESPOSTA.sub('', assunto).strip()
    m = re.match(r'^onu\b[\s:·.,\-–—]*', s, re.I)
    if not m:
        return None
    resto = s[m.end():].strip()
    n = re.match(r'^caso\s*(?:n[º°o.]*\s*)?(\d+)', resto, re.I)
    return (int(n.group(1)), '') if n else (None, ' '.join(resto.split())[:80])


def ler_campos(texto):
    """Acusado, Categoria, Data do fato e Relato, um por linha; o relato vai até o fim da mensagem."""
    out, relato = {}, None
    for l in texto.split('\n'):
        m = re.match(r'^[\s*_>-]*(acusado|reino acusado|categoria|data do fato|data|relato)[*_\s]*:[*_\s]*(.*)$', l, re.I)
        chave = normalizar_frase(m.group(1)).split()[-1] if m else None
        chave = {'fato': 'data'}.get(chave, chave)
        if relato is None and m and chave not in out:
            if chave == 'relato':
                relato = [m.group(2)]
            else:
                out[chave] = m.group(2).strip(' *_.')
        elif relato is not None:
            relato.append(l)
    out['relato'] = '\n'.join(relato or []).strip()
    return out


def ler_dia(texto, hoje):
    m = re.search(r'(\d{4})-(\d{1,2})-(\d{1,2})', texto)
    try:
        if m:
            return date(*map(int, m.groups()))
        m = re.search(r'(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?', texto)
        if not m:
            return None
        ano = int(m.group(3) or hoje.year)
        d = date(ano + 2000 if ano < 100 else ano, int(m.group(2)), int(m.group(1)))
        return date(d.year - 1, d.month, d.day) if not m.group(3) and d > hoje else d      # 30/12 escrito em janeiro
    except ValueError:
        return None


def ler_voto(texto):
    f = next((normalizar_frase(l) for l in texto.split('\n') if normalizar_frase(l)), '')
    m = re.match(r'^(?:(?:meu )?voto |voto (?:por )?)?(sim|nao)\b', f)
    return m.group(1) if m else None


def ler_resultado(texto):
    """A linha RESULTADO da resposta do Claude. None se faltar ou se houver resultados diferentes no texto."""
    achados = set()
    for l in texto.split('\n'):
        if l.lstrip().startswith('>'):
            continue
        m = re.match(r'^resultado (?:(improcedente)|procedente (?:(comum)|grave(?: ([345]))?))$', normalizar_frase(l))
        if m:
            achados.add('improcedente' if m.group(1) else 'comum' if m.group(2) else f'grave {m.group(3) or 3}')
    return achados.pop() if len(achados) == 1 else None


def _cortar(texto):
    texto = texto.strip()
    return texto if len(texto) <= MAX_TEXTO else texto[:MAX_TEXTO] + '\n[texto cortado aqui pelo programa, por ser longo demais]'


class CasosONU:
    """Parte da Rotina (motor/automatico.py) que cuida da ONU."""

    # -------------------------------------------------------------- apoio
    def _cfg_onu(self, chave):
        return self.regras.p['onu'][chave]

    def _daqui(self, horas):
        return (self.agora + timedelta(hours=horas)).isoformat()

    def _quando(self, iso):
        return self._hora(datetime.fromisoformat(iso))

    def _em_jogo(self, e):
        return [r for r in sorted(self.por_reino) if r in self.mapa.reinos and r not in e.depostos
                and r not in e.eliminados and r not in e.sem_jogador]

    def _de_fora(self, e, c):
        return [r for r in self._em_jogo(e) if r not in (c['autor'], c['acusado'])]

    def _reino_da_central(self):
        """O Reino da pessoa que é a Central, se ela se inscreveu com o mesmo endereço. Nunca é dito a ninguém."""
        return next((r for r, v in self.sorteio_guardado().get('reinos', {}).items() if v['pessoal'] in self.central), None)

    def _a_parte(self, quem, assunto, texto, responde=None, anexos_de=()):
        """Mensagem particular para um Reino ou para a Central."""
        para = self.central if quem == CENTRAL else self.por_reino.get(quem, [])
        if para:
            self._na_fila(para, assunto, texto + self.rodape(), responde=responde, anexos_de=anexos_de)

    @staticmethod
    def _assunto(c, etapa):
        return f'ONU · caso {c["n"]} · {etapa}'

    @staticmethod
    def _resumo(c):
        return (f'Quem pediu: {c["autor"]}\nAcusado: {c["acusado"]}\nCategoria: {c["categoria"]}, {CATEGORIAS[c["categoria"]]}\n'
                f'Título: {c["titulo"]}')

    @staticmethod
    def _provas(c, lado):
        return [{'msg': i, 'prefixo': 'prova' if lado == 'pedido' else 'prova da defesa'} for i in c['msgs_' + lado]]

    def _extrato_onu(self, e, reino, msgs):
        if reino in e.depostos or reino == CENTRAL:
            return
        t = e.tesouro.get(reino, 0)
        self.particular(reino, f'Extrato sigiloso de {reino} · ONU', 'Só você recebe esta mensagem.\n\n' + '\n'.join(msgs)
                        + f'\nTesouro atual: {num(t)} Coroas' + (' (negativo: a diferença sai da próxima Produção)' if t < 0 else ''))

    # -------------------------------------------------------------- entrada
    def separar_onu(self, msgs):
        """Tira das mensagens da fase as que são da ONU. Desconhecidos e falsificações seguem o caminho comum."""
        minhas, outras = [], []
        for m in msgs:
            quem = CENTRAL if m.remetente in self.central and m.remetente not in self.por_email else self.por_email.get(m.remetente)
            if quem and m.autenticada and assunto_onu(m.assunto):
                minhas.append((m, quem))
            else:
                outras.append(m)
        return minhas, outras

    def rodar_onu(self, e, minhas):
        st = ler_json(CASOS, {'casos': [], 'lidas': []})
        antes = repr(st)
        lidas = set(st['lidas'])
        for m, quem in minhas:
            if m.id in lidas:
                continue
            lidas.add(m.id)
            st['lidas'].append(m.id)
            n, titulo = assunto_onu(m.assunto)
            if n is None:
                self._novo_pedido(e, st, m, quem, titulo)
            else:
                c = next((x for x in st['casos'] if x['n'] == n), None)
                if c is None:
                    self._a_parte(quem, 'ONU · mensagem não lida', f'Não existe caso {n} nesta partida. Para abrir um, use este '
                                  'modelo:\n\n' + MODELO, responde=m.id)
                else:
                    self._no_caso(e, c, m, quem)
        for c in st['casos']:
            if c['fase'] != 'encerrado':
                self._avancar(e, c)
        if repr(st) != antes:
            gravar_json(CASOS, st)
            self.diario.append('ONU: casos atualizados')

    def inicio_da_leitura(self, e):
        """O começo da fase ou, se houver caso aberto antes dela, o começo do caso."""
        casos = [c['aberto_em'] for c in ler_json(CASOS, {}).get('casos', []) if c['fase'] != 'encerrado']
        return min(datetime.fromisoformat(x) for x in casos + [e.aberta_em])

    # -------------------------------------------------------------- pedido
    def _novo_pedido(self, e, st, m, quem, titulo):
        def recusar(motivo):
            self._a_parte(quem, 'ONU · pedido não aceito', motivo + ' Nada foi cobrado nem anunciado. Corrija e mande de novo, '
                          'numa mensagem nova, neste modelo:\n\n' + MODELO, responde=m.id)
        f = ler_campos(m.inteiro)
        faltam = [nome for chave, nome in (('acusado', 'Acusado'), ('categoria', 'Categoria'), ('data', 'Data do fato'), ('relato', 'Relato'))
                  if not f.get(chave)] + ([] if titulo else ['título no assunto'])
        if faltam:
            return recusar('Faltou: ' + ', '.join(faltam) + '.')
        if normalizar_frase(f['acusado']) in ('central', 'a central'):
            acusado = CENTRAL
        else:
            try:
                acusado = resolver_reino(self.mapa, f['acusado'])
            except (SystemExit, ValueError, KeyError):
                return recusar('Não reconheci o Reino acusado.')
        cat = re.match(r'^\W*([abc])\b', f['categoria'].lower())
        if not cat:
            return recusar('A categoria tem de ser a, b ou c.')
        cat = cat.group(1)
        hoje = self.agora.astimezone(calendario.fuso(self.regras)).date()
        dia = ler_dia(f['data'], hoje)
        if not dia:
            return recusar('Não entendi a data do fato. Escreva dd/mm/aaaa.')
        limite = self._cfg_onu('dias_do_fato')
        if dia > hoje or (hoje - dia).days > limite:
            return recusar(f'A ONU só aceita fatos ocorridos há no máximo {limite} dias.')
        if acusado == quem:
            return recusar('Quem pede e quem é acusado não podem ser o mesmo.')
        if quem == CENTRAL and cat != 'b':
            return recusar('Deste endereço, a Central só pode pedir por ofensa à própria Central (categoria b). Como jogadora, '
                           'ela pede do e-mail do seu Reino.')
        if cat == 'b' and acusado == CENTRAL:
            return recusar('Na categoria b, a Central é quem foi ofendida, e não a acusada.')
        em_jogo = self._em_jogo(e)
        if acusado != CENTRAL and acusado not in em_jogo:
            return recusar(f'{acusado} não está em jogo.')
        if quem != CENTRAL and quem not in em_jogo:
            return recusar(f'{quem} não está mais em jogo.')
        if any(c['autor'] == quem and c['fase'] != 'encerrado' for c in st['casos']):
            return recusar('Você já tem um pedido em andamento na ONU.')
        c = {'n': len(st['casos']) + 1, 'autor': quem, 'acusado': acusado, 'categoria': cat, 'titulo': titulo,
             'aberto_em': self.agora.isoformat(), 'data': dia.strftime('%d/%m/%Y'), 'pedido_em': hoje.strftime('%d/%m/%Y'), 'relato': _cortar(f['relato']),
             'msgs_pedido': [m.id], 'provas_pedido': m.provas, 'votos': {}, 'defesa': '', 'msgs_defesa': [], 'provas_defesa': 0,
             'defesa_pronta': False, 'condutor': None, 'tentados': [], 'fase': 'votacao', 'prazo': ''}
        fora = self._de_fora(e, c)
        if not fora:
            return recusar('Não há nenhum Reino fora do caso para votar e conduzir.')
        st['casos'].append(c)
        msgs = []
        if quem != CENTRAL:
            msgs = onu.aplicar(self.mapa, self.regras, e, 'onu_pedido', quem)
            self.salvar(e, 'onu')
        direto = cat == 'b' or acusado == CENTRAL
        recusados = ('\nArquivos que não foram aceitos (só imagens, PDF e texto): ' + ', '.join(m.recusados)) if m.recusados else ''
        self._a_parte(quem, self._assunto(c, 'pedido recebido'),
                      f'Seu pedido foi aberto como caso {c["n"]}, com {conta(m.provas, "prova anexada", "provas anexadas")}.{recusados}\n\n'
                      + ('' if direto else 'Se faltou alguma prova, responda a esta mensagem com ela antes do fim da votação.\n')
                      + 'As provas só são vistas pelo acusado e por quem conduzir o caso. Se o caso for julgado, o dossiê inteiro vai '
                      'a todos os Reinos no final.', responde=m.id)
        aviso = f'Foi aberto o caso {c["n"]} na ONU.\n\n{self._resumo(c)}\n\n' + ''.join(x + '\n' for x in msgs)
        if direto:
            self.publico(self._assunto(c, 'aberto'), aviso + 'Como a Central é parte, o caso dispensa votação. O acusado tem '
                         f'{self._cfg_onu("defesa_horas")} horas para se defender.')
            self._abrir_defesa(c)
        else:
            c['prazo'] = self._daqui(self._cfg_onu('votacao_horas'))
            self.publico(self._assunto(c, 'votação'), aviso + f'Votam os Reinos que não são parte: {", ".join(fora)}.\n'
                         f'Responda a esta mensagem com SIM (abrir o caso) ou NÃO na primeira linha, até {self._quando(c["prazo"])}. '
                         f'Para abrir, são precisos {conta(self._minimo(fora), "voto favorável", "votos favoráveis")}. Quem não votar conta '
                         'como NÃO. O voto é aberto: a lista é divulgada no fim.')
        if msgs:
            self._extrato_onu(e, quem, msgs)

    @staticmethod
    def _minimo(eleitores):
        return max(1, math.ceil(len(eleitores) / 2))

    # -------------------------------------------------------------- mensagens de um caso aberto
    def _no_caso(self, e, c, m, quem):
        def responder(texto):
            self._a_parte(quem, self._assunto(c, 'sua mensagem'), texto, responde=m.id)
        em_tempo = c['prazo'] and m.recebida <= datetime.fromisoformat(c['prazo'])
        if c['fase'] == 'votacao' and quem == c['autor']:
            texto = _cortar(m.texto)
            c['relato'] = _cortar(c['relato'] + (f'\n\nComplemento:\n{texto}' if texto else ''))
            c['msgs_pedido'].append(m.id)
            c['provas_pedido'] += m.provas
            return responder(f'Complemento juntado ao seu pedido. O caso {c["n"]} tem agora '
                             + conta(c['provas_pedido'], 'prova anexada', 'provas anexadas') + '.')
        if c['fase'] == 'votacao' and quem in self._de_fora(e, c):
            voto = ler_voto(m.texto)
            if not em_tempo:
                return responder(f'Seu voto chegou depois do prazo ({self._quando(c["prazo"])}) e não vale.')
            if not voto:
                return responder('Não entendi o seu voto. Responda só com SIM ou NÃO na primeira linha.')
            c['votos'][quem] = voto
            return responder(f'Voto registrado no caso {c["n"]}: {"SIM" if voto == "sim" else "NÃO"}. Para mudar, responda de novo '
                             'antes do fim da votação.')
        if c['fase'] == 'defesa' and quem == c['acusado']:
            if not em_tempo:
                return responder(f'Sua defesa chegou depois do prazo ({self._quando(c["prazo"])}) e não entra no dossiê.')
            linhas = m.inteiro.split('\n')
            pronta = any(normalizar_frase(l) == 'pronto' for l in linhas)
            texto = '\n'.join(l for l in linhas if normalizar_frase(l) != 'pronto').strip()
            c['defesa'] = _cortar((c['defesa'] + '\n\n' + texto).strip())
            c['msgs_defesa'].append(m.id)
            c['provas_defesa'] += m.provas
            c['defesa_pronta'] = c['defesa_pronta'] or pronta
            return responder(f'Defesa recebida no caso {c["n"]}, com {conta(c["provas_defesa"], "prova anexada", "provas anexadas")} até agora. '
                             + ('Você marcou PRONTO: o caso segue para julgamento.' if c['defesa_pronta'] else
                                f'Você pode completar até {self._quando(c["prazo"])}. Se já terminou, mande uma linha com a palavra PRONTO.'))
        if c['fase'] == 'julgamento' and quem == c['condutor']:
            if not em_tempo:
                return responder('O prazo passou, e outro Reino foi ou será sorteado para conduzir o caso.')
            primeira = next((normalizar_frase(l) for l in m.texto.split('\n') if normalizar_frase(l)), '')
            if primeira.startswith('nao posso'):
                c['condutor'] = None
                return responder('Tudo bem. Outro Reino será sorteado. Não conte a ninguém o que você leu neste caso.')
            res = ler_resultado(m.inteiro)
            if not res:
                return responder('Não achei, na resposta, uma única linha RESULTADO, como pede a instrução. Mande de novo a resposta '
                                 'inteira do Claude, sem o dossiê. A última linha tem de ser uma destas:\n\nRESULTADO: IMPROCEDENTE\n'
                                 'RESULTADO: PROCEDENTE, COMUM\nRESULTADO: PROCEDENTE, GRAVE 3 (ou 4, ou 5)\n\n'
                                 f'Prazo: {self._quando(c["prazo"])}.')
            return self._decidir(e, c, res, _cortar(m.inteiro))
        responder(f'Sua mensagem não foi usada: neste momento, o caso {c["n"]} não espera nada de você.')

    # -------------------------------------------------------------- andamento
    def _avancar(self, e, c):
        if c['acusado'] in e.depostos or c['acusado'] in e.eliminados:
            return self._arquivar(e, c, f'{c["acusado"]} não está mais em jogo.')
        venceu = self.agora >= datetime.fromisoformat(c['prazo'])
        if c['fase'] == 'votacao':
            fora = self._de_fora(e, c)
            if not fora:
                return self._arquivar(e, c, 'Não sobrou nenhum Reino fora do caso para votar.')
            votos = {r: v for r, v in c['votos'].items() if r in fora}
            if not venceu and len(votos) < len(fora):
                return
            sim = sum(v == 'sim' for v in votos.values())
            lista = 'Votos: ' + ', '.join(f'{r} {({"sim": "SIM", "nao": "NÃO"}).get(votos.get(r), "não votou")}' for r in fora) + '.'
            c['lista_votos'] = lista
            if sim >= self._minimo(fora):
                self.publico(self._assunto(c, 'aberto'), f'O caso {c["n"]} foi aberto.\n\n{self._resumo(c)}\n\n{lista}\n\nO acusado tem '
                             f'{self._cfg_onu("defesa_horas")} horas para se defender. Depois, o programa sorteia em segredo um Reino de fora, '
                             'que consulta a ONU.')
                return self._abrir_defesa(c)
            c['fase'] = 'encerrado'
            msgs = onu.aplicar(self.mapa, self.regras, e, 'onu_resultado', c['autor'], 'negado')
            self.salvar(e, 'onu')
            self.publico(self._assunto(c, 'recusado na votação'), f'O caso {c["n"]} não foi aberto.\n\n{self._resumo(c)}\n\n{lista}\n\n'
                         + '\n'.join(msgs))
            return self._extrato_onu(e, c['autor'], msgs)
        if c['fase'] == 'defesa' and (venceu or c['defesa_pronta']):
            c['fase'] = 'julgamento'
            return self._sortear_condutor(e, c)
        if c['fase'] == 'julgamento' and (venceu or not c['condutor'] or c['condutor'] not in self._em_jogo(e)):
            if c['condutor'] and venceu:
                self._a_parte(c['condutor'], self._assunto(c, 'prazo vencido'), 'A resposta não chegou no prazo, e outro Reino será '
                              'sorteado para conduzir o caso. Não conte a ninguém o que você leu.')
            return self._sortear_condutor(e, c)

    def _abrir_defesa(self, c):
        c['fase'], c['prazo'] = 'defesa', self._daqui(self._cfg_onu('defesa_horas'))
        self._a_parte(c['acusado'], self._assunto(c, 'defesa'),
                      f'Há um caso contra você na ONU.\n\n{self._resumo(c)}\nData do fato: {c["data"]}\n\nRelato de quem pediu:\n{c["relato"]}\n\n'
                      f'Provas de quem pediu: {conta(c["provas_pedido"], "arquivo em anexo", "arquivos em anexo") if c["provas_pedido"] else "nenhuma"}.\n\n'
                      f'Para se defender, responda a esta mensagem com a sua versão e as suas provas até {self._quando(c["prazo"])}. '
                      'Pode mandar mais de uma mensagem. Se terminar antes, escreva PRONTO sozinho numa linha. Sem defesa, o caso é julgado '
                      'com o que houver.', anexos_de=self._provas(c, 'pedido'))

    def _sortear_condutor(self, e, c):
        if c['condutor'] and c['condutor'] not in c['tentados']:
            c['tentados'].append(c['condutor'])
        evitar = set(c['tentados'])
        if CENTRAL in (c['autor'], c['acusado']):
            evitar.add(self._reino_da_central())
        urna = [r for r in self._de_fora(e, c) if r not in evitar]
        if not urna:
            return self._arquivar(e, c, 'Nenhum Reino de fora pôde conduzir o caso.')
        c['condutor'] = secrets.choice(urna)
        c['tentados'].append(c['condutor'])
        c['prazo'] = self._daqui(self._cfg_onu('decisao_horas'))
        with open(INSTRUCAO, encoding='utf-8') as fh:
            instrucao = fh.read().strip()
        provas = lambda n: conta(n, 'arquivo em anexo', 'arquivos em anexo') if n else 'nenhuma'
        dossie = (f'Dossiê do caso {c["n"]}\n\nReino que pediu: {c["autor"]}\nReino acusado: {c["acusado"]}\n'
                  f'Categoria (a, b ou c): {c["categoria"]}\nData do fato: {c["data"]}\nData do pedido: {c["pedido_em"]}\n'
                  f'Provas de quem pediu: {provas(c["provas_pedido"])}\nProvas da defesa: {provas(c["provas_defesa"])}\n\n'
                  f'[início do relato de quem pediu]\n{c["relato"]}\n[fim do relato de quem pediu]\n\n'
                  f'[início da defesa do acusado]\n{c["defesa"] or "não enviou"}\n[fim da defesa do acusado]')
        self._a_parte(c['condutor'], self._assunto(c, 'conduzir'),
                      f'Você foi sorteado, em segredo, para conduzir o caso {c["n"]} da ONU. Não conte a ninguém.\n\n'
                      '1. Abra uma conversa nova com o Claude, fora de qualquer Projeto.\n'
                      '2. Copie tudo o que está entre as duas linhas de sinais de igual, sem mudar nada, e anexe todas as provas que vieram '
                      'nesta mensagem' + (' e na mensagem seguinte, com as provas da defesa' if c['provas_defesa'] else '') + '.\n'
                      '3. Responda a esta mensagem com a resposta inteira do Claude, sem cortar nem mudar nada, '
                      f'até {self._quando(c["prazo"])}. O programa aplica o resultado e manda o dossiê a todos.\n\n'
                      'Se você tem interesse no caso ou não tem como consultar o Claude, responda NÃO POSSO, e outro Reino é sorteado.\n\n'
                      f'{"=" * 40}\n{instrucao}\n\n{dossie}\n{"=" * 40}', anexos_de=self._provas(c, 'pedido') if c['provas_pedido'] else ())
        if c['provas_defesa']:
            self._a_parte(c['condutor'], self._assunto(c, 'provas da defesa'), 'Provas da defesa, em anexo, para juntar à consulta.',
                          anexos_de=self._provas(c, 'defesa'))

    # -------------------------------------------------------------- fim do caso
    def _decidir(self, e, c, res, resposta):
        c['fase'], c['resultado'], c['resposta'] = 'encerrado', res, resposta
        procede, partes = res != 'improcedente', {}
        if c['autor'] != CENTRAL:
            partes[c['autor']] = onu.aplicar(self.mapa, self.regras, e, 'onu_resultado', c['autor'], 'procedente' if procede else 'negado')
        if procede and c['acusado'] != CENTRAL:
            partes[c['acusado']] = onu.aplicar(self.mapa, self.regras, e, 'onu_condenar', c['acusado'], '' if res == 'comum' else res)
        self.salvar(e, 'onu')
        efeitos = [x for v in partes.values() for x in v]
        if procede and c['acusado'] == CENTRAL:
            efeitos.append('A Central foi condenada nessa função, e nenhum Reino é punido. Os demais jogadores decidem se outra pessoa '
                           'assume a Central.')
        titulo = 'IMPROCEDENTE' if not procede else 'PROCEDENTE' + ('' if res == 'comum' else ', ofensa grave')
        self.publico(self._assunto(c, 'decisão'),
                     f'Decisão do caso {c["n"]}: {titulo}.\n\n{self._resumo(c)}\n' + ''.join(f'\n{x}' for x in efeitos)
                     + (f'\n\n{c["lista_votos"]}' if c.get('lista_votos') else '')
                     + f'\nConduziu o caso, por sorteio: {c["condutor"]}.\n\nO dossiê vem nas mensagens seguintes. Qualquer um pode refazer '
                     f'a consulta com a mesma instrução, que está no Anexo 7 das regras.\n\nResposta completa da ONU:\n\n{resposta}')
        self.publico(self._assunto(c, 'dossiê, pedido'), f'Data do fato: {c["data"]}\nData do pedido: {c["pedido_em"]}\n\nRelato de {c["autor"]}:\n'
                     + c['relato'], anexos_de=self._provas(c, 'pedido') if c['provas_pedido'] else ())
        self.publico(self._assunto(c, 'dossiê, defesa'), f'Defesa de {c["acusado"]}:\n' + (c['defesa'] or 'não enviou'),
                     anexos_de=self._provas(c, 'defesa') if c['provas_defesa'] else ())
        for r, msgs in partes.items():
            self._extrato_onu(e, r, msgs)

    def _arquivar(self, e, c, motivo):
        c['fase'] = 'encerrado'
        msgs = []
        if c['autor'] != CENTRAL:
            msgs = onu.aplicar(self.mapa, self.regras, e, 'onu_arquivar', c['autor'])
            self.salvar(e, 'onu')
        self.publico(self._assunto(c, 'arquivado'), f'O caso {c["n"]} foi arquivado, sem pena. {motivo}\n\n{self._resumo(c)}\n\n' + '\n'.join(msgs))
        if msgs:
            self._extrato_onu(e, c['autor'], msgs)

    def encerrar_onu(self, e):
        """No fim da partida: o que ainda estiver aberto é arquivado, e a caução volta antes do placar."""
        st = ler_json(CASOS, {'casos': []})
        abertos = [c for c in st['casos'] if c['fase'] != 'encerrado']
        for c in abertos:
            self._arquivar(e, c, 'A partida terminou antes da decisão.')
        if abertos:
            gravar_json(CASOS, st)
