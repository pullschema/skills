#!/usr/bin/env python3
"""
Who writes each table — the map behind subject areas grouped by module.

A subject area is the part of the system a team works on, and the honest test of
"which module owns this table" is which module WRITES it. This script greps a code
tree for writes (INSERT / UPDATE / DELETE / MERGE / TRUNCATE, ORM mappings and any
project-specific pattern you pass), groups them by module — the folder of the
nearest project file (.csproj, package.json, pom.xml, pyproject.toml, go.mod...) —
and, given the model, also reads the body of the database's own routines
(procedures and triggers write tables too).

Usage:
  python3 writers.py CODE_DIR [CODE_DIR ...] --model MODEL.pullschema.json [--output writers.csv]
  python3 writers.py CODE_DIR --model MODEL.pullschema.json --pattern 'doInsert\\("(\\w+)"\\)'

  --pattern REGEX   a write the generic patterns do not see, with ONE group = the table
                    name (repeatable). Example for a hand-rolled data layer:
                    --pattern 'makeSql\\.do(?:Insert|Update|Delete)\\("(\\w+)"'
  --exclude DIR     folder name to skip (repeatable), on top of the usual ones
                    (.git, node_modules, bin, obj, dist, build, target, vendor...)

Output: a CSV, one line per model table —
  table, owner_module, writers (module:count, top 3), n_writer_modules,
  n_reader_modules, mapped_by (ORM), routines (that write it), status
where status is written | mapped | routine | read-only | not-found, and a summary
on the screen. owner_module is the module that writes the table the most (or, with
no write found, maps it; or, with neither, the routine that writes it).

What it cannot see: SQL built by string concatenation, writes through a generic
repository whose table name comes from a variable, and loads done outside the code
(ETL, DBA scripts). For those, the table stays "read-only" or "not-found": decide by
the name family or ask — never guess with high confidence.

Standard library only. Python 3.8+.
"""
import argparse
import csv
import json
import os
import re
import sys

EXTENSOES = {".cs", ".vb", ".java", ".kt", ".scala", ".py", ".rb", ".php", ".js", ".jsx", ".ts", ".tsx", ".go",
             ".rs", ".sql", ".xml", ".cshtml", ".vbhtml", ".aspx", ".ascx", ".asmx", ".jsp", ".groovy", ".cfm", ".pas",
             ".prg", ".bas", ".cls", ".frm"}
PULAR = {".git", ".svn", ".hg", "node_modules", "bin", "obj", "dist", "build", "target", "vendor", "packages",
         ".venv", "venv", "__pycache__", ".idea", ".vs", "coverage", ".next", ".nuxt"}
MARCAS = ("package.json", "pom.xml", "build.gradle", "build.gradle.kts", "pyproject.toml", "setup.py", "composer.json",
          "go.mod", "Cargo.toml", "Gemfile")
MARCAS_EXT = (".csproj", ".vbproj", ".fsproj", ".sqlproj")
TETO_ARQUIVO = 4 * 1024 * 1024        # arquivo maior que isso é dado, não código

