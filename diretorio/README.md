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

## Skill `pullschema-document-from-code`: document the database from the source code

Ask *"document these tables from the source code"* or *"what does status 3 mean
in the orders table?"*. Claude reads the tables through the connector, reads the
code of the system that uses them, and writes back the values a column accepts
and what each one means, when it is filled, what `NULL` means, personal data
(LGPD/GDPR) and the foreign keys the database never declared.

Nothing the DBA wrote is erased. Every statement points to the line of code that
proves it, and corrections, questions and findings wait for the DBA's review in
Pull Schema. Your source code never goes to Pull Schema: only the documentation
does.

## What this plugin runs, sends and fetches

- **Connector:** Claude talks to `https://pullschema.com/mcp` only when you use a
  Pull Schema tool, over HTTPS, with the token from your own sign-in. It receives
  the arguments of each call (a model id, table names, the documentation to
  write), never your conversation. Privacy policy:
  <https://pullschema.com/en/privacidade> (section 4-A).
- **Skill:** instructions only. It contains no scripts and makes no network
  calls of its own; Claude reads files in your repository and sends only the
  documentation, through the connector, when you approve the preview.
- No hooks, no telemetry, nothing installed on your machine.

More skills, including one that keeps the model in sync with your repository
through CI, are in <https://github.com/pullschema/skills>.

---

MIT License · © Excelência Setorial: [pullschema.com](https://pullschema.com)
