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


def _interpretar(bruto, recebida):
    msg = email.message_from_bytes(bruto, policy=POLITICA)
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
                    automatica=_automatica(msg, de.lower()))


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
    for caminho in anexos:
        tipo = mimetypes.guess_type(caminho)[0] or 'application/octet-stream'
        principal, sub = tipo.split('/', 1)
        with open(caminho, 'rb') as fh:
            m.add_attachment(fh.read(), maintype=principal, subtype=sub, filename=os.path.basename(caminho))
    return m


class Gmail:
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
                    if not partes or not isinstance(partes[0], tuple):
                        continue
                    cab, bruto = partes[0][0], partes[0][1]
                    tt = imaplib.Internaldate2tuple(cab)
                    recebida = datetime.fromtimestamp(time.mktime(tt), tz=timezone.utc)
                    if recebida >= desde:
                        out.append(_interpretar(bruto, recebida))
        return sorted(out, key=lambda m: m.recebida)

    @contextlib.contextmanager
    def sessao(self):
        """Uma conexão só para toda a fila de envio."""
        with smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=60) as s:
            s.login(self.endereco, self.senha)
            yield lambda **k: s.send_message(_montar(self.endereco, **k))


class Pasta:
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
                out.append(_interpretar(bruto, recebida))
        return sorted(out, key=lambda m: m.recebida)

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
                       'anexos': [os.path.basename(a) for a in anexos]}, fh, ensure_ascii=False, indent=1)


def configurado():
    return bool(os.environ.get('DIP_CORREIO_PASTA') or
                (os.environ.get('GMAIL_ENDERECO', '').strip() and os.environ.get('GMAIL_SENHA_APP', '').strip()))


def do_ambiente():
    if os.environ.get('DIP_CORREIO_PASTA'):
        return Pasta(os.environ['DIP_CORREIO_PASTA'], os.environ.get('GMAIL_ENDERECO', 'jogo@exemplo.com'))
    return Gmail(os.environ['GMAIL_ENDERECO'].strip(), os.environ['GMAIL_SENHA_APP'])
