"""E-mail da partida: leitura das ordens (IMAP) e envio de relatórios (SMTP).

Variáveis de ambiente (segredos do GitHub):
  GMAIL_ENDERECO, GMAIL_SENHA_APP   conta do jogo e senha de app do Google
  DIP_CORREIO_PASTA                 só nos testes: usa uma pasta no lugar do Gmail
  DIP_CORREIO_FALHA                 só nos testes: todo envio falha

Lê a caixa de entrada e a de spam. Respostas automáticas e listas de propaganda são descartadas aqui mesmo:
um "estou de férias" não pode substituir as ordens de ninguém nem criar uma conversa sem fim entre dois robôs.
"""
import contextlib
import email
import email.utils
import html
import imaplib
import io
import json
import mimetypes
import os
import re
import smtplib
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.policy import default as POLITICA


@dataclass
class Mensagem:
    id: str              # Message-ID
    remetente: str       # endereço, minúsculo
    recebida: datetime   # hora de chegada no servidor (não a declarada pelo remetente)
    assunto: str
    texto: str           # corpo já limpo
    autenticada: bool
    nome: str = ''       # nome que aparece no remetente
    automatica: bool = False
    inteiro: str = ''    # corpo sem cortes, só sem a citação de mensagens do próprio jogo (relatos e defesas da ONU)
    provas: int = 0      # quantos anexos podem ser reencaminhados
    recusados: tuple = ()  # nomes dos anexos de tipo não aceito


_CORTE = re.compile(r'^(em .+ escreveu:|on .+ wrote:|enviado do meu|enviado de meu|enviado pelo|sent from my|obter o outlook|'
                    r'get outlook for|-{3,}\s*(original message|mensagem original|forwarded message|mensagem encaminhada)|'
                    r'(de|from): .+@.+|_{5,}$)', re.I)
_CABECALHO = re.compile(r'^(em|on)\s.+(escreveu|wrote):$', re.I)
_ROBO = re.compile(r'^(no-?reply|nao-?responda|do-?not-?reply|mailer-daemon|postmaster|bounces?|notifications?|newsletter)\b', re.I)


def limpar(texto):
    """Fica só com o que o jogador escreveu: tira citações, assinatura e a mensagem anterior."""
    linhas = []
    todas = texto.replace('\r', '').split('\n')
    for i, l in enumerate(todas):
        s = l.strip()
        if s in ('--', '-- ', '__', '___') or _CORTE.match(s):
            break
        # o Gmail quebra "Em seg., 29 de dez. de 2026, Fulano <...> escreveu:" em duas ou três linhas
        if re.match(r'^(em|on)\s', s, re.I) and any(
                _CABECALHO.match(' '.join(x.strip() for x in todas[i:i + n])) for n in (2, 3)):
            break
        if s.startswith('>'):
            continue
        linhas.append(l.rstrip())
    while linhas and not linhas[-1].strip():
        linhas.pop()
    return '\n'.join(linhas).strip()


def sem_citacao_do_jogo(texto, endereco):
    """Corta só a resposta citada do e-mail do jogo e a assinatura. O resto fica: pode ser uma conversa colada como prova."""
    linhas = texto.replace('\r', '').split('\n')
    endereco = endereco.strip().lower()
    for i, l in enumerate(linhas):
        junto = ' '.join(x.strip() for x in linhas[i:i + 3]).lower()
        citacao = re.match(r'^(em|on)\s.*?(escreveu|wrote):', junto) or re.match(r'^\*?(de|from):', junto)
        if l == '-- ' or (endereco and citacao and endereco in junto[:300]):
            linhas = linhas[:i]
            break
    return '\n'.join(l.rstrip() for l in linhas).strip()


def _provas(msg):
    """(partes que podem ser reencaminhadas, nomes das recusadas). Aceita imagens, PDF e texto."""
    boas, ruins = [], []
    for p in msg.walk():
        tipo, nome = p.get_content_type(), p.get_filename()
        if p.is_multipart() or (tipo in ('text/plain', 'text/html') and not nome):
            continue
        if (tipo.startswith('image/') and 'svg' not in tipo) or tipo in ('application/pdf', 'text/plain'):
            boas.append(p)
        else:
            ruins.append(nome or tipo)
    return boas, ruins


