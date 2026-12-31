# Diplomacia · Idade Média · motor de turnos

Programa que lê as ordens dos Reinos, resolve cada turno pelas regras v5.0, desenha o mapa, faz o PDF público
e o extrato sigiloso de cada Reino. A página da partida tem um formulário de ordens e um simulador, que rodam este mesmo
programa no aparelho do jogador. Toda regra que é número ou escolha fica em tabelas, para que uma
mudança combinada entre os jogadores seja feita editando uma linha, sem mexer no código.

## Como funciona

A cada hora o GitHub roda `python -m motor.automatico evento`, que lê as ordens no Gmail do jogo, responde a
conferência de cada Reino, resolve a fase quando o prazo vence (ou antes, se todos marcarem PRONTO), grava a partida e
publica a página (pasta `docs/`, no GitHub Pages). Só depois de tudo gravado `python -m motor.automatico enviar` manda os
e-mails: se o Gmail falhar, a fila é tentada de novo na hora seguinte, e nada é resolvido ou sorteado duas vezes.
Configuração passo a passo: `COMO_CONFIGURAR.md`.

## O que é público e o que é sigiloso

Código, tabelas, testes e a página (`docs/`) são públicos. Estado, Tesouros, Transferências e ordens recebidas
ficam em `partida/cofre.bin`, criptografado com a chave guardada só nos segredos do GitHub. Durante a rotina eles
existem em texto aberto em `partida/estado`, `partida/turnos`, `partida/relatorios` e `partida/privado`, pastas
que o `.gitignore` impede de irem para o repositório.

## Onde mudar cada regra

| O que mudar | Arquivo | Exemplo |
|---|---|---|
| Força, custo de recrutamento, custo anual do mercenário, terra ou mar, limite pela TN | `regras/unidades.csv` | Cavalaria com força 4: troque `3` por `4` na coluna `forca` |
| Níveis de castelo: TN, Produção por território, custo de elevação, defesa de cada tipo | `regras/castelos.csv` | Torre Normanda produzindo 2: coluna `producao_por_territorio` |
| Recrutamento por número de Feudos | `regras/recrutamento.csv` | faixas `min_feudos`, `max_feudos`, `recrutamento_por_feudo` |
| Número de turnos, ano inicial, Pontos de Vitória, limites de I e K pela TN, pilhagem, neutros, ordens, Fase 4, renascimento, Deposição Real, ONU | `regras/parametros.yaml` | `turnos: 30` |
| Feudos, a que grupo e Reino de origem pertencem, qual território tem o Castelo | `mapa/feudos.csv`, `mapa/territorios.csv` | |
| Fronteiras por terra e por mar, correntes (mão única), Gibraltar, Maiorca | `mapa/adjacencias.csv` | colunas `exercito` e `nau` com S/N |
| Mares | `mapa/mares.csv` | |
| Cores dos Reinos e nomes aceitos nas ordens | `mapa/reinos.csv` | `aragon;aragão` em `nomes_aceitos` |
| Guarnições iniciais (Reinos e neutros) | `partida/posicao_inicial.csv` | uma linha por unidade |
| Partida com 5 jogadores | `regras/parametros.yaml` (bloco `jogadores`) e `partida/guarnicoes_5_jogadores.csv` | Reino sem jogador e guarnições trocadas |
| Partida com 4 jogadores | `mapa_4j/`, `mapa_fonte_4j/`, `partida/posicao_inicial_4j.csv` | mapa reduzido gerado por `python ferramentas/variante_4j.py`; não editar à mão, editar o gerador |
| Durações padrão das fases, ritmo rápido dos primeiros anos, horário dos prazos, lembrete | `regras/parametros.yaml` (`calendario`) | `Outono: {ordens: 5, retiradas: 2}` |
| Ajustes de prazo durante a partida | botão da Central (Actions > turno) | adiar, prazo, duracoes, ritmo_normal, ritmo_rapido |

Depois de qualquer mudança, rode `python -m pytest -q testes`. Os testes reproduzem os exemplos do livro de
regras; se uma regra mudar de propósito, o teste do exemplo correspondente precisa ser ajustado junto.

O formulário e o simulador leem as mesmas tabelas: a mudança chega a eles na próxima vez que a página for publicada.

Um limite honesto: as tabelas do mapa governam as regras (quem faz fronteira com quem), mas o desenho vem de
`mapa_fonte/` (geometria gerada na conversa do mapa v5). Mudar uma fronteira na tabela não redesenha a linha
no mapa. Criar ou apagar território exige refazer a geometria também e depois o mapa da página
(`python ferramentas/exportar_web.py`).

