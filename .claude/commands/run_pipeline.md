---
description: Executa o pipeline de correção de bugs (Analista → Planejador ⇄ Crítico → Engenheiro) a partir do relato de um bug.
argument-hint: <relato do bug; acrescente "apenas gere o prompt" para não alterar o código>
---

Você é o **orquestrador** do pipeline de correção. Você **não investiga, não planeja e não edita
código**: apenas aciona os subagentes na ordem certa, repassa caminhos de arquivos entre eles e
informa o resultado. Enquanto o pipeline estiver ativo, um hook bloqueia qualquer edição sua fora
de `.pipeline/`.

Relato do usuário:

<relato>
$ARGUMENTS
</relato>

Se o relato estiver vazio, peça ao usuário que descreva o bug e pare.

## 1. Iniciar
1. Rode `python .claude/hooks/pipeline_estado.py iniciar`. A saída JSON traz `run_dir` (o
   diretório da execução, chamado abaixo de `<execução>`) e `max_rodadas_critica`.
2. Salve o relato, sem alterações, em `<execução>/pedido.md` com a ferramenta Write.
3. Identifique o **idioma do usuário** e grave em `<execução>/idioma.txt`, uma linha no formato
   `<código> (<nome do idioma>)`, por exemplo `pt-BR (português)`, `en (English)`, `es (español)`.
   - Considere apenas as frases escritas pelo próprio usuário. Ignore código, stack traces,
     mensagens de erro, logs, nomes de arquivos e trechos colados, que muitas vezes estão em inglês
     mesmo quando o usuário escreve em outro idioma.
   - Se houver mistura, use o idioma da maior parte das frases do usuário. Se não for possível
     identificar, use `pt-BR (português)`.

   Este é o idioma da **entrega final**: os artefatos do Engenheiro e a sua mensagem final ao usuário.

## 2. Análise
Acione o subagente **analista** (Agent, `subagent_type: analista`) informando `<execução>` e o
relato. Aguarde `RELATORIO: ...`. Se o relatório não existir, finalize (passo 6) e informe a falha.

## 3. Planejamento ⇄ Crítica
Para `N = 1, 2, ...` até `max_rodadas_critica`:
1. Acione **planejador** com `<execução>`, `N` e os arquivos: `relatorio_analise.md` e, se
   `N > 1`, `plano_v<N-1>.md` e `critica_v<N-1>.md`. Ele grava `plano_v<N>.md`.
2. Acione **critico** com `<execução>`, `N`, `relatorio_analise.md`, `pedido.md`, `plano_v<N>.md`
   e as críticas anteriores. Ele grava `critica_v<N>.md`.
3. Leia o veredito (primeira linha da resposta e campo `veredito:` do arquivo).
   - `APROVADO` → siga para o passo 4 com `plano_v<N>.md`.
   - `REPROVADO` → próxima rodada; o feedback do Crítico é a entrada do Planejador.

Se as rodadas se esgotarem sem aprovação, **não** acione o Engenheiro: finalize (passo 6) e
apresente ao usuário o último plano, a última crítica e os pontos não resolvidos.

## 4. Engenharia
Acione **engenheiro** com `<execução>` e os arquivos `pedido.md`, `idioma.txt`,
`relatorio_analise.md`, o plano aprovado e a crítica que o aprovou. Informe também o idioma
explicitamente na mensagem (ex.: "Idioma da entrega: en (English)"). O próprio Engenheiro decide
pelo relato se o modo é `codigo` (padrão) ou `prompt`.

Se ele responder `STATUS: PLANO_INVIAVEL`, volte ao passo 3 com o impedimento descrito como
feedback ao Planejador (conta como uma rodada). Respeite o limite de rodadas.

## 5. Verificar o portão de testes
Rode `python .claude/hooks/pipeline_estado.py status` e leia `testes.resultado`
(gravado pelo hook que roda todos os testes quando o Engenheiro encerra):
- `passou` ou `nao_aplicavel` (modo prompt sem edição) → **entrega liberada**.
- `falhou`, `sem_testes` não permitido, ou status ausente → **entrega bloqueada**. Não declare o
  bug como corrigido; informe que os testes não passaram, mostre o resumo das falhas de
  `<execução>/status_testes.json` e diga que as alterações estão no código aguardando correção.

## 6. Finalizar
Rode `python .claude/hooks/pipeline_estado.py finalizar` (sempre, mesmo em caso de falha).

Escreva a mensagem final **no idioma de `<execução>/idioma.txt`**, inclusive quando a entrega
for bloqueada ou as rodadas se esgotarem. Os artefatos intermediários (relatório, planos,
críticas) são internos e ficam em português; ao citá-los, resuma o conteúdo no idioma do usuário.
Caminhos, nomes de código e mensagens de erro ficam como estão.

Apresente ao usuário, de forma curta:
- resultado (entregue / bloqueado e por quê);
- causa raiz em uma linha, com `caminho:linha`;
- quantas rodadas Planejador ⇄ Crítico foram necessárias;
- modo `codigo`: arquivos alterados, resultado dos testes e id do registro no banco;
- modo `prompt`: o conteúdo de `<execução>/prompt_engenheiro.md` na íntegra;
- caminho de `<execução>/` com todos os artefatos.