def _conteudo(parte):
    """(bytes, extensão) da prova. Imagens são regravadas para perder os metadados, que podem dizer de quem é o aparelho."""
    dados, tipo = parte.get_payload(decode=True) or b'', parte.get_content_type()
    ext = {'image/jpeg': '.jpg', 'text/plain': '.txt'}.get(tipo) or mimetypes.guess_extension(tipo) or '.bin'
    if tipo.startswith('image/'):
        try:
            from PIL import Image, ImageOps
            im = Image.open(io.BytesIO(dados))
            formato = im.format if im.format in ('JPEG', 'PNG', 'WEBP') else 'PNG'
            limpa, sai = ImageOps.exif_transpose(im), io.BytesIO()
            limpa.info = {}
            limpa.save(sai, formato, **({'quality': 92} if formato != 'PNG' else {}))
            return sai.getvalue(), {'JPEG': '.jpg', 'PNG': '.png', 'WEBP': '.webp'}[formato]
        except Exception:
            pass                              # formato que o Pillow não abre (HEIC): vai como veio
    return dados, ext


def _texto_de_html(h):
    h = re.sub(r'(?is)<(script|style).*?</\1>', '', h)
    h = re.sub(r'(?i)<br\s*/?>|</p>|</div>|</li>|</tr>', '\n', h)
    h = re.sub(r'<[^>]+>', '', h)
    return html.unescape(h)


def _autenticada(msg):
    """Recusa só o que o próprio Gmail marcou como falsificado."""
    ar = ' '.join(str(v) for v in (msg.get_all('Authentication-Results') or [])).lower()
    if not ar:
        return True
    if 'dmarc=fail' in ar:
        return False
    if 'spf=fail' in ar and 'dkim=pass' not in ar:
        return False
    return True


def _automatica(msg, remetente):
    """Resposta automática, lista ou propaganda."""
    if str(msg.get('Auto-Submitted', 'no')).strip().lower() not in ('', 'no'):
        return True
    if str(msg.get('Precedence', '')).strip().lower() in ('bulk', 'list', 'junk', 'auto_reply'):
        return True
    if any(msg.get(c) for c in ('List-Unsubscribe', 'List-Id', 'X-Autoreply', 'X-Autorespond')):
        return True
    return bool(_ROBO.match(remetente.split('@')[0]))


def _interpretar(bruto, recebida, endereco=''):
    msg = email.message_from_bytes(bruto, policy=POLITICA)
    boas, ruins = _provas(msg)
    corpo = msg.get_body(preferencelist=('plain', 'html'))
    texto = ''
    if corpo is not None:
        texto = corpo.get_content()
        if corpo.get_content_type() == 'text/html':
            texto = _texto_de_html(texto)
    nome, de = email.utils.parseaddr(str(msg.get('From', '')))
    return Mensagem(id=str(msg.get('Message-ID') or f'sem-id-{recebida.timestamp()}').strip(),
                    remetente=de.lower(), recebida=recebida, assunto=str(msg.get('Subject', '')),
                    texto=limpar(texto), autenticada=_autenticada(msg), nome=nome.strip(),
                    automatica=_automatica(msg, de.lower()), inteiro=sem_citacao_do_jogo(texto, endereco),
                    provas=len(boas), recusados=tuple(ruins))


