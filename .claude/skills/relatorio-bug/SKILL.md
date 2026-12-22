---
name: relatorio-bug
description: Formato padronizado de relatórios de bug do pipeline de correção (Problema, Causa, Risco), com caminhos de arquivo e diretórios onde o problema foi encontrado. Use ao escrever o relatório de análise (Analista) ou o relatório de log da correção (Engenheiro), e ao ler esses relatórios.
---

# Relatório de bug padronizado

Estes relatórios são lidos por outros agentes (Planejador, Crítico, Engenheiro) e por pessoas.
Para que qualquer IA consiga interpretá-los sem ambiguidade, **siga o modelo literalmente**:
mesmo cabeçalho YAML, mesmas seções, na mesma ordem, sem omitir nenhuma. Os títulos são os do
modelo; só no relatório de log (variante B) eles são traduzidos para o idioma do usuário (regra 7).
Se uma informação não existir, escreva `Não identificado` e explique o porquê; nunca apague a seção.

Há duas variantes:

| Variante | Quem escreve | Arquivo |
|---|---|---|
| A. Relatório de análise | Analista | `<execução>/relatorio_analise.md` |
| B. Relatório de log | Engenheiro (somente no modo código) | `<execução>/log_engenheiro.md` |

## Regras de escrita (valem para as duas variantes)

1. **Caminhos sempre relativos à raiz do projeto**, com `/`, no formato `caminho/arquivo.ext:linha`
   ou `caminho/arquivo.ext:inicio-fim`. Ex.: `src/pagamentos/calculo.py:42-51`. Diretórios terminam em `/`.
2. Cite a **função/classe/método** junto do caminho: `src/api/rotas.py:88` (função `criar_pedido`).
3. Cada afirmação técnica é marcada como **[FATO]** (verificado no código, em teste ou saída de comando)
   ou **[HIPÓTESE]** (inferência ainda não confirmada). Nunca apresente hipótese como fato.
4. Trechos de código: no máximo ~15 linhas por trecho, com o caminho e as linhas em cima do bloco.
5. Seja completo, mas direto: frases curtas, listas numeradas para cadeias de causa e efeito.
6. Severidade usa exatamente uma destas palavras: `critica`, `alta`, `media`, `baixa`.
   - `critica`: perda/corrupção de dados, falha de segurança, sistema fora do ar.
   - `alta`: funcionalidade principal quebrada sem contorno.
   - `media`: funcionalidade quebrada com contorno, ou erro em caso de borda relevante.
   - `baixa`: problema cosmético ou de impacto mínimo.
7. **Idioma:**
   - Variante A (interna, lida por outros agentes): em português.
   - Variante B (entrega ao usuário): no idioma de `<execução>/idioma.txt`, que é o idioma do relato
     original. Traduza também os títulos de seção e os rótulos em negrito do modelo, mantendo a mesma
     ordem e o mesmo significado (ex.: em inglês, `## Problem`, `## Cause`, `## Risk`, `**Summary for the database:**`).
   - Em qualquer variante ficam como estão: as chaves e os valores fixos do cabeçalho YAML
     (`tipo`, `severidade: alta`, `resultado_testes: passou`), caminhos e nomes de código
     (variáveis, funções, comandos, mensagens de erro).

---

## Variante A: relatório de análise

~~~markdown
---
tipo: relatorio_analise
execucao: <id da execução>
data: <AAAA-MM-DD HH:MM>
titulo: <resumo do bug em uma linha>
severidade: <critica|alta|media|baixa>
confianca_causa: <alta|media|baixa>
diretorios_envolvidos:
  - <dir/>
arquivos_afetados:
  - caminho: <caminho/arquivo.ext>
    linhas: "<inicio-fim>"
    papel: <origem|propagacao|sintoma>
---

# Relatório de análise: <titulo>

## Problema

**Relato original:**
> <texto do usuário, sem alterações>

**Comportamento observado:** <o que acontece>

**Comportamento esperado:** <o que deveria acontecer>

