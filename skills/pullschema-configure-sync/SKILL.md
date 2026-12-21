---
name: pullschema-configure-sync
description: Connects a code repository to the Pull Schema data model so they stay in sync on their own. Finds where the database scripts live (SSDT/.sqlproj project, Flyway migrations, a folder of .sql), which CI the repository uses (GitHub Actions, Azure DevOps, GitLab) and the dialect. Checks the prerequisites, says which token to create and where to keep it as a secret, without ever touching its value, and writes the pipeline file that, on every merge, sends the model what changed in the scripts. Use when the person wants to "connect Pull Schema to the repository", "sync the model with git", "set up the pipeline", "keep the model up to date with the database scripts", "install the sync" or asks what needs installing for it, even without saying "skill".
---

# Set up repository ⇄ model sync

Pull Schema keeps the data model. The team keeps the database scripts in git. This assistant connects the two: after it, every merge into the scripts reaches the model without anyone opening the screen.

## The principle you explain to the person

**The sync runs in the team's own CI, not on this machine and not in Pull Schema.** The pipeline runner already has git, bash, curl and python3. Pull Schema never receives a Git or database credential. The only secret is a model **WRITE** token, kept as a secret CI variable.

So **there is nothing to install** on the person's machine for the sync to work. The database does not take part either: the repository's scripts are enough. Do not offer to install a database client (sqlcmd, ODBC, Instant Client) for this.

## Step by step

### 1. Discover

At the repository root:

```bash
python3 scripts/discover.py <repository-folder>
```

The script only reads, with no network and no secret, and returns a JSON:

| Field | What it holds |
|---|---|
| `ci` | where the repository lives |
| `pipelines` | the pipeline files that already exist |
| `projects` | the candidate folders, with `kind`: `state` (one CREATE per object, SSDT) or `migrations` (Flyway) |
| `dialect` | the database |
| `pullschema` | the Pull Schema steps already connected |
| `warnings` | what to tell the person |

On Windows, use `python` if `python3` does not exist.

Show the person, in a few lines, what it found, and **confirm the database folder** when there is more than one candidate or the kind is a guess.

- **A Pull Schema step is already connected:** say so and ask whether they want to replace it. Never write a second one.
- **Liquibase in XML/YAML:** the step reads only `.sql`. Say so.

### 2. Ask only what is missing

- **The model number.** It is the one in the model's address, `pullschema.com/.../models/123`. Do not make it up.
- **The branch** where merges happen. The default is `main`.
- **Preview or apply.** Recommend starting with the **preview** (the default): for a week, the pipeline shows what would change without touching the model. Then the person switches to apply.
- **Additive** (the default): what drops or changes something that exists (DROP, rename, type, nullability, PK) waits for review on the screen, and the rest goes in. Only turn it off if the person asks.

### 3. The model must already be aligned

The first run with `apply` **only marks the starting point**: from that commit on, every merge sends what changed. What was already different before does not go.

Ask whether the model has already been aligned with the database or the project. If not, the order that works is:

1. **Import** the project into Pull Schema (Import → SQL / DACPAC), or compare with it.
2. **Apply the drift** with **Evolve the model with a script**: types, nullability, view and routine bodies.
3. **Apply the FKs** last: names and columns.

### 4. Write the pipeline file

```bash
python3 scripts/generate.py --ci <github|azure|gitlab> --model <n> --folder <database-folder> [--kind state|migrations] [--branch main] [--apply] --repo <repository-folder>
```

| CI | File written |
|---|---|
| GitHub | `.github/workflows/pullschema-evolve.yml` |
| Azure DevOps | `azure-pipelines-pullschema.yml` (the person creates the pipeline pointing to it) |
| GitLab | `.gitlab/pullschema-evolve.yml` (the person includes it in `.gitlab-ci.yml`) |

The script refuses to overwrite an existing file: show the file to the person before using `--force`.

**Do not commit or push.** Show the file and let the person review and push it.

### 5. The secret: the person creates it, you only say where

1. In Pull Schema: **Tokens → WRITE token**, for this model. The token is shown only once.
2. In the CI, the secret variable `PULLSCHEMA_WRITE_TOKEN`:

| CI | Where to create it | Tick |
|---|---|---|
| GitHub | Settings → Secrets and variables → Actions → New repository secret | — |
| Azure DevOps | in the pipeline, Edit → Variables | *Keep this value secret* |
| GitLab | Settings → CI/CD → Variables | *Masked* and *Protected* |

**Never ask for the token, never write it to a file, never put it in a command.** If the person pastes the value into the conversation, tell them it has been exposed and that it is better to revoke it and create another.

### 6. Wrap up

Summarize in three lines:
- the file written;
- the secret to create;
- what happens on the next merge: on the first run, the starting point is marked, and then the preview or the apply.

Also say how to follow it: the summary of each run shows in the CI itself, and in Pull Schema each apply saves a model version first, to undo.

## What else exists, if the person asks

- **Model → repository:** the PR with the migration written, when the model changes on the screen. The ready file is on the model's **Git** screen, with the folder layout chosen there. Do not recreate it here.
- **Database → alert:** the watch compares the QA database with the model and warns about drift. It needs the database client on the runner, such as sqlcmd, psql, mysql, Instant Client, SnowSQL or bq, and a runner with network access to the database.
- **Code → dictionary:** the `pullschema-document-from-code` skill documents the tables by reading the system's code.

## Quick reference of the step

| Input | Default | What it is |
|---|---|---|
| `path` / `PS_PATH` | `db` | folder with the `.sql` files |
| `kind` / `PS_KIND` | `auto` | `state` (SSDT, one CREATE per object) or `migrations` (one new file per change) |
| `apply` / `PS_APPLY` | `false` | `true` applies; without it, preview only |
| `additive` / `PS_ADDITIVE` | `true` | holds back what drops or changes |
| `base` / `PS_BASE` | the last synced one | commit to start again from |

The full help is at https://pullschema.com/en/ajuda/git, in the section on the ready-made step.
