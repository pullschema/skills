# Pull Schema — skills for Claude

**The code knows what `status = 9` means. Now your data dictionary does too.**

[Pull Schema](https://pullschema.com/?utm_source=github) models, documents and evolves Oracle, SQL
Server, MySQL, PostgreSQL, BigQuery and Snowflake databases in the browser —
without ever connecting to them. This repository holds the Claude skills that
work with it.

## The connector — Claude reads and documents your models directly

The **Pull Schema connector** is a remote MCP server at
`https://pullschema.com/mcp`. This plugin does not add it, so that nobody who
already has it ends up with two copies. Connect it once:

- **Already added Pull Schema in claude.ai** (Settings → Connectors)? Then Claude
  Code signed in with the same account already has it. Nothing to do.
- **Otherwise**, in Claude Code:

  ```
  claude mcp add --transport http pullschema https://pullschema.com/mcp
  ```

The first time Claude uses it, you sign in to Pull Schema in the browser and
choose, on a consent screen, which models Claude can reach and whether it may
write documentation. No token to copy, nothing stored in this repository. The
skills work without it too, from a model file exported from Pull Schema.

With it, Claude can list your models and how much is documented, read up to 15
tables at a time, search tables and columns, run the model checker, compare
versions, and preview then write documentation. Writing only fills empty fields
and adds new paragraphs, never replaces text, and saves a model version first.
Reading works on every Pull Schema plan, including the free one; writing is part
of the Professional plan (14-day trial on every new account).

Disconnect at any time in Pull Schema under *My account › Tokens*.
Guide: [pullschema.com/en/ajuda/conectar-um-agente](https://pullschema.com/en/ajuda/conectar-um-agente?utm_source=github)

## `pullschema-document-from-code` — document the database from the source code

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
- The merge is a deterministic script (`scripts/apply.py`, Python standard
  library only), not the model editing a multi-megabyte JSON by hand.

### Install

**Claude Code** — add this repository as a plugin marketplace and install:

```
/plugin marketplace add pullschema/skills
/plugin install pullschema@pullschema
```

**claude.ai** (Settings → Capabilities → Skills) — upload the zip from
<https://pullschema.com/baixar/skill-doc-do-codigo>, or zip the
`skills/pullschema-document-from-code` folder yourself (the folder must be at the
root of the zip).

**By hand** — copy `skills/pullschema-document-from-code` into `~/.claude/skills/`.

Then just ask, for example: *"document these tables from the source code"*,
*"what does status 3 mean in the orders table?"*, *"check whether the data
dictionary matches the code"*.

Step-by-step guide, in English, Portuguese and Spanish:
[pullschema.com/en/ajuda/documentar-pelo-codigo](https://pullschema.com/en/ajuda/documentar-pelo-codigo?utm_source=github)

Use cases, with an example request for each, and the connector's tools:
[pullschema.com/en/claude](https://pullschema.com/en/claude?utm_source=github)

The skills are written in English; Claude follows them in any conversation
language and writes the documentation in the model's base language. Since
2.0.0 the connector's tools, the scripts' options and the supplement format
(`pullschema/doc-supplement`) are in English too; the Portuguese names from
before keep working.

## `pullschema-configure-sync` — keep the model in sync with the repository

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

## What this plugin runs, sends and fetches

- **Connector** (connected separately, see above): Claude talks to
  `https://pullschema.com/mcp` only when you use a Pull Schema tool, over HTTPS, with the OAuth token from your own sign-in. It
  receives the arguments of each call (a model id, table names, the
  documentation to write) — never your conversation. Privacy policy:
  [pullschema.com/en/privacidade](https://pullschema.com/en/privacidade?utm_source=github) (section 4-A).
- **`pullschema-document-from-code`:** its scripts (`extract.py`, `apply.py`,
  Python standard library only) read and write local files; they make no
  network calls. Your source code never leaves your machine.
- **`pullschema-configure-sync`:** `discover.py` reads the repository's
  files and runs read-only `git` commands (remote, branch) on your machine;
  `generate.py` writes one pipeline file. Neither makes network calls. The
  pipeline it writes runs later in **your CI**: it downloads `evolve.sh` from
  this project's public repository at a pinned tag
  (`raw.githubusercontent.com/pullschema/pull/v1.5.2`) and sends the merged
  database scripts to `https://pullschema.com`, authenticated with a token you
  create and store as a CI secret.
- No hooks, no telemetry, nothing installed on your machine.

---

## Em português

**O código sabe o que o `status = 9` quer dizer. Agora o seu dicionário também.**

Exporte o modelo do Pull Schema, deixe o Claude ler o código-fonte do sistema e
traga de volta a documentação: os valores aceitos e o que cada um quer dizer,
quando a coluna é preenchida, o que o nulo significa, dados pessoais (LGPD),
FKs que o banco não declara. Nada do que o DBA escreveu é apagado, e cada frase
aponta a linha do código que a prova. O código não passa pelo Pull Schema.

Instalação e passo a passo: [pullschema.com/ajuda/documentar-pelo-codigo](https://pullschema.com/ajuda/documentar-pelo-codigo?utm_source=github)

**O conector:** o plugin não o adiciona, para quem já o tem não ficar com dois. Se você já ligou o Pull Schema no claude.ai (Configurações › Conectores), o Claude Code entrado com a mesma conta já o tem. Senão, rode `claude mcp add --transport http pullschema https://pullschema.com/mcp`. Na primeira vez, você entra no Pull Schema pelo navegador e escolhe quais modelos o Claude alcança e se ele pode gravar documentação. Desconecte quando quiser em *Minha conta › Tokens*.

**E para manter o modelo em sincronia com o repositório:** peça *"liga este
repositório ao meu modelo do Pull Schema"*. A skill `pullschema-configure-sync`
acha os scripts do banco (SSDT, Flyway, pasta de `.sql`), o CI (GitHub, Azure
DevOps, GitLab) e o dialeto, e escreve o arquivo do pipeline que manda ao modelo
cada mudança mergeada. Não há nada para instalar na sua máquina. O único segredo é
o token de escrita, que você mesmo cria no CI.

---

A [e-Setorial Business Analytics](https://e-setorial.com.br) product — [pullschema.com](https://pullschema.com/?utm_source=github)

MIT License · © Excelência Setorial
