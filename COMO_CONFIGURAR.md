# Como colocar a partida para rodar

Tudo é gratuito: GitHub (repositório público, Actions e Pages) e um Gmail comum. Leva cerca de 40 minutos, uma vez só,
de preferência no computador. Depois disso a Central só usa os botões da seção 6.

## 1. O Gmail do jogo

1. **Gmail do jogo** (ex.: `diplomacia.medieval@gmail.com`): recebe inscrições, ordens e pedidos à ONU e manda os resultados. Ninguém o abre
   durante a partida.
2. Nele, em Conta do Google > Segurança, ligue a **Verificação em duas etapas**. Depois abra
   `myaccount.google.com/apppasswords`, crie a senha de app "Diplomacia" e copie os 16 caracteres. Eles só aparecem uma vez.
3. A ONU não tem e-mail próprio, e a Central não cuida dos casos: o programa faz tudo por este Gmail (seção 8). Não apague mensagens
   dele durante a partida, porque as provas ficam guardadas só ali.

## 2. Repositório no GitHub

1. Crie a conta em github.com (ou use a sua) e um repositório **público** e vazio. O desta partida é `sadol-nick/Diplomacia-2026-v1`.
2. Envie o código. O jeito mais simples é conectar o GitHub ao Claude e pedir que ele envie para esse repositório.
3. Settings > Actions > General > Workflow permissions: marque **Read and write permissions** e salve.
4. Settings > Pages > Build and deployment > Source: escolha **GitHub Actions**. Não use "Deploy from a branch": o GitHub não
   republica a página quando é a própria rotina que grava, e ela ficaria parada no tempo.
5. Aba Actions > `pagina` > Run workflow. Em um ou dois minutos a página abre em `https://sadol-nick.github.io/Diplomacia-2026-v1/`, já com
   o simulador e as regras.

## 3. A chave do cofre

Abra `https://sadol-nick.github.io/Diplomacia-2026-v1/documentos/chave.html`. A chave é sorteada no seu aparelho, e muda cada vez que a página
abre: faça os passos 1 e 2 sem fechar nem recarregar.

1. Cole a chave inteira no segredo `CHAVE_ESTADO` (seção 4).
2. Mande a metade 1 a um jogador e a metade 2 a outro, como cópia de segurança. Nenhuma das duas abre o cofre sozinha.
3. Não guarde a chave inteira. Assim nem a Central, que também joga, consegue ver Tesouros e ordens.

## 4. Segredos (Settings > Secrets and variables > Actions > New repository secret)

| Nome | Conteúdo |
|---|---|
| `CHAVE_ESTADO` | a chave da seção 3 |
| `GMAIL_ENDERECO` | o Gmail do jogo |
| `GMAIL_SENHA_APP` | a senha de app de 16 caracteres |
| `CENTRAL_EMAIL` | o e-mail da Central, que recebe os avisos públicos e o andamento das inscrições. Pode ser o pessoal, de qualquer provedor. Se a Central também joga, deve ser o mesmo endereço da inscrição dela: assim o programa não a sorteia nos casos em que ela é parte |

Depois, em Actions > `turno` > Run workflow, rode a ação `rodar`. Se ficar verde, está tudo ligado: a página passa a mostrar o
endereço para inscrições. Se ficar vermelha, abra a execução; a última linha diz o que falta.

## 5. Ensaio

1. **Sozinho, no mesmo dia:** mande do seu e-mail pessoal uma mensagem com o assunto INSCRIÇÃO para o Gmail do jogo e rode a ação
   `rodar`. Se a confirmação chegar e a página mostrar um inscrito, leitura e envio estão funcionando.
2. **Com o grupo, depois do sorteio e do cadastro (seção 7):** combinem um turno de teste. Aperte `iniciar`; todos montam ordens no
   formulário, mandam do Gmail do seu Reino e marcam PRONTO. O turno é resolvido na execução seguinte, e cada um confere a página,
   o PDF e o seu extrato.