NOME = r'([\w$#@]+(?:\s*\.\s*[\w$#@]+){0,3}|\[[^\]]+\](?:\s*\.\s*\[[^\]]+\]){0,3}|"[^"]+"(?:\s*\.\s*"[^"]+"){0,3}|`[^`]+`)'
ESCRITA = [re.compile(p, re.I) for p in (
    r'\bINSERT\s+(?:INTO\s+)?' + NOME,
    r'\bUPDATE\s+' + NOME + r'\s+SET\b',
    r'\bDELETE\s+(?:FROM\s+)?' + NOME,
    r'\bMERGE\s+(?:INTO\s+)?' + NOME,
    r'\bTRUNCATE\s+TABLE\s+' + NOME,
    r'\bUPDATE\s+\w+\s+SET\b[\s\S]{0,400}?\bFROM\s+' + NOME,     # UPDATE alias SET ... FROM tabela alias
)]
MAPEIA = [re.compile(p) for p in (
    r'\[Table\(\s*"([\w.]+)"',                                   # EF / .NET
    r'\.ToTable\(\s*"([\w.]+)"',
    r'@Table\s*\(\s*name\s*=\s*"([\w.]+)"',                      # JPA
    r'@Entity\s*\(\s*name\s*=\s*"([\w.]+)"',
    r'__tablename__\s*=\s*[\'"]([\w.]+)[\'"]',                   # SQLAlchemy
    r'db_table\s*=\s*[\'"]([\w.]+)[\'"]',                        # Django
    r'protected\s+\$table\s*=\s*[\'"]([\w.]+)[\'"]',             # Laravel
    r'self\.table_name\s*=\s*[\'"]([\w.]+)[\'"]',                # Rails
    r'TableName\s*\(\s*\)\s*string\s*{\s*return\s*"([\w.]+)"',   # GORM
)]
LEITURA = re.compile(r'\b(?:FROM|JOIN)\s+' + NOME, re.I)


def limpa(n):
    """[dbo].[TABELA] / "dbo"."tabela" / dbo.tabela → TABELA (o nome sem owner, em maiúsculas, para casar)."""
    n = re.sub(r'\s+', '', n)
    parte = re.split(r'\.(?=[\["`\w$#@])', n)[-1]
    return parte.strip('[]"`').upper()


def modulo_de(caminho, raiz, cache):
    """A pasta do arquivo de projeto mais próximo, relativa à raiz; sem nenhum, a 1ª pasta abaixo da raiz."""
    d = os.path.dirname(caminho)
    vistos = []
    while True:
        if d in cache:
            achado = cache[d]
            break
        vistos.append(d)
        try:
            nomes = os.listdir(d)
        except OSError:
            nomes = []
        if any(n in MARCAS or n.endswith(MARCAS_EXT) for n in nomes):
            achado = os.path.relpath(d, raiz)
            break
        if os.path.normpath(d) == os.path.normpath(raiz) or os.path.dirname(d) == d:
            rel = os.path.relpath(os.path.dirname(caminho), raiz).split(os.sep)
            achado = rel[0] if rel and rel[0] not in (".", "") else os.path.basename(os.path.normpath(raiz))
            break
        d = os.path.dirname(d)
    for v in vistos:
        cache[v] = achado
    return achado.replace(os.sep, "/")


