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

## `pullschema-configurar-sincronia` — keep the model in sync with the repository

Ask *"connect this repository to my Pull Schema model"* and Claude finds where the
database scripts live (an SSDT `.sqlproj`, Flyway migrations, a folder of `.sql`),
which CI the repository uses (GitHub Actions, Azure DevOps, GitLab) and the
dialect, then writes the pipeline file that sends every merged change to the
model.

- **Nothing to install on your machine, and the database is not involved.** The
  sync runs in your CI, which already has `git`, `bash`, `curl` and `python3`.
- **One secret, which you create yourself.** It is a WRITE token for the model,
  stored as a CI secret. Claude tells you where to create it and never sees the
  value.
- **Safe by default.** The pipeline starts in preview. Whatever drops or changes
  something that exists waits for review. Every apply saves a model version
  first.

---

## Em português

**O código sabe o que o `status = 9` quer dizer. Agora o seu dicionário também.**

Exporte o modelo do Pull Schema, deixe o Claude ler o código-fonte do sistema e
traga de volta a documentação: os valores aceitos e o que cada um quer dizer,
quando a coluna é preenchida, o que o nulo significa, dados pessoais (LGPD),
FKs que o banco não declara. Nada do que o DBA escreveu é apagado, e cada frase
aponta a linha do código que a prova. O código não passa pelo Pull Schema.

Instalação e passo a passo: <https://pullschema.com/ajuda/documentar-pelo-codigo>

**E para manter o modelo em sincronia com o repositório:** peça *"liga este
repositório ao meu modelo do Pull Schema"*. A skill `pullschema-configurar-sincronia`
acha os scripts do banco (SSDT, Flyway, pasta de `.sql`), o CI (GitHub, Azure
DevOps, GitLab) e o dialeto, e escreve o arquivo do pipeline que manda ao modelo
cada mudança mergeada. Não há nada para instalar na sua máquina. O único segredo é
o token de escrita, que você mesmo cria no CI.

---

MIT License · © Excelência Setorial — [pullschema.com](https://pullschema.com)
