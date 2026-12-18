# Pull Schema — skills for Claude

**The code knows what `status = 9` means. Now your data dictionary does too.**

[Pull Schema](https://pullschema.com) models, documents and evolves Oracle, SQL
Server, MySQL, PostgreSQL, BigQuery and Snowflake databases in the browser —
without ever connecting to them. This repository holds the Claude skills that
work with it.

## `pullschema-doc-do-codigo` — document the database from the source code

Export your model from Pull Schema, let Claude read the source code of the
system that uses that database, and bring the documentation back: the values a
column accepts and what each one means, when a column is filled, what `NULL`
means, personal data (LGPD/GDPR), foreign keys the database never declared —
for tables and views (each view column, from its SELECT expression) and for
procedures, functions and triggers (what they do, their parameters, what they
return, the tables they read and write; for a trigger, the event, condition and
effect).

- **Nothing the DBA wrote is erased.** Empty fields are filled; existing text is
  complemented; a correction is only *proposed*, with the evidence.
- **Every statement points to the line of code that proves it** (`file:line`),
  in a review report. Low-confidence guesses become questions, not text.
- **The code never goes to Pull Schema.** Claude reads it on your side; what
  comes back is a small JSON file with the documentation.
- The merge is a deterministic script (`scripts/aplicar.py`, Python standard
  library only), not the model editing a multi-megabyte JSON by hand.

### Install

**Claude Code** — add this repository as a plugin marketplace and install:

```
/plugin marketplace add pullschema/skills
/plugin install pullschema@pullschema
```

**claude.ai** (Settings → Capabilities → Skills) — upload the zip from
<https://pullschema.com/baixar/skill-doc-do-codigo>, or zip the
`skills/pullschema-doc-do-codigo` folder yourself (the folder must be at the
root of the zip).

**By hand** — copy `skills/pullschema-doc-do-codigo` into `~/.claude/skills/`.

Then just ask, for example: *"document these tables from the source code"*,
*"what does status 3 mean in the orders table?"*, *"check whether the data
dictionary matches the code"*.

Step-by-step guide, in English, Portuguese and Spanish:
<https://pullschema.com/en/ajuda/documentar-pelo-codigo>

The skill's instructions are written in Portuguese; Claude follows them in any
conversation language and writes the documentation in the model's base
language.

---

## Em português

**O código sabe o que o `status = 9` quer dizer. Agora o seu dicionário também.**

Exporte o modelo do Pull Schema, deixe o Claude ler o código-fonte do sistema e
traga de volta a documentação: os valores aceitos e o que cada um quer dizer,
quando a coluna é preenchida, o que o nulo significa, dados pessoais (LGPD),
FKs que o banco não declara. Nada do que o DBA escreveu é apagado, e cada frase
aponta a linha do código que a prova. O código não passa pelo Pull Schema.

Instalação e passo a passo: <https://pullschema.com/ajuda/documentar-pelo-codigo>

---

MIT License · © Excelência Setorial — [pullschema.com](https://pullschema.com)
