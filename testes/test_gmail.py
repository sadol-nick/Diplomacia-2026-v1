"""A classe Gmail contra um servidor IMAP de mentira que responde como o de verdade."""
import imaplib
from datetime import datetime

import pytest

from motor import correio

CORPO = b'From: Ana <ana@x.com>\r\nTo: jogo@x.com\r\nSubject: INSCRI\xc3\x87\xc3\x83O\r\nMessage-ID: <a1@x.com>\r\n\r\nquero jogar\r\n'
DATA = b'INTERNALDATE "30-Dec-2026 14:40:00 +0000"'


def _servidor(resposta, so_data=None):
    class Falso:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def login(self, *a):
            return 'OK', [b'']

        def list(self):
            return 'OK', [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren \\Junk) "/" "[Gmail]/Spam"']

        def select(self, caixa, readonly=False):
            assert readonly
            self.caixa = caixa
            return 'OK', [b'1']

        def uid(self, comando, *a):
            if comando == 'SEARCH':
                return 'OK', [b'7' if self.caixa == 'INBOX' else b'']
            return 'OK', so_data if a[1] == '(INTERNALDATE)' else resposta
    return Falso


@pytest.mark.parametrize('resposta,so_data', [
    ([(b'1 (UID 7 ' + DATA + b' RFC822 {120}', CORPO), b')'], None),                        # data antes do corpo
    ([(b'1 (UID 7 RFC822 {120}', CORPO), b' ' + DATA + b')'], None),                        # data depois do corpo
    ([b'2 (FLAGS ())', (b'1 (UID 7 RFC822 {120}', CORPO), b' ' + DATA + b')'], None),       # aviso solto no meio
    ([(b'1 (UID 7 RFC822 {120}', CORPO), b')'], [b'1 (UID 7 ' + DATA + b')']),              # data só quando pedida à parte
])
def test_le_a_data_onde_o_gmail_a_puser(monkeypatch, resposta, so_data):
    monkeypatch.setattr(imaplib, 'IMAP4_SSL', _servidor(resposta, so_data))
    g = correio.Gmail('jogo@x.com', 'abcd efgh ijkl mnop')
    lidas = g.recebidas(datetime.fromisoformat('2026-12-30T10:00:00-03:00'))
    assert [(m.id, m.remetente, m.recebida.isoformat()) for m in lidas] == [('<a1@x.com>', 'ana@x.com', '2026-12-30T14:40:00+00:00')]
    assert g._original('<a1@x.com>') == CORPO
    assert g.recebidas(datetime.fromisoformat('2026-12-30T12:00:00-03:00')) == []


def test_sem_data_nao_perde_a_mensagem_em_silencio(monkeypatch):
    monkeypatch.setattr(imaplib, 'IMAP4_SSL', _servidor([(b'1 (UID 7 RFC822 {120}', CORPO), b')'], [b'1 (UID 7)']))
    with pytest.raises(SystemExit):
        correio.Gmail('jogo@x.com', 'x').recebidas(datetime.fromisoformat('2026-12-30T10:00:00-03:00'))