def _montar(de, para, assunto, texto, anexos=(), cco=(), responde=None):
    m = EmailMessage()
    m['From'] = de
    m['To'] = ', '.join(para) if para else de
    if cco:
        m['Bcc'] = ', '.join(cco)
    m['Subject'] = assunto
    m['Date'] = email.utils.formatdate(localtime=True)
    m['Message-ID'] = email.utils.make_msgid(domain='diplomacia.local')
    m['Auto-Submitted'] = 'auto-replied' if responde else 'auto-generated'     # evita resposta automática de volta
    if responde:
        m['In-Reply-To'] = responde
        m['References'] = responde
    m.set_content(texto)
    for a in anexos:                           # caminho de um arquivo, ou (nome, bytes) de uma prova da ONU
        if isinstance(a, tuple):
            nome, dados = a
        else:
            nome = os.path.basename(a)
            with open(a, 'rb') as fh:
                dados = fh.read()
        principal, sub = (mimetypes.guess_type(nome)[0] or 'application/octet-stream').split('/', 1)
        m.add_attachment(dados, maintype=principal, subtype=sub, filename=nome)
    return m


class _Caixa:
    def provas(self, pedidos):
        """Anexos de mensagens já recebidas, renumerados: [{'msg': id, 'prefixo': 'prova'}] -> [('prova 1.jpg', bytes)]."""
        out, n = [], {}
        for p in pedidos:
            bruto = self._original(p['msg'])
            if bruto is None:
                continue
            for parte in _provas(email.message_from_bytes(bruto, policy=POLITICA))[0]:
                n[p['prefixo']] = n.get(p['prefixo'], 0) + 1
                dados, ext = _conteudo(parte)
                out.append((f"{p['prefixo']} {n[p['prefixo']]}{ext}", dados))
        return out


def _corpo_e_resto(partes):
    """Resposta de um FETCH: (a mensagem, tudo o que veio em volta). O Gmail manda a data ora antes, ora depois do corpo."""
    corpo, resto = None, []
    for p in partes or []:
        if isinstance(p, tuple):
            corpo = p[1] if corpo is None else corpo
            resto.append(p[0])
        elif p:
            resto.append(p)
    return corpo, b' '.join(resto)


class Gmail(_Caixa):
    def __init__(self, endereco, senha):
        self.endereco, self.senha = endereco, senha.replace(' ', '')

    @staticmethod
    def _caixas(im):
        """Entrada e spam. O nome da pasta de spam muda com o idioma da conta; a marca \\Junk não."""
        out = ['INBOX']
        ok, linhas = im.list()
        for l in linhas or []:
            l = l.decode('ascii', 'replace') if isinstance(l, bytes) else str(l)
            m = re.search(r'"([^"]+)"\s*$', l)
            if '\\Junk' in l and m:
                out.append(f'"{m.group(1)}"')
        return out

    def recebidas(self, desde):
        dia = desde - timedelta(days=1)
        # o IMAP quer o mês em inglês, seja qual for o idioma da máquina
        dia = f"{dia.day:02d}-{('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec').split()[dia.month - 1]}-{dia.year}"
        out = []
        with imaplib.IMAP4_SSL('imap.gmail.com') as im:
            try:
                im.login(self.endereco, self.senha)
            except imaplib.IMAP4.error:
                raise SystemExit('o Gmail recusou a entrada: confira os segredos GMAIL_ENDERECO e GMAIL_SENHA_APP '
                                 '(trocar a senha da conta cancela a senha de app)')
            for caixa in self._caixas(im):
                ok, _ = im.select(caixa, readonly=True)
                if ok != 'OK':
                    continue
                _, dados = im.uid('SEARCH', None, f'(SINCE {dia})')
                for uid in (dados[0] or b'').split():
                    _, partes = im.uid('FETCH', uid, '(INTERNALDATE RFC822)')
                    bruto, resto = _corpo_e_resto(partes)
                    if bruto is None:
                        continue
                    tt = imaplib.Internaldate2tuple(resto)
                    if tt is None:                     # veio sem a data: pede só ela
                        tt = imaplib.Internaldate2tuple(_corpo_e_resto(im.uid('FETCH', uid, '(INTERNALDATE)')[1])[1])
                    if tt is None:
                        raise SystemExit('o Gmail não informou a hora de chegada de uma mensagem; nada foi lido nesta hora')
                    recebida = datetime.fromtimestamp(time.mktime(tt), tz=timezone.utc)
                    if recebida >= desde:
                        out.append(_interpretar(bruto, recebida, self.endereco))
        return sorted(out, key=lambda m: m.recebida)

    def _original(self, id_):
        with imaplib.IMAP4_SSL('imap.gmail.com') as im:
            im.login(self.endereco, self.senha)
            for caixa in self._caixas(im):
                if im.select(caixa, readonly=True)[0] != 'OK':
                    continue
                _, dados = im.uid('SEARCH', None, 'HEADER', 'Message-ID', '"' + re.sub(r'["\\\r\n]', '', id_) + '"')
                for uid in (dados[0] or b'').split():
                    _, partes = im.uid('FETCH', uid, '(RFC822)')
                    bruto = _corpo_e_resto(partes)[0]
                    if bruto is not None:
                        return bruto
        return None

    @contextlib.contextmanager
    def sessao(self):
        """Uma conexão só para toda a fila de envio."""
        with smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=60) as s:
            s.login(self.endereco, self.senha)
            yield lambda **k: s.send_message(_montar(self.endereco, **k))


