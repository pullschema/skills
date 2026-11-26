# Formato do `complemento.json`

O complemento é o que você decide dizer; `aplicar.py` decide onde e se entra.
Liste só o que tem algo a acrescentar — tabela ou coluna ausente fica como está.

## Estrutura

```json
{
  "formato": "pullschema/complemento-doc",
  "versao": 1,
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
| `versao` | raiz | sim | `1` |
| `modelo` | raiz | não | nome do modelo; o script avisa se não bater com o arquivo |
| `fonte` | raiz | não | o que foi lido; vai para o cabeçalho do relatório |
| `tabela` | tabela | sim | nome **físico**, exatamente como na ficha |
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
| `achados[].tipo` | raiz | sim | `fk_implicita` · `divergencia` · `candidato_check` · `coluna_sem_uso` · `segredo` · `outro` |

## Escolhendo a ação

- Descrição vazia → `preencher`. O texto vai ser a descrição inteira, então a **primeira frase diz o que a coluna é** ("Situação da corrida."); a regra vem depois. Um texto que começa pela regra ("Uma corrida em amostra que falha continua em amostra…") só faz sentido como complemento de algo que já existe.
- Descrição existe e está certa, e o código acrescenta → `complementar` com **só o que é novo**. Não repita o que já está lá com outras palavras: o script junta os dois textos, e repetição fica feia no dicionário.
- Descrição existe e está certa, e o código não acrescenta → não liste a coluna.
- Descrição existe e o código prova que está errada → `corrigir`, com `texto_atual` copiado da ficha e a evidência. Se só uma parte está errada, o `texto` é a descrição inteira já corrigida (preservando o resto do que o DBA escreveu).
- Descrição genérica demais ("Armazena o status") e o código diz o que é → `complementar` (o DBA decide depois se enxuga); `corrigir` é para erro, não para estilo.

## Tamanho

Descrição de coluna: uma a três frases, mais a linha de valores. Descrição de tabela: até um parágrafo curto. Passou de ~600 caracteres, provavelmente é manual de sistema e não dicionário — o detalhe vai para os achados ou fica de fora.