3. Para começar a valer, aperte `voltar_fase` com a confirmação VOLTAR e a data do primeiro prazo de verdade, uma vez para cada fase
   testada, até a página mostrar de novo o Turno 1 com as ordens abertas. Os Reinos continuam os mesmos, e nada do teste conta.

## 6. Os botões da Central (Actions > turno > Run workflow)

Aperte um botão de cada vez e espere ficar verde. Se dois forem apertados juntos, o GitHub pode cancelar um deles: aparece
"cancelled" na lista, e é só apertar de novo.

| Ação | Campos | Uso |
|---|---|---|
| `sorteio` | | sorteia os Reinos entre os inscritos (4, 5 ou 6) e avisa cada um, em particular, do seu Reino e de um código |
| `iniciar` | data (opcional) | começa a partida; a data é o primeiro prazo. Sem ela, vale 1 dia, do ritmo rápido |
| `adiar` | dias (1, 2, 3, 5 ou 7) | adia o prazo da fase atual, antes que ele vença |
| `prazo` | data, ex.: `2027-01-20` ou `2027-01-20 18:00` | marca outro prazo; antecipar só com 24 h de antecedência |
| `duracoes` | ex.: `Primavera 4 1; Outono 5 2` | muda as durações (Fase 2 e Fase 3) a partir da próxima fase, e encerra o ritmo rápido |
| `ritmo_normal` | | passa às durações normais (Primavera 4 + 1 dias, Outono 5 + 2) a partir da próxima fase |
| `ritmo_rapido` | | volta a 1 dia de negociação e ordens |
| `voltar_fase` | confirmação `VOLTAR`, data (opcional) | desfaz a última fase resolvida, só para erro do programa ou da Central. Todos reenviam as ordens até a data. Pode ser repetido, até 8 fases |
| `depor` | Reino | Deposição Real de quem abandonou |
| `prorrogar` | detalhe: nº de turnos | acrescenta turnos, por decisão unânime, antes do último turno |
| `cadastrar` | Reino, Gmail do Reino | reserva, se o código do sorteio falhar. Nunca digite um e-mail pessoal aqui |
| `nova_partida` | confirmação `APAGAR` | arquiva a partida e zera inscrições, sorteio e cadastro |
| `rodar` | | roda a rotina agora, sem esperar a hora cheia |

**Ritmo rápido:** toda partida começa com 1 dia para negociação e ordens; as retiradas não mudam. No último turno do 2º ano, a
Central recebe um e-mail perguntando se os prazos aumentam. Para aumentar, aperte `ritmo_normal`. Sem resposta, o ritmo rápido
continua, e a pergunta volta a cada ano. Para mudar o número de anos: `inicio_rapido`, em `regras/parametros.yaml`.

Não existe botão para encerrar uma fase antes do prazo, porque a Central também joga. A fase só adianta se todos os Reinos
marcarem PRONTO.

## 7. Começar a partida

1. **Inscrição:** cada jogador manda, do seu e-mail pessoal, uma mensagem com o assunto INSCRIÇÃO para o Gmail do jogo. A Central
   recebe a lista de inscritos com o nome e o endereço encoberto. Quem desistir responde CANCELAR INSCRIÇÃO.
2. **Sorteio:** com 4, 5 ou 6 inscritos, aperte `sorteio`. O programa sorteia, manda a cada um o Reino e um código e anuncia a
   impressão digital do sorteio. Com 5 jogadores, Portugal fica neutro; com 4, a partida usa o mapa reduzido.
3. **Cadastro:** cada jogador cria um Gmail novo para o seu Reino e manda o código dessa conta. A Central é avisada quando todos
   tiverem feito isso.
4. **Início:** combine o dia com o grupo e aperte `iniciar`, com a data do primeiro prazo se quiser.
5. **Fim:** o e-mail final traz a classificação, os Tesouros e as Transferências, quem era quem e a linha para conferir a
   impressão digital do sorteio.

## 8. A ONU