class Pasta(_Caixa):
    """Caixa de correio de mentira para os testes: entrada/*.eml (com X-Recebida) e saida/*.eml."""

    def __init__(self, pasta, endereco='jogo@exemplo.com'):
        self.pasta, self.endereco = pasta, endereco
        os.makedirs(os.path.join(pasta, 'entrada'), exist_ok=True)
        os.makedirs(os.path.join(pasta, 'saida'), exist_ok=True)

    def recebidas(self, desde):
        out = []
        ent = os.path.join(self.pasta, 'entrada')
        for nome in sorted(os.listdir(ent)):
            with open(os.path.join(ent, nome), 'rb') as fh:
                bruto = fh.read()
            msg = email.message_from_bytes(bruto, policy=POLITICA)
            recebida = datetime.fromisoformat(str(msg['X-Recebida']))
            if recebida >= desde:
                out.append(_interpretar(bruto, recebida, self.endereco))
        return sorted(out, key=lambda m: m.recebida)

    def _original(self, id_):
        ent = os.path.join(self.pasta, 'entrada')
        for nome in sorted(os.listdir(ent)):
            with open(os.path.join(ent, nome), 'rb') as fh:
                bruto = fh.read()
            if str(email.message_from_bytes(bruto, policy=POLITICA)['Message-ID']).strip() == id_:
                return bruto
        return None

    @contextlib.contextmanager
    def sessao(self):
        if os.environ.get('DIP_CORREIO_FALHA') == 'conexao':
            raise OSError('sem conexão com fulano@exemplo.com')
        yield self._enviar

    def _enviar(self, para, assunto, texto, anexos=(), cco=(), responde=None):
        if os.environ.get('DIP_CORREIO_FALHA') and os.environ['DIP_CORREIO_FALHA'] in assunto:
            raise OSError('recusado: fulano@exemplo.com')
        m = _montar(self.endereco, para, assunto, texto, anexos, cco, responde)
        sai = os.path.join(self.pasta, 'saida')
        n = len(os.listdir(sai)) + 1
        with open(os.path.join(sai, f'{n:04d}.eml'), 'wb') as fh:
            fh.write(bytes(m))
        with open(os.path.join(sai, f'{n:04d}.json'), 'w', encoding='utf-8') as fh:
            json.dump({'para': list(para), 'cco': list(cco), 'assunto': assunto, 'texto': texto,
                       'anexos': [a[0] if isinstance(a, tuple) else os.path.basename(a) for a in anexos]}, fh, ensure_ascii=False, indent=1)


def configurado():
    return bool(os.environ.get('DIP_CORREIO_PASTA') or
                (os.environ.get('GMAIL_ENDERECO', '').strip() and os.environ.get('GMAIL_SENHA_APP', '').strip()))


def do_ambiente():
    if os.environ.get('DIP_CORREIO_PASTA'):
        return Pasta(os.environ['DIP_CORREIO_PASTA'], os.environ.get('GMAIL_ENDERECO', 'jogo@exemplo.com'))
    return Gmail(os.environ['GMAIL_ENDERECO'].strip(), os.environ['GMAIL_SENHA_APP'])
