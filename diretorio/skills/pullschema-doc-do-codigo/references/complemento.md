# Formato do `complemento.json`

O complemento é o que você decide dizer; o Pull Schema decide onde e se entra.
Liste só o que tem algo a acrescentar — tabela, coluna ou rotina ausente fica como está.

Versões: a `1` tem `tabelas` (e as views, que entram em `tabelas` como uma tabela) e
`achados`; a `2` acrescenta `rotinas` (procedure, function e trigger). Escreva `2`
quando houver rotinas; um complemento `1` continua aceito.

## Estrutura

```json
{
  "formato": "pullschema/complemento-doc",
  "versao": 2,
  "modelo": "nome do modelo, como está no arquivo (conferência)",
  "fonte": "repositório lido e, se houver, o commit — ex.: git@…/vendas.git @ 4f2a91c",
  "tabelas": [
    {
      "tabela": "pedido",
      "owner": null,
      "confianca": "alta",
      "descricao": { "acao": "complementar", "texto": "…" },
      "nome_logico": "Pedido de venda",
      "evidencias": ["src/Pedido/PedidoService.php:88"],
      "colunas": [
        {
          "coluna": "status",
          "confianca": "alta",
          "descricao": { "acao": "complementar", "texto": "Muda só pela tela de aprovação e pela rotina noturna de cancelamento." },
          "valores": [
            { "valor": "1", "significado": "aberto, aguardando aprovação" },
            { "valor": "2", "significado": "aprovado e enviado ao faturamento" },
            { "valor": "9", "significado": "cancelado pelo cliente" }
          ],
          "nome_logico": "Situação do pedido",
          "evidencias": ["src/Pedido/Status.php:5-12", "src/Pedido/CancelaJob.php:40"]
        },
        {
          "coluna": "cpf_comprador",
          "confianca": "alta",
          "descricao": { "acao": "preencher", "texto": "CPF de quem fez a compra, só dígitos; obrigatório para emitir a nota." },
          "dados_pessoais": { "classe": "identificador", "finalidade": "emissão da nota fiscal" },
          "evidencias": ["src/Fiscal/NotaService.php:120"]
        },
        {
          "coluna": "valor_total",
          "confianca": "alta",
          "descricao": {
            "acao": "corrigir",
            "texto_atual": "Valor total do pedido com frete.",
            "texto": "Soma dos itens com desconto, SEM o frete — o frete fica em valor_frete e é somado só na nota."
          },
          "evidencias": ["src/Pedido/Totalizador.php:31"]
        }
      ]
    }
  ],
  "rotinas": [
    {
      "rotina": "p_fecha_pedido",
      "tipo": "procedure",
      "owner": "dbo",
      "confianca": "alta",
      "descricao": { "acao": "preencher", "texto": "Fecha o pedido aprovado: baixa o estoque e gera o título a receber." },
      "parametros": [
        { "nome": "@nCdPedido", "descricao": "pedido a fechar; precisa estar na situação 2" },
        { "nome": "@bFlSimula", "descricao": "1 = só calcula, sem gravar" }
      ],
      "le": ["PEDIDO", "ITEM_PEDIDO"],
      "grava": ["ESTOQUE_MOVIMENTO", "TITULO_RECEBER"],
      "evidencias": ["corpo da procedure, linhas 12-40", "src/Pedido/FechaService.cs:88"]
    },
    {
      "rotina": "fn_extenso",
      "tipo": "function",
      "descricao": { "acao": "complementar", "texto": "Usada na impressão do contrato e do recibo." },
      "retorno": "o valor por extenso, em reais",
      "evidencias": ["src/Contrato/Impressao.cs:51"]
    },
    {
      "rotina": "trg_pedido_upd",
      "tipo": "trigger",
      "descricao": { "acao": "corrigir", "texto_atual": "Atualiza o pedido.",
                     "texto": "Depois de UPDATE em PEDIDO, quando a situação muda para 9 (cancelado), grava o pedido na fila de estorno." },
      "grava": ["FILA_ESTORNO"],
      "evidencias": ["corpo do trigger, linhas 3-9"]
    }
  ],
  "achados": [
    { "tipo": "fk_implicita", "tabela": "pedido", "coluna": "vendedor_id",
      "texto": "O código junta com usuario.id em todas as consultas; o banco não declara a FK.",
      "evidencias": ["src/Relatorios/Vendas.php:57"] },
    { "tipo": "divergencia", "tabela": "pedido", "coluna": "status",
      "texto": "O valor 5 aparece no CHECK do banco mas nenhum ponto do código grava nem testa 5." },
    { "tipo": "candidato_check", "tabela": "pedido", "coluna": "status",
      "texto": "O código só grava 1, 2 e 9: uma regra de validação com esses valores protegeria o banco." }
  ]
}
```

## Campos

