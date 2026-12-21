# The supplement format (`pullschema/complemento-doc`)

The supplement is what you decide to say; Pull Schema decides where and whether it goes in.
List only what has something to add — a table or column you leave out stays as it is.

The format's keys and fixed values are in Portuguese, because that is the contract Pull Schema
reads. Keep them exactly as written here; the texts you write go in the model's base language.

| key | means |
|---|---|
| `tabelas` / `tabela` | tables / table (views go here too) |
| `colunas` / `coluna` | columns / column |
| `descricao` | description |
| `acao` | action: `preencher` fill · `complementar` add · `corrigir` correct · `manter` keep |
| `texto` / `texto_atual` | new text / current text |
| `valores` / `valor` / `significado` | accepted values / value / meaning |
| `nome_logico` | logical name |
| `dados_pessoais` / `classe` / `finalidade` | personal data / class / purpose |
| `confianca` | confidence: `alta` high · `media` medium · `baixa` low |
| `evidencias` | evidence |
| `achados` / `tipo` | findings / type |
| `modelo` / `fonte` | model / source |

Version `1` has `tabelas` and `achados`. Through the connector, write `1`.

## Structure

```json
{
  "formato": "pullschema/complemento-doc",
  "versao": 1,
  "modelo": "the model's name, as the sheet shows it (cross-check)",
  "fonte": "the repository read and, if any, the commit — e.g. sales-service @ 4f2a91c",
  "tabelas": [
    {
      "tabela": "orders",
      "owner": null,
      "confianca": "alta",
      "descricao": { "acao": "complementar", "texto": "…" },
      "nome_logico": "Sales order",
      "evidencias": ["src/Orders/OrderService.php:88"],
      "colunas": [
        {
          "coluna": "status",
          "confianca": "alta",
          "descricao": { "acao": "complementar", "texto": "Changes only through the approval screen and the nightly cancellation job." },
          "valores": [
            { "valor": "1", "significado": "open, awaiting approval" },
            { "valor": "2", "significado": "approved and sent to billing" },
            { "valor": "9", "significado": "cancelled by the customer" }
          ],
          "nome_logico": "Order status",
          "evidencias": ["src/Orders/Status.php:5-12", "src/Orders/CancelJob.php:40"]
        },
        {
          "coluna": "buyer_tax_id",
          "confianca": "alta",
          "descricao": { "acao": "preencher", "texto": "Tax ID of the buyer, digits only; required to issue the invoice." },
          "dados_pessoais": { "classe": "identificador", "finalidade": "issuing the invoice" },
          "evidencias": ["src/Billing/InvoiceService.php:120"]
        },
        {
          "coluna": "total_amount",
          "confianca": "alta",
          "descricao": {
            "acao": "corrigir",
            "texto_atual": "Order total including shipping.",
            "texto": "Sum of the items after discount, WITHOUT shipping — shipping is in shipping_amount and is added only on the invoice."
          },
          "evidencias": ["src/Orders/Totals.php:31"]
        }
      ]
    }
  ],
  "achados": [
    { "tipo": "fk_implicita", "tabela": "orders", "coluna": "seller_id",
      "texto": "Every query joins it with users.id; the database declares no foreign key.",
      "evidencias": ["src/Reports/Sales.php:57"] },
    { "tipo": "divergencia", "tabela": "orders", "coluna": "status",
      "texto": "Value 5 is in the database CHECK but no code writes or tests 5." },
    { "tipo": "candidato_check", "tabela": "orders", "coluna": "status",
      "texto": "The code only writes 1, 2 and 9: a validation rule with these values would protect the database." }
  ]
}
```

## Fields

| field | where | required | rule |
|---|---|---|---|
| `formato` | root | yes | always `pullschema/complemento-doc` |
| `versao` | root | yes | `1` |
| `modelo` | root | no | model name; Pull Schema warns if it does not match |
| `fonte` | root | no | what was read; recorded with the write |
| `tabela` | table | yes | **physical** name, as on the sheet; views go here too |
| `owner` | table | no | only when there are tables with the same name under different owners |
| `coluna` | column | yes | **physical** name |
| `descricao.acao` | both | — | `preencher` · `complementar` · `corrigir` · `manter` |
| `descricao.texto` | both | — | the new text (fill/correct) or the paragraph to add (add) |
| `descricao.texto_atual` | both | with `corrigir` | the description as it is on the sheet; if it changed before the write, the correction does not go in |
| `valores` | column | no | list of `{valor, significado}`; becomes "Accepted values: …" |
| `nome_logico` | both | no | goes in only where the logical name still equals the physical one |
| `dados_pessoais.classe` | column | no | `nenhum` · `identificador` · `quase_identificador` · `sensivel` · `financeiro` · `segredo_negocio` |
| `dados_pessoais.finalidade` | column | no | what the system uses the data for (up to 500 characters) |
| `confianca` | both | recommended | `alta` · `media` · `baixa` (missing = `media`) |
| `evidencias` | both | recommended | `file:line` or `file:line-line` |
| `achados[].tipo` | root | yes | `fk_implicita` · `divergencia` · `candidato_check` · `coluna_sem_uso` · `segredo` · `outro` |

Names: Pull Schema matches a name ignoring spaces at the ends (some databases have a column
named `nCdNcmPai ` — with a trailing space, from the DDL) and, on SQL Server, ignoring case.
Copy the name from the sheet anyway: what gets written always uses the model's name.

## Choosing the action

- Empty description → `preencher`. Filling **only writes into an empty field**: if the field already has text, nothing goes in and the item becomes a proposal — use `complementar`. The text will be the whole description, so the **first sentence says what the column is** ("Status of the run."); the rule comes after. A text that starts with the rule ("A run in sampling that fails stays in sampling…") only makes sense as an addition to something that already exists.
- The description exists and is right, and the code adds something → `complementar` with **only what is new**. Do not repeat what is already there in other words: Pull Schema joins the two texts, and repetition looks bad in a dictionary.
- The description exists and is right, and the code adds nothing → do not list the column.
- The description exists and the code proves it wrong → `corrigir`, with `texto_atual` copied from the sheet and the evidence. Over text written by AI the correction goes in; over the DBA's text, never — it waits for their review. If only part is wrong, `texto` is the whole description already corrected (keeping the rest of what the DBA wrote).
- A description that is too generic ("Stores the status") and the code says what it is → `complementar` (the DBA decides later whether to trim it); `corrigir` is for errors, not for style.

An "Accepted values:" line goes in once: if the description already has a line with that label
and it is different from yours, Pull Schema does not replace it — it becomes a proposal for the DBA.

## Length

Column description: one to three sentences, plus the values line. Table description: up to a short paragraph. Past ~600 characters it is probably a system manual, not a dictionary — the detail goes into the findings or stays out.
