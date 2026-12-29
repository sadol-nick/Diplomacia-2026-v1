"""Cofre: os dados sigilosos da partida guardados criptografados no próprio repositório.

O arquivo partida/cofre.bin é um .tar.gz cifrado com Fernet (AES-128 + HMAC). A chave fica só no
segredo CHAVE_ESTADO do GitHub. Sem ela, o arquivo público não revela Tesouro, Transferências nem ordens.
"""
import hashlib
import io
import os
import tarfile

from .dados import RAIZ

ARQUIVO = os.path.join(RAIZ, 'partida', 'cofre.bin')
PASTAS = ('partida/estado', 'partida/privado', 'partida/turnos', 'partida/relatorios', 'partida/arquivo')
# Mapas e PDFs são públicos e já vão para docs/; no cofre ficam só os textos (mantém o arquivo pequeno)
EXTENSOES = ('.json', '.txt', '.md', '.csv')


def _guardar(nome):
    return nome.endswith(EXTENSOES)


def nova_chave():
    from cryptography.fernet import Fernet
    return Fernet.generate_key().decode()


def _fernet(chave):
    from cryptography.fernet import Fernet
    return Fernet(chave.encode() if isinstance(chave, str) else chave)


def chave_valida(chave, arquivo=ARQUIVO):
    """Confere se a chave tem o formato certo e, havendo cofre, se ela o abre."""
    try:
        f = _fernet(chave)
        if os.path.exists(arquivo):
            with open(arquivo, 'rb') as fh:
                f.decrypt(fh.read())
        return True
    except Exception:
        return False


def assinatura(raiz=RAIZ):
    """Resumo do conteúdo das pastas sigilosas, para só regravar o cofre quando algo mudou."""
    h = hashlib.sha256()
    for p in PASTAS:
        base = os.path.join(raiz, p)
        for dirpath, _, arqs in sorted(os.walk(base)):
            for a in sorted(arqs):
                if not _guardar(a):
                    continue
                caminho = os.path.join(dirpath, a)
                h.update(os.path.relpath(caminho, raiz).encode())
                with open(caminho, 'rb') as fh:
                    h.update(fh.read())
    return h.hexdigest()


def abrir(chave, raiz=RAIZ, arquivo=ARQUIVO):
    """Extrai o cofre por cima das pastas sigilosas. Devolve False se ainda não existe cofre."""
    if not os.path.exists(arquivo):
        return False
    with open(arquivo, 'rb') as fh:
        dados = _fernet(chave).decrypt(fh.read())
    with tarfile.open(fileobj=io.BytesIO(dados), mode='r:gz') as tar:
        for m in tar.getmembers():
            if not any(m.name == p or m.name.startswith(p + '/') for p in PASTAS) or not (m.isfile() or m.isdir()):
                raise ValueError(f'item inesperado no cofre: {m.name}')
        tar.extractall(raiz, filter='data')
    return True


def fechar(chave, raiz=RAIZ, arquivo=ARQUIVO):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz') as tar:
        for p in PASTAS:
            caminho = os.path.join(raiz, p)
            if os.path.exists(caminho):
                tar.add(caminho, arcname=p,
                        filter=lambda ti: ti if (ti.isdir() or _guardar(ti.name)) else None)
    os.makedirs(os.path.dirname(arquivo), exist_ok=True)
    with open(arquivo, 'wb') as fh:
        fh.write(_fernet(chave).encrypt(buf.getvalue()))
