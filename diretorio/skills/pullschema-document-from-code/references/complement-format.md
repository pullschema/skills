# The supplement format (`pullschema/doc-supplement`)

The supplement is what you decide to say; Pull Schema decides where and whether it goes in.
List only what has something to add — a table or column you leave out stays as it is.

Through the connector, write version `1`: `tables` (views go in `tables`, like a table) and `findings`.

The older Portuguese form of this format (`"formato": "pullschema/complemento-doc"`, with keys
such as `tabelas`, `descricao`, `acao: preencher`) is still accepted everywhere and means the same.

## Structure

```json
{
  "format": "pullschema/doc-supplement",
  "version": 1,
  "model": "the model's name, as in the file (cross-check)",
  "source": "the repository read and, if any, the commit — e.g. sales-service @ 4f2a91c",
  "tables": [
    {
      "table": "orders",
      "owner": null,
      "confidence": "high",
      "description": { "action": "append", "text": "…" },
      "logical_name": "Sales order",
      "evidence": ["src/Orders/OrderService.php:88"],
      "columns": [
        {
          "column": "status",
          "confidence": "high",
          "description": { "action": "append", "text": "Changes only through the approval screen and the nightly cancellation job." },
          "values": [
            { "value": "1", "meaning": "open, awaiting approval" },
            { "value": "2", "meaning": "approved and sent to billing" },
            { "value": "9", "meaning": "cancelled by the customer" }
          ],
          "logical_name": "Order status",
          "evidence": ["src/Orders/Status.php:5-12", "src/Orders/CancelJob.php:40"]
        },
        {
          "column": "buyer_tax_id",
          "confidence": "high",
          "description": { "action": "fill", "text": "Tax ID of the buyer, digits only; required to issue the invoice." },
          "personal_data": { "class": "identifier", "purpose": "issuing the invoice" },
          "evidence": ["src/Billing/InvoiceService.php:120"]
        },
        {
          "column": "total_amount",
          "confidence": "high",
          "description": {
            "action": "correct",
            "current_text": "Order total including shipping.",
            "text": "Sum of the items after discount, WITHOUT shipping — shipping is in shipping_amount and is added only on the invoice."
          },
          "evidence": ["src/Orders/Totals.php:31"]
        }
      ]
    }
  ],
  "findings": [
    { "type": "implicit_fk", "table": "orders", "column": "seller_id",
      "text": "Every query joins it with users.id; the database declares no foreign key.",
      "evidence": ["src/Reports/Sales.php:57"] },
    { "type": "divergence", "table": "orders", "column": "status",
      "text": "Value 5 is in the database CHECK but no code writes or tests 5." },
    { "type": "check_candidate", "table": "orders", "column": "status",
      "text": "The code only writes 1, 2 and 9: a validation rule with these values would protect the database." }
  ]
}
```

## Fields

| field | where | required | rule |
|---|---|---|---|
| `format` | root | yes | always `pullschema/doc-supplement` |
| `version` | root | yes | `1` |
| `model` | root | no | model name; you are warned if it does not match the model |
| `source` | root | no | what was read; recorded with the write |
| `table` | table | yes | **physical** name, as on the sheet; views go here too |
| `owner` | table | no | only when there are tables with the same name under different owners |
| `column` | column | yes | **physical** name |
| `description.action` | both | — | `fill` · `append` · `correct` · `keep` |
| `description.text` | both | — | the new text (fill/correct) or the paragraph to add (append) |
| `description.current_text` | both | with `correct` | the description as it is on the sheet; if it changed before the write, the correction does not go in |
| `values` | column | no | list of `{value, meaning}`; becomes "Valores aceitos: …" |
| `logical_name` | table, column | no | goes in only where the logical name still equals the physical one |
| `personal_data.class` | column | no | `none` · `identifier` · `quasi_identifier` · `sensitive` · `financial` · `trade_secret` |
| `personal_data.purpose` | column | no | what the system uses the data for (up to 500 characters) |
| `confidence` | both | recommended | `high` · `medium` · `low` (missing = `medium`) |
| `evidence` | both | recommended | `file:line` or `file:line-line` |
| `findings[].type` | root | yes | `implicit_fk` · `divergence` · `check_candidate` · `unused_column` · `secret` · `other` |

The "Valores aceitos:" line is written with this exact label today, whatever the model's language.

Names: a name matches ignoring spaces at the ends (some databases have a column named
`nCdNcmPai ` — with a trailing space, from the DDL) and, on SQL Server, ignoring case.
Copy the name from the sheet anyway: what gets written always uses the model's name.

## Choosing the action

- Empty description → `fill`. Filling **only writes into an empty field**: if the field already has text, nothing goes in and the item becomes a proposal — use `append`. The text will be the whole description, so the **first sentence says what the column is** ("Status of the run."); the rule comes after. A text that starts with the rule ("A run in sampling that fails stays in sampling…") only makes sense as an addition to something that already exists.
- The description exists and is right, and the code adds something → `append` with **only what is new**. Do not repeat what is already there in other words: the two texts are joined, and repetition looks bad in a dictionary.
- The description exists and is right, and the code adds nothing → do not list the column.
- The description exists and the code proves it wrong → `correct`, with `current_text` copied from the sheet and the evidence. Over text written by AI the correction goes in; over the DBA's text, never — it waits for their review. If only part is wrong, `text` is the whole description already corrected (keeping the rest of what the DBA wrote).
- A description that is too generic ("Stores the status") and the code says what it is → `append` (the DBA decides later whether to trim it); `correct` is for errors, not for style.

An "Accepted values" line goes in once: if the
description already has a line with that label and it is different from yours, it is not
replaced — it becomes a proposal for the DBA.

## Length

Column description: one to three sentences, plus the values line. Table description: up to a short paragraph. Past ~600 characters it is probably a system manual, not a dictionary — the detail goes into the findings or stays out.
