"""Os passos do GitHub, rodados aqui com um repositório de mentira: gravar antes de enviar, e nunca gravar segredo."""
import os
import shutil
import subprocess

import pytest
import yaml

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF = os.path.join(RAIZ, '.github', 'workflows')


def _git(pasta, *a):
    return subprocess.run(['git', *a], cwd=pasta, check=True, capture_output=True, text=True).stdout


@pytest.fixture()
def clone(tmp_path):
    if not shutil.which('git') or not shutil.which('bash'):
        pytest.skip('precisa de git e bash')
    remoto, rep = tmp_path / 'remoto.git', tmp_path / 'rep'
    _git(tmp_path, 'init', '-q', '--bare', '-b', 'main', str(remoto))
    _git(tmp_path, 'clone', '-q', str(remoto), str(rep))
    _git(rep, 'config', 'user.name', 'x'), _git(rep, 'config', 'user.email', 'x@x')
    _git(rep, 'checkout', '-q', '-B', 'main')
    shutil.copy(os.path.join(RAIZ, '.gitignore'), rep)
    (rep / 'partida').mkdir()
    (rep / 'partida' / 'posicao_inicial.csv').write_text('x')
    (rep / '.github').mkdir()
    shutil.copy(os.path.join(RAIZ, '.github', 'gravar.sh'), rep / '.github')
    _git(rep, 'add', '-A'), _git(rep, 'commit', '-q', '-m', 'início'), _git(rep, 'push', '-q', '-u', 'origin', 'main')

    def gravar(falha=False):
        saida = rep.parent / 'saida.txt'
        saida.write_text('')
        r = subprocess.run(['bash', '.github/gravar.sh', 'teste'], cwd=rep, capture_output=True, text=True,
                           env=dict(os.environ, GITHUB_OUTPUT=str(saida)))
        assert (r.returncode != 0) == falha, r.stdout + r.stderr
        return r.stdout + r.stderr, saida.read_text().strip()
    return rep, gravar


def test_gravar_no_repositorio(clone):
    rep, gravar = clone
    assert gravar() == ('nada a gravar\n', 'pagina=nao')                 # antes dos segredos: nem docs/ nem cofre existem
    (rep / 'partida' / 'cofre.bin').write_bytes(b'cifra')
    (rep / 'partida' / 'estado').mkdir()
    (rep / 'partida' / 'estado' / 'atual.json').write_text('{"tesouro": 7}')
    assert gravar() == ('gravado\n', 'pagina=nao')                        # só o cofre: a página não precisa sair de novo
    (rep / 'docs').mkdir()
    (rep / 'docs' / 'index.html').write_text('oi')
    (rep / 'partida' / 'calendario.json').write_text('{}')
    assert gravar() == ('gravado\n', 'pagina=sim')
    (rep / 'partida' / 'calendario.json').unlink()                         # nova_partida apaga as durações: a remoção também vai
    assert gravar()[0] == 'gravado\n'
    nomes = _git(rep, 'ls-tree', '-r', '--name-only', 'origin/main').split()
    assert 'partida/cofre.bin' in nomes and 'docs/index.html' in nomes and 'partida/calendario.json' not in nomes
    assert not any('estado' in n for n in nomes)


def test_gravar_recusa_segredo_em_texto_aberto(clone):
    rep, gravar = clone
    (rep / 'partida' / 'estado').mkdir()
    (rep / 'partida' / 'estado' / 'atual.json').write_text('{"tesouro": 7}')
    _git(rep, 'add', '-f', 'partida/estado/atual.json')
    assert 'nada foi gravado' in gravar(falha=True)[0]
    assert 'atual.json' not in _git(rep, 'ls-tree', '-r', '--name-only', 'origin/main')


def test_gravar_junta_com_mudanca_feita_no_meio(clone, tmp_path):
    rep, gravar = clone
    outro = tmp_path / 'outro'
    _git(tmp_path, 'clone', '-q', str(tmp_path / 'remoto.git'), str(outro))
    _git(outro, 'config', 'user.name', 'y'), _git(outro, 'config', 'user.email', 'y@y')
    (outro / 'regra.csv').write_text('4')
    _git(outro, 'add', '-A'), _git(outro, 'commit', '-q', '-m', 'Central mudou uma tabela'), _git(outro, 'push', '-q')
    (rep / 'partida' / 'cofre.bin').write_bytes(b'cifra')
    assert gravar()[0] == 'gravado\n'
    nomes = _git(rep, 'ls-tree', '-r', '--name-only', 'origin/main').split()
    assert 'regra.csv' in nomes and 'partida/cofre.bin' in nomes


def _wf(nome):
    with open(os.path.join(WF, nome), encoding='utf-8') as fh:
        d = yaml.safe_load(fh)
    return d, d.get(True) or d.get('on')


def test_workflows_combinam_com_a_rotina():
    from motor import automatico
    d, quando = _wf('turno.yml')
    campos = quando['workflow_dispatch']['inputs']
    acoes = set(campos['acao']['options'])
    assert 'forcar' not in acoes                                          # a Central joga: não pode encerrar a fase sozinha
    for acao, usa in automatico.CAMPOS.items():
        assert acao in acoes and set(usa) <= set(campos)
    passos = d['jobs']['turno']['steps']
    ordem = [p.get('run', '') for p in passos]
    i = [k for k, r in enumerate(ordem) if 'motor.automatico evento' in r or 'gravar.sh' in r or 'automatico enviar' in r]
    assert ['evento' in ordem[i[0]], 'gravar' in ordem[i[1]], 'enviar' in ordem[i[2]], 'gravar' in ordem[i[3]]] == [True] * 4
    # nenhum campo do botão entra no ambiente (o GitHub imprime o ambiente no registro público), só o nome da ação
    texto = open(os.path.join(WF, 'turno.yml'), encoding='utf-8').read()
    assert set(__import__('re').findall(r'inputs\.(\w+)', texto)) == {'acao'}
    assert d['jobs']['pagina']['uses'] == './.github/workflows/pagina.yml'
    p, q = _wf('pagina.yml')
    assert 'workflow_call' in q and p['permissions']['id-token'] == 'write'