**Onde se manifesta:** `<caminho:linha>` (função `<nome>`)

**Como reproduzir:**
1. <passo ou comando>
2. <...>
Resultado da reprodução: <reproduzido | não reproduzido | não executado> — <saída relevante>

## Causa

**Causa raiz:** <1–2 frases objetivas>

**Localização da causa:** `<caminho:linha>` (função `<nome>`)

**Cadeia de eventos:**
1. [FATO] `<caminho:linha>` — <o que acontece aqui>
2. [FATO] `<caminho:linha>` — <como o erro se propaga>
3. [HIPÓTESE] <...>

**Evidências:**
`<caminho:inicio-fim>`
```<linguagem>
<trecho de código relevante>
```
<saídas de teste, logs, mensagens de erro>

**Diretórios e arquivos envolvidos:**
| Caminho | Papel | Observação |
|---|---|---|
| `<caminho/arquivo.ext:linhas>` | origem | <...> |
| `<caminho/arquivo.ext:linhas>` | propagação | <...> |
| `<caminho/arquivo.ext:linhas>` | sintoma | <...> |

## Risco

**Severidade:** <critica|alta|media|baixa> — <justificativa>

**Impacto atual:** <quem/o que é afetado, em que condições, frequência>

**Risco de não corrigir:** <consequências se o bug permanecer>

**Pontos sensíveis para a correção:** o que pode quebrar ao mexer na causa
- `<caminho:linha>` — <chamador / contrato / formato de dados / integração que depende do comportamento atual>

**Locais com o mesmo padrão de defeito:** <outros `caminho:linha` com o mesmo erro, ou "Nenhum encontrado">

## Informações em aberto
- <dúvidas, hipóteses não confirmadas, dados que faltaram; ou "Nenhuma">
~~~

---

## Variante B: relatório de log (Engenheiro)

Gerado **somente quando o Engenheiro altera código**. No modo "apenas prompt" este relatório não é gerado.
As seções Problema, Causa, Risco e Solução têm um campo **Resumo para o banco**: texto curto
(até ~500 caracteres, sem Markdown) que é exatamente o que vai para `registrar_alteracoes`.

O modelo abaixo está em português. **Escreva o relatório no idioma da entrega** (regra 7),
incluindo títulos e rótulos; só o cabeçalho YAML permanece igual ao modelo.

~~~markdown
---
tipo: relatorio_log
execucao: <id da execução>
idioma: <código de idioma.txt, ex.: pt-BR, en, es>
data: <AAAA-MM-DD HH:MM>
titulo: <resumo do bug em uma linha>
severidade: <critica|alta|media|baixa>
plano_aprovado: <plano_vN.md>
rodadas_critica: <N>
resultado_testes: <passou|falhou>
arquivos_alterados:
  - <caminho/arquivo.ext>
registro_banco_id: <id retornado por registrar_alteracoes>
---

# Relatório de log: <titulo>

## Problema
<descrição do problema encontrado, com `caminho:linha` onde se manifestava>

**Resumo para o banco:** <texto curto>

## Causa
<causa raiz, com `caminho:linha`>

**Resumo para o banco:** <texto curto>

## Risco
<severidade, impacto que existia e riscos residuais após a correção>

**Resumo para o banco:** <texto curto>

## Medidas tomadas
1. Análise: <resumo do relatório do Analista>
2. Planejamento: <plano_vN aprovado após N rodadas; principais pontos levantados pelo Crítico>
3. Implementação: <o que foi feito, em ordem>
4. Desvios do plano: <ajustes feitos e por quê, ou "Nenhum">

## Solução
| Arquivo | Linhas | Alteração |
|---|---|---|
| `<caminho/arquivo.ext>` | `<inicio-fim>` | <o que mudou e por quê> |

Testes criados/alterados: <`caminho/teste.ext` — o que cobre, ou "Nenhum">

**Resumo para o banco:** <texto curto>

## Validação
- Comando: `python .claude/hooks/rodar_testes.py`
- Resultado: <passou|falhou> — <n testes, observações>
~~~
