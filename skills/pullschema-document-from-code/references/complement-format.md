# The supplement format (`pullschema/doc-supplement`)

The supplement is what you decide to say; Pull Schema (or `apply.py`) decides where and whether it goes in.
List only what has something to add — a table, column or routine you leave out stays as it is.

Versions: `1` has `tables` (views go in `tables`, like a table) and `findings`; `2` adds
`routines` (procedure, function and trigger). Write `2` when there are routines; a version `1`
supplement is still accepted. `3` adds `subject_areas` (below); write `3` when there are areas.

The older Portuguese form of this format (`"formato": "pullschema/complemento-doc"`, with keys
such as `tabelas`, `descricao`, `acao: preencher`) is still accepted everywhere and means the same.

## Structure

```json
{
  "format": "pullschema/doc-supplement",
  "version": 3,
  "model": "the model's name, as in the file (cross-check)",
  "source": "the repository read and, if any, the commit — e.g. sales-service @ 4f2a91c (stored with each description it changes)",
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
  "routines": [
    {
      "routine": "p_close_order",
      "type": "procedure",
      "owner": "dbo",
      "confidence": "high",
      "description": { "action": "fill", "text": "Closes an approved order: takes the items out of stock and creates the receivable." },
      "parameters": [
        { "name": "@nOrderId", "description": "order to close; must be in status 2" },
        { "name": "@bDryRun", "description": "1 = only calculates, writes nothing" }
      ],
      "reads": ["ORDERS", "ORDER_ITEM"],
      "writes": ["STOCK_MOVEMENT", "RECEIVABLE"],
      "evidence": ["procedure body, lines 12-40", "src/Orders/CloseService.cs:88"]
    },
    {
      "routine": "fn_amount_in_words",
      "type": "function",
      "description": { "action": "append", "text": "Used when printing the contract and the receipt." },
      "returns": "the amount written out in words",
      "evidence": ["src/Contract/Printing.cs:51"]
    },
    {
      "routine": "trg_orders_upd",
      "type": "trigger",
      "description": { "action": "correct", "current_text": "Updates the order.",
                       "text": "After UPDATE on ORDERS, when the status changes to 9 (cancelled), puts the order in the refund queue." },
      "writes": ["REFUND_QUEUE"],
      "evidence": ["trigger body, lines 3-9"]
    }
  ],
  "subject_areas": [
    {
      "subject_area": "Sales",
      "action": "create",
      "color": "#2E86AB",
      "description": { "action": "fill", "text": "Orders from quote to approval, used by the sales team and the order desk." },
      "tables": ["orders", "order_item", "quote"],
      "context_tables": ["customer"],
      "confidence": "high",
      "evidence": ["src/Sales/ (module)", "menu Sales › Orders"]
    },
    {
      "subject_area": "TB_",
      "action": "update",
      "rename_to": "Registry",
      "description": { "action": "correct", "current_text": "Tables with the TB_ prefix.", "text": "Customers, sellers and products, read by every module." },
      "tables": ["customer"],
      "remove_tables": ["TB_AUDIT_LOG"],
      "evidence": ["src/Registry/ (module)"]
    },
    {
      "subject_area": "TB_ (old)",
      "action": "delete",
      "evidence": ["prefix area; its tables are now in Sales and Registry"]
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
| `version` | root | yes | `1` (tables), `2` (and routines) or `3` (and subject areas) |
| `model` | root | no | model name; you are warned if it does not match the file |
| `source` | root | no | what was read; it goes into the report |
| `table` | table | yes | **physical** name, as on the sheet; views go here too |
| `owner` | table | no | only when there are tables with the same name under different owners |
| `column` | column | yes | **physical** name |
| `description.action` | all | — | `fill` · `append` · `correct` · `keep` |
| `description.text` | all | — | the new text (fill/correct) or the paragraph to add (append; the text keeps the origin it had — a person's or unknown stays so, AI text becomes `agent`) |
| `description.current_text` | all | with `correct` | the description as it is on the sheet; if it changed before applying, the correction does not go in |
| `values` | column | no | list of `{value, meaning}`; becomes "Valores aceitos: …" |
| `logical_name` | table, column | no | goes in only where the logical name still equals the physical one |
| `personal_data.class` | column | no | `none` · `identifier` · `quasi_identifier` · `sensitive` · `financial` · `trade_secret` |
| `personal_data.purpose` | column | no | what the system uses the data for (up to 500 characters) |
| `confidence` | all | recommended | `high` · `medium` · `low` (missing = `medium`) |
| `evidence` | all | recommended | `file:line` or `file:line-line` |
| `routine` | routine | yes | name of the procedure, function or trigger, as on the sheet |
| `type` | routine | yes | `procedure` · `function` · `trigger` |
| `owner` | routine | no | the schema; without it, the first routine of that type and name matches. A routine with no owner in the model accepts the owner given (`dbo` implied) |
| `parameters` | routine | no | list of `{name, description}`; becomes "Parâmetros: @a = …; @b = …." |
| `returns` | routine | no | what the function returns, in words; becomes "Retorna: …." |
| `reads` / `writes` | routine | no | lists of physical table names; become "Lê: …." and "Grava: …." |
| `subject_area` | subject area | yes | the area's name; matches the model's ignoring case and spaces at the ends |
| `action` | subject area | no | `create` · `update` · `delete`; without it, `update` if the area exists and `create` if not. `delete` takes only the name (and evidence): the area goes, its tables stay in the model and in Main |
| `rename_to` | subject area | no | new name (up to 120 characters); refused if another area has it |
| `color` | subject area | no | `#RRGGBB`, distinct between areas |
| `tables` / `remove_tables` | subject area | no | physical names (`owner.table` when names repeat); tables removed stay in the model and in Main. Views are names too and can be listed |
| `context_tables` | subject area | no | tables owned by ANOTHER area that this drawing needs for context (the company, the user, the currency). They go into the area like the others, are never taken out by `remove_tables`, and do not count as "the same table in two areas" |
| `translations` | table, column, routine | no | `{"es": {"description": "…", "logical_name": "…"}}` — only languages the model publishes, never the base one; `logical_name` only for tables and columns. Machine translation: goes in where there is none or the existing one is machine-made, never over a person's |
| `findings[].type` | root | yes | `implicit_fk` · `divergence` · `check_candidate` · `unused_column` · `secret` · `other` |