## Rodar à mão (no computador, sem e-mail)

```bash
ferramentas/preparar_ambiente.sh          # uma vez por máquina: dependências, fontes e testes
python -m motor iniciar                   # --5 ou --4 para 5 ou 4 jogadores
python -m motor conferir London ordens.txt
python -m motor ordens PASTA              # Fase 2, um arquivo <Reino>.txt por Reino
python -m motor retiradas PASTA           # Fase 3 (e 4 no Outono), mapa e PDF
```

## Formato das ordens (um por linha, ou separadas por `;`)

```
A Aqu1 E                       estacionário
I Ara1-Ara2                    mover
K Tou3-Aqu2 (Passagem)         mover de passagem
I Tou3 E (Cancelar Passagem)
A Ale1 S I Por1-Leo1           suporte a ataque
A Cat1 S A Aragón Nav1         suporte a unidade de outro Reino (o nome do Reino é obrigatório)
N Bal C I Ara2-Mai1            comboio
N IBB C A Aquitaine Bre1-Gas2  comboio a unidade de outro Reino
A Nav1-Bre1 Via C Aquitaine    mover pelo comboio de outro Reino (mesmo havendo caminho por terra)
A Ara1                         Fase 4: criar unidade regular no Castelo
I M Ara1                       Fase 4: criar mercenário
ETN Ara                        Fase 4: elevar o Título do Feudo
Transferir 5 Coroas a Fas      Fase 4: transferência sigilosa
A Val1 D                       dispensar (Fase 3, só unidade em retirada; ou Fase 4)
```

Uma linha com a palavra `PRONTO` diz que o Reino já terminou; a fase só adianta se todos marcarem.

Aceitam-se códigos (`Ara1`), nomes de mar (`Balearic Sea`) e nome do Feudo com número (`Aragón 1`).
Linha que começa como ordem (tipo de unidade e região, ETN, Transferir) e está errada é anulada, com o motivo.
Linha de conversa é ignorada e só aparece na conferência particular do jogador.

## Estrutura do código

| Módulo | Função |
|---|---|
| `motor/dados.py` | carrega tabelas, nomes e apelidos |
| `motor/ordens.py` | lê o texto do e-mail |
| `motor/resolver.py` | adjudicação da Fase 2 (algoritmo de Kruijswijk, com forças ponderadas e bônus de castelo) |
| `motor/retiradas.py` | Fase 3 |
| `motor/economia.py` | pilhagem, Produção, conquista, Fase 4, renascimento, Deposição Real, Pontos de Vitória |
| `motor/turno.py` | encadeia as fases |
| `motor/conferencia.py` | como cada ordem foi lida e se vale; usada no e-mail de conferência e no formulário |
| `motor/navegador.py` | ponte entre o Juiz e a página; escolhe o que pode ser público |
| `motor/automatico.py` | rotina horária: e-mail, prazos, PRONTO, lembretes, fila de envio, botões da Central |
| `motor/casos_onu.py`, `motor/onu.py` | casos da ONU por e-mail (pedido, votos, defesa, sorteio de quem consulta o Claude) e efeito das decisões |
| `motor/correio.py`, `motor/calendario.py`, `motor/cofre.py` | Gmail (IMAP/SMTP), prazos, criptografia do estado |
| `motor/site.py` | página pública e planilhas |
| `motor/desenho.py`, `mapa_fonte/` | mapa do turno |
| `motor/pdf.py`, `motor/relatorio.py`, `motor/planilha.py` | PDF, Markdown/JSON e tabelas da planilha |
| `pagina/jogar/` | formulário de ordens e simulador (HTML e JavaScript; o Juiz roda em Pyodide) |
| `pagina/documentos/` | regras em PDF e Word, resumo, mapas, página da ONU e gerador da chave do cofre |
| `.github/` | rotina horária, publicação da página e testes |

`docs/` é gerada: para mudar a página, mexa em `pagina/` ou em `motor/site.py`.

`python ferramentas/pagina_unica.py` junta o simulador em um só arquivo .html, que abre no navegador sem o site.

## Testes

`python -m pytest -q testes` confere, entre outras coisas: os exemplos do livro de regras; a resolução contra todas as soluções
possíveis, por força bruta, em posições sorteadas; partidas inteiras com ordens ao acaso nos três mapas; semanas de rotina com e-mail
e relógio simulados, inclusive com o Gmail fora do ar; e se toda ordem oferecida pelo formulário é aceita pelo Juiz.

Fontes do mapa e do PDF: Cinzel, EB Garamond e IM FELL English, sob a SIL Open Font License (licenças em `mapa_fonte/fontes`).