| campo | onde | obrigatório | regra |
|---|---|---|---|
| `formato` | raiz | sim | sempre `pullschema/complemento-doc` |
| `versao` | raiz | sim | `1` (tabelas) ou `2` (tabelas e rotinas) |
| `modelo` | raiz | não | nome do modelo; o Pull Schema avisa se não bater com o modelo |
| `fonte` | raiz | não | o que foi lido; fica registrado com a gravação |
| `tabela` | tabela | sim | nome **físico**, como na ficha; view também vai aqui |
| `owner` | tabela | não | só quando há homônimas em owners diferentes |
| `coluna` | coluna | sim | nome **físico** |
| `descricao.acao` | ambos | — | `preencher` · `complementar` · `corrigir` · `manter` |
| `descricao.texto` | ambos | — | o texto novo (preencher/corrigir) ou o parágrafo a acrescentar (complementar) |
| `descricao.texto_atual` | ambos | em `corrigir` | a descrição como está na ficha; se mudou até a aplicação, a correção não entra |
| `valores` | coluna | não | lista de `{valor, significado}`; vira "Valores aceitos: …" |
| `nome_logico` | ambos | não | entra só onde o lógico ainda é igual ao físico |
| `dados_pessoais.classe` | coluna | não | `nenhum` · `identificador` · `quase_identificador` · `sensivel` · `financeiro` · `segredo_negocio` |
| `dados_pessoais.finalidade` | coluna | não | para que o sistema usa o dado (até 500 caracteres) |
| `confianca` | ambos | recomendado | `alta` · `media` · `baixa` (ausente = `media`) |
| `evidencias` | ambos | recomendado | `arquivo:linha` ou `arquivo:linha-linha` |
| `rotina` | rotina | sim | nome da procedure, function ou trigger, como na ficha |
| `tipo` | rotina | sim | `procedure` · `function` · `trigger` |
| `owner` | rotina | não | o schema; sem ele, casa a primeira rotina daquele tipo e nome. Rotina sem owner no modelo aceita o owner citado (`dbo` implícito) |
| `parametros` | rotina | não | lista de `{nome, descricao}`; vira "Parâmetros: @a = …; @b = …." |
| `retorno` | rotina | não | o que a function devolve, em palavras; vira "Retorna: …." |
| `le` / `grava` | rotina | não | listas de nomes físicos de tabela; viram "Lê: …." e "Grava: …." |
| `achados[].tipo` | raiz | sim | `fk_implicita` · `divergencia` · `candidato_check` · `coluna_sem_uso` · `segredo` · `outro` |

Nomes: o Pull Schema casa o nome sem olhar espaço nas pontas (há bancos com coluna
`nCdNcmPai ` — espaço no fim, vindo do DDL) e, no SQL Server, sem olhar maiúsculas.
Copie o nome da ficha mesmo assim: o que se grava é sempre o nome do modelo.

## Escolhendo a ação

- Descrição vazia → `preencher`. Preencher **só escreve em campo vazio**: se o campo já tem texto, nada entra e o item vira proposta — use `complementar`. O texto vai ser a descrição inteira, então a **primeira frase diz o que a coluna é** ("Situação da corrida."); a regra vem depois. Um texto que começa pela regra ("Uma corrida em amostra que falha continua em amostra…") só faz sentido como complemento de algo que já existe.
- Descrição existe e está certa, e o código acrescenta → `complementar` com **só o que é novo**. Não repita o que já está lá com outras palavras: o Pull Schema junta os dois textos, e repetição fica feia no dicionário.
- Descrição existe e está certa, e o código não acrescenta → não liste a coluna.
- Descrição existe e o código prova que está errada → `corrigir`, com `texto_atual` copiado da ficha e a evidência. Se a ficha marca o texto como escrito por IA ("— corrigível", ou `desc. de IA` na coluna), a correção entra sem o DBA marcar; o texto do DBA, nunca. O modelo guarda isso em `description_origin` (`dba`, `ia`, `agente`; sem o campo, desconhecida e protegida), e o que o agente escreve passa a ser `agente` — salvo um parágrafo acrescentado a um texto do DBA, que continua do DBA. Se só uma parte está errada, o `texto` é a descrição inteira já corrigida (preservando o resto do que o DBA escreveu).
- Descrição genérica demais ("Armazena o status") e o código diz o que é → `complementar` (o DBA decide depois se enxuga); `corrigir` é para erro, não para estilo.

As linhas rotuladas das rotinas (e os "Valores aceitos:" das colunas) entram uma vez só: se a
descrição já tem uma linha com aquele rótulo e ela é diferente da sua, o Pull Schema não troca —
vira proposta para o DBA.

## Tamanho

Descrição de coluna: uma a três frases, mais a linha de valores. Descrição de tabela: até um parágrafo curto. Passou de ~600 caracteres, provavelmente é manual de sistema e não dicionário — o detalhe vai para os achados ou fica de fora.