Translations (`translations`, any `version`): each text is the WHOLE field in that language, as it should end up —
with `append`, send the whole resulting description, not only the new paragraph (when the old part
already has a machine translation, keep its text and translate only the new paragraph); when the column
has `values`, end the translated description with the translated values line, after a blank line
("Valores aceptados: A = abierto; …" in Spanish, "Accepted values: …" in English), because the
server writes that line only in the base language. Through the connector, `describe_tables` and
`describe_routines` show the translations that already exist and who wrote them (`by`: `machine`
can be replaced, `person` never is).

The labelled lines are written in the model's base language: "Valores aceitos:", "Parâmetros:",
"Retorna:", "Lê:", "Grava:" in Portuguese; "Accepted values:", "Parameters:", "Returns:", "Reads:",
"Writes:" in English; "Valores aceptados:", "Parámetros:", "Devuelve:", "Lee:", "Escribe:" in Spanish.
A line with the label of any of the three already counts as there, so changing the base language
does not add a second list.

Names: a name matches ignoring spaces at the ends (some databases have a column named
`nCdNcmPai ` — with a trailing space, from the DDL) and, on SQL Server, ignoring case.
Copy the name from the sheet anyway: what gets written always uses the model's name.

## Choosing the action

- Empty description → `fill`. Filling **only writes into an empty field**: if the field already has text, nothing goes in and the item becomes a proposal — use `append`. The text will be the whole description, so the **first sentence says what the column is** ("Status of the run."); the rule comes after. A text that starts with the rule ("A run in sampling that fails stays in sampling…") only makes sense as an addition to something that already exists.
- The description exists and is right, and the code adds something → `append` with **only what is new**. Do not repeat what is already there in other words: the two texts are joined, and repetition looks bad in a dictionary.
- The description exists and is right, and the code adds nothing → do not list the column.
- The description exists and the code proves it wrong → `correct`, with `current_text` copied from the sheet and the evidence. If the sheet marks the text as written by AI ("— correctable", or `AI desc.` on the column), the correction goes in without the DBA's action; the DBA's text, never. The model records this in `description_origin` (`dba`, `ia`, `agente`; without the field, unknown and protected), and what the agent writes becomes `agente` — except a paragraph appended to the DBA's text, which stays the DBA's. If only part is wrong, `text` is the whole description already corrected (keeping the rest of what the DBA wrote).
- A description that is too generic ("Stores the status") and the code says what it is → `append` (the DBA decides later whether to trim it); `correct` is for errors, not for style.

The labelled lines of routines (and the columns' "Valores aceitos:") go in once: if the
description already has a line with that label and it is different from yours, it is not
replaced — it becomes a proposal for the DBA.

## Subject areas

`subject_areas` (version `3`) proposes how to group the tables: one entry per area, grouped by the
**code's modules** (folders, namespaces, menus, routes), not by the table-name prefix. It is
**always a proposal**: nothing in this block goes in until the DBA ticks the area in Pull Schema
(⇩ Import doc), which saves a version first and lays out the tables itself. Main (the area with
every table) and areas hidden from the dictionary are refused. An area that is already as you
propose produces nothing. Say nothing about an area that is fine as it is.

- **One owner area per table.** A table every module reads (company, user, currency, language)
  belongs to a shared registry area; in the other areas where the drawing needs it, list it under
  `context_tables` — not in `tables`, and no `remove_tables` to take it out of areas that already
  show it.
- **Old areas left over** (prefix areas whose tables now live in your areas): `delete`. The screen
  shows, for each deleted area, which tables would end up only in Main.
- **The area's description:** `correct` without `current_text` is accepted here (the screen shows
  today's text next to yours, and the DBA ticks it); if you send `current_text`, it must match.
- **Warnings, not refusals** — the preview and `apply.py` point out: an area outside 5–30 tables,
  the same table in the `tables` of two areas, a color repeated, and an existing area that nobody
  mentioned whose tables would all be in other areas (propose `delete` for it, or leave it if it is
  an overview the DBA drew on purpose).

## Length

Column description: one to three sentences, plus the values line. Table description: up to a short paragraph. Past ~600 characters it is probably a system manual, not a dictionary — the detail goes into the findings or stays out.