def carrega_modelo(caminho):
    with open(caminho, encoding="utf-8") as f:
        d = json.load(f)
    if d.get("format") not in ("pullschema/model", "er-setorial/model"):
        sys.exit(f"{caminho} does not look like a Pull Schema export (format = {d.get('format')!r}).")
    tabelas = {}
    for e in d.get("entities") or []:
        if e.get("view_sql"):
            continue
        k = str(e["physical_name"]).upper()
        tabelas.setdefault(k, f"{e['owner']}.{e['physical_name']}" if e.get("owner") else e["physical_name"])
    return d, tabelas


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pastas", nargs="+", metavar="CODE_DIR")
    ap.add_argument("--model", "--modelo", dest="modelo", required=True)
    ap.add_argument("--pattern", dest="padroes", action="append", default=[])
    ap.add_argument("--exclude", dest="excluir", action="append", default=[])
    ap.add_argument("--output", "--saida", dest="saida", default="writers.csv")
    a = ap.parse_args()

    d, tabelas = carrega_modelo(a.modelo)
    extras = []
    for p in a.padroes:
        try:
            r = re.compile(p)
        except re.error as e:
            sys.exit(f"--pattern {p!r}: {e}")
        if r.groups < 1:
            sys.exit(f"--pattern {p!r} needs one group with the table name")
        extras.append(r)
    pular = PULAR | set(a.excluir)

    grava, mapeia, le, rotinas = {}, {}, {}, {}     # TABELA → {módulo: n}; rotinas: TABELA → [nomes]
    cache, n_arq = {}, 0

    def conta(alvo, nome, mod):
        k = limpa(nome)
        if k in tabelas:
            alvo.setdefault(k, {})
            alvo[k][mod] = alvo[k].get(mod, 0) + 1

    for raiz in a.pastas:
        raiz = os.path.abspath(raiz)
        for pasta, subs, arqs in os.walk(raiz):
            subs[:] = [s for s in subs if s not in pular and not s.startswith(".")]
            for arq in arqs:
                if os.path.splitext(arq)[1].lower() not in EXTENSOES:
                    continue
                caminho = os.path.join(pasta, arq)
                try:
                    if os.path.getsize(caminho) > TETO_ARQUIVO:
                        continue
                    with open(caminho, encoding="utf-8", errors="replace") as f:
                        txt = f.read()
                except OSError:
                    continue
                n_arq += 1
                mod = modulo_de(caminho, raiz, cache)
                for r in ESCRITA + extras:
                    for m in r.finditer(txt):
                        conta(grava, m.group(1), mod)
                for r in MAPEIA:
                    for m in r.finditer(txt):
                        conta(mapeia, m.group(1), mod)
                for m in LEITURA.finditer(txt):
                    if not re.search(r'\bDELETE\s*$', txt[max(0, m.start() - 12):m.start()], re.I):   # DELETE FROM é escrita
                        conta(le, m.group(1), mod)

    for r in d.get("routines") or []:                   # o banco também grava: procedure e trigger
        corpo = r.get("body") or ""
        if not corpo:
            continue
        nome_r = f"{r['owner']}.{r['name']}" if r.get("owner") else r["name"]
        for rx in ESCRITA:
            for m in rx.finditer(corpo):
                k = limpa(m.group(1))
                if k in tabelas and nome_r not in rotinas.setdefault(k, []):
                    rotinas[k].append(nome_r)

    def top(dic, n=3):
        return sorted(dic.items(), key=lambda x: (-x[1], x[0]))[:n]

    linhas, por_status, donos = [], {}, {}
    for k, nome in sorted(tabelas.items(), key=lambda x: x[1].upper()):
        g, mp, l, rt = grava.get(k, {}), mapeia.get(k, {}), le.get(k, {}), rotinas.get(k, [])
        if g:
            status, dono = "written", top(g, 1)[0][0]
        elif mp:
            status, dono = "mapped", top(mp, 1)[0][0]
        elif rt:
            status, dono = "routine", "(routine) " + rt[0]
        elif l:
            status, dono = "read-only", ""
        else:
            status, dono = "not-found", ""
        por_status[status] = por_status.get(status, 0) + 1
        if dono:
            donos[dono] = donos.get(dono, 0) + 1
        linhas.append([nome, dono, "; ".join(f"{m}:{n}" for m, n in top(g)), len(g), len(l),
                       "; ".join(m for m, _ in top(mp)), "; ".join(rt[:5]), status])

    with open(a.saida, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["table", "owner_module", "writers", "n_writer_modules", "n_reader_modules", "mapped_by", "routines", "status"])
        w.writerows(linhas)

    total = len(tabelas) or 1
    print(f"{n_arq} file(s) read · {len(tabelas)} table(s) in the model (views left out) → {a.saida}")
    for s in ("written", "mapped", "routine", "read-only", "not-found"):
        n = por_status.get(s, 0)
        print(f"  {s:<10} {n:>6}  ({n / total:.0%})")
    print("\nModules that own the most tables:")
    for m, n in top(donos, 25):
        print(f"  {n:>5}  {m}")
    if por_status.get("read-only", 0) + por_status.get("not-found", 0) > 0.3 * total:
        print("\nMore than 30% of the tables have no write found. Look for the project's own data-access pattern "
              "(a helper that receives the table name) and pass it with --pattern; what is left is loaded outside "
              "the code — group it by name family with medium confidence, or ask.")


if __name__ == "__main__":
    main()
