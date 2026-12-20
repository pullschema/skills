# Pull Schema for Claude

**The code knows what `status = 9` means. Now your data dictionary does too.**

[Pull Schema](https://pullschema.com) models, documents and evolves Oracle, SQL
Server, MySQL, PostgreSQL, BigQuery and Snowflake databases in the browser,
without ever connecting to them. This plugin brings it into Claude.

## The connector

The plugin adds the **Pull Schema connector**, a remote MCP server at
`https://pullschema.com/mcp`. The first time Claude uses it, you sign in to Pull
Schema in the browser and choose, on a consent screen, which models Claude can
reach and whether it may write documentation. No token to copy.

Claude can then list your models and how much of each is documented, read up to
15 tables at a time, search tables and columns, run the model checker, compare
versions, and preview then write documentation. Writing only fills empty fields
and adds new paragraphs, never replaces text, and saves a model version first.
Reading works on every plan, including the free one; writing is part of the
Professional plan (14-day trial on every new account). Disconnect at any time in
Pull Schema under *My account › Tokens*.

## Skill `pullschema-doc-do-codigo`: document the database from the source code

Ask *"document these tables from the source code"* or *"what does status 3 mean
in the orders table?"*. Claude reads the tables through the connector, reads the
code of the system that uses them, and writes back the values a column accepts
and what each one means, when it is filled, what `NULL` means, personal data
(LGPD/GDPR) and the foreign keys the database never declared.

Nothing the DBA wrote is erased. Every statement points to the line of code that
proves it, and corrections, questions and findings wait for the DBA's review in
Pull Schema. Your source code never goes to Pull Schema: only the documentation
does.

## Skill `pullschema-configurar-sincronia`: keep the model in sync with the repository

Ask *"connect this repository to my Pull Schema model"*. Claude finds where the
database scripts live (SSDT, Flyway, a folder of `.sql`), which CI the repository
uses (GitHub Actions, Azure DevOps, GitLab) and the dialect, then writes the
pipeline file that sends every merged change to the model. It starts in preview,
and anything that drops or changes something waits for review.

## What this plugin runs, sends and fetches

- **Connector:** Claude talks to `https://pullschema.com/mcp` only when you use a
  Pull Schema tool, over HTTPS, with the token from your own sign-in. It receives
  the arguments of each call (a model id, table names, the documentation to
  write), never your conversation. Privacy policy:
  <https://pullschema.com/en/privacidade> (section 4-A).
- **Skills:** instructions only. They contain no scripts and make no network
  calls of their own; Claude reads files in your repository and writes, when you
  ask, one pipeline file.
- **The pipeline file** written by the sync skill runs later in **your CI**, not
  here. On GitHub it uses the public Action `pullschema/pull/evolve@v1`; on Azure
  DevOps and GitLab it downloads `evolve.sh` from the public repository
  `github.com/pullschema/pull` at a pinned tag (`v1.5.2`) and runs it. It sends
  the merged database scripts to `https://pullschema.com`, authenticated with a
  token you create and keep as a CI secret. Claude never asks for or sees it.
- No hooks, no telemetry, nothing installed on your machine.

The full version, with the export-file workflow and helper scripts, is in the
root of this repository: <https://github.com/pullschema/skills>.

---

MIT License · © Excelência Setorial: [pullschema.com](https://pullschema.com)