Ninguém aperta botão nem abre caixa de e-mail. O jogador manda o pedido ao Gmail do jogo com o assunto `ONU: título`, no modelo da página
`documentos/instrucao_onu.html`, e o programa faz o resto:

1. Confere o pedido, cobra a caução e avisa todos os Reinos, sem o relato nem as provas.
2. Conta os votos dos Reinos de fora (24 horas, SIM ou NÃO por resposta ao aviso).
3. Manda o relato e as provas ao acusado, que tem 48 horas para se defender.
4. Sorteia, em segredo, um Reino de fora e manda a ele o texto pronto para colar no Claude. Sem resposta em 48 horas, sorteia outro.
5. Lê a linha `RESULTADO` da resposta, aplica a pena e manda a decisão e o dossiê a todos os Reinos.

Se a Central for ofendida nessa função, ela pede do `CENTRAL_EMAIL`, e não do e-mail do seu Reino. Se for acusada, é nele que recebe o caso
e por ele que se defende. As fotos são reencaminhadas com nome trocado e sem os metadados, mas o que aparece na imagem é
responsabilidade de quem manda. Prazos e valores: bloco `onu` de `regras/parametros.yaml`. Instrução: `regras/instrucao_onu.txt`.

## O que acontece a cada hora

1. Lê no Gmail do jogo, inclusive no spam, as mensagens chegadas desde o início da fase.
2. Responde a cada Reino, em particular, como cada ordem foi lida, se vale e quais unidades ficaram sem ordem.
3. Cerca de 24 horas antes do prazo, ou 8 horas nas fases de 1 dia, avisa quem ainda não mandou ordens.
4. Vencido o prazo, ou com todos os Reinos prontos, resolve a fase com a última mensagem de ordens de cada Reino.
5. Grava a partida no repositório e publica a página; só então envia os e-mails.

## Se algo der errado

| Sinal | O que fazer |
|---|---|
| Execução vermelha com "o Gmail recusou a entrada" | A senha de app deixou de valer (trocar a senha da conta cancela). Crie outra e atualize `GMAIL_SENHA_APP`. Na primeira vez, o Google também pode bloquear o acesso: entre no Gmail do jogo e confirme a atividade em Segurança |
| "N na fila para a próxima hora" | O Gmail falhou no envio. A partida já está gravada, e os e-mails saem na hora seguinte |
| Execução vermelha com "ERRO ... em arquivo.py" | Falha do programa. Nada foi gravado nem enviado. Copie a linha e mande ao Claude |
| Execução `pagina` vermelha | Falta escolher GitHub Actions em Settings > Pages (seção 2, item 4) |
| Resultado errado já publicado | Corrija a tabela ou o programa e use `voltar_fase` |
| Alguém diz que não recebeu a conferência | A mensagem não saiu do Gmail do Reino, ou caiu no spam dele |
| Rotina parada | O GitHub desliga rotinas agendadas depois de 60 dias sem movimento no repositório. Reative em Actions > turno |

## Garantias e limites

- O cofre (`partida/cofre.bin`) é público, mas sem a chave não revela Tesouro, Transferências, ordens nem e-mails.
- O registro das execuções também é público, e a rotina não imprime nada sigiloso nele, nem quando dá erro.
- Como dona do repositório, a Central conseguiria alterar o código para revelar os dados. Essa alteração ficaria visível a todos no
  histórico público.
- Ordens forjadas: mensagem que o Gmail marca como falsificada é descartada, e a conferência vai sempre para o e-mail cadastrado
  do Reino.
- O GitHub pode atrasar a rotina em alguns minutos. Vale a hora de chegada no Gmail, e não a hora em que a rotina roda.
- O formulário e o simulador rodam no aparelho de cada jogador. Na primeira vez baixam cerca de 6 MB, e precisam de um navegador de
  2023 em diante.
- Toda mudança no programa ou nas tabelas roda os testes sozinha (workflow `testes`). Se ficar vermelho, não siga a partida antes
  de corrigir.
