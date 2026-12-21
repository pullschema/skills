#!/usr/bin/env python3
"""Finds, in a repository, what the assistant needs to connect it to Pull Schema.

    python3 discover.py [repository-folder]

READ-ONLY: nothing is written, no network, no secret. Prints a JSON:

    ci           github | azure | gitlab | unknown   (from the git remote and the pipeline files)
    pipelines    pipeline files that already exist
    projects     each candidate database folder: {folder, kind: state|migrations|liquibase, evidence, sql_files}
    dialect      sqlserver | oracle | postgresql | mysql | snowflake | bigquery | ?   (from the .sqlproj and the SQL)
    tools        what exists on THIS machine (git, bash, curl, python3) — the hosted runner has everything
    pullschema   whether the repository already has Pull Schema steps
    warnings     what the assistant should tell the person
"""
import json
import os
import re
import shutil
import subprocess
import sys

IGNORAR = {'.git', 'node_modules', 'bin', 'obj', '.vs', '.idea', 'vendor', 'packages', 'dist', 'build', 'target', '__pycache__'}
LIMITE_ARQUIVOS = 200000


def andar(raiz):
    n = 0
    for pasta, subs, arqs in os.walk(raiz):
        subs[:] = [s for s in subs if s not in IGNORAR and not s.startswith('.')]
        for a in arqs:
            n += 1
            if n > LIMITE_ARQUIVOS:
                return
            yield pasta, a


def rel(raiz, p):
    r = os.path.relpath(p, raiz).replace(os.sep, '/')
    return '.' if r == '.' else r


def git(raiz, *args):
    try:
        return subprocess.run(['git', '-C', raiz, *args], capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ''


def ler(p, n=20000):
    try:
        with open(p, 'r', encoding='utf-8', errors='replace') as f:
            return f.read(n)
    except OSError:
        return ''


def dialeto_do_sql(texto):
    t = texto.lower()
    pistas = [
        ('sqlserver', [r'\bnvarchar\b', r'\bidentity\s*\(', r'^\s*go\s*$', r'\[dbo\]\.', r'\bdatetime2\b', r'\buniqueidentifier\b']),
        ('oracle', [r'\bvarchar2\b', r'\bnumber\s*\(', r'\bcreate\s+or\s+replace\s+package\b', r'\bsysdate\b', r'\bnvl\s*\(']),
        ('postgresql', [r'\bserial\b', r'\bbigserial\b', r'\bjsonb\b', r'\btimestamptz\b', r'\$\$', r'\blanguage\s+plpgsql\b']),
        ('mysql', [r'\bauto_increment\b', r'\bengine\s*=\s*innodb\b', r'`\w+`', r'\bunsigned\b']),
        ('snowflake', [r'\bvariant\b', r'\bcreate\s+or\s+replace\s+transient\b', r'\bnumber\(38', r'\btimestamp_ntz\b']),
        ('bigquery', [r'\bint64\b', r'\bstring\b\s*(,|\)|not)', r'\bstruct<', r'\bpartition\s+by\s+date\(']),
    ]
    pontos = {d: sum(len(re.findall(p, t, re.M)) for p in ps) for d, ps in pistas}
    melhor = max(pontos, key=pontos.get)
    return melhor if pontos[melhor] > 0 else None


def main():
    raiz = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
    if not os.path.isdir(raiz):
        print(json.dumps({'error': f'folder not found: {raiz}'}, ensure_ascii=False))
        return 1
    avisos = []

    # ── CI ──
    remoto = git(raiz, 'remote', 'get-url', 'origin')
    ci = 'unknown'
    if re.search(r'github\.com', remoto): ci = 'github'
    elif re.search(r'dev\.azure\.com|visualstudio\.com', remoto): ci = 'azure'
    elif re.search(r'gitlab', remoto): ci = 'gitlab'
    pipelines = []
    wf = os.path.join(raiz, '.github', 'workflows')
    if os.path.isdir(wf):
        pipelines += ['.github/workflows/' + a for a in sorted(os.listdir(wf)) if a.endswith(('.yml', '.yaml'))]
    for a in sorted(os.listdir(raiz)):
        if re.match(r'^azure-pipelines.*\.ya?ml$', a) or a == '.gitlab-ci.yml': pipelines.append(a)
    gl = os.path.join(raiz, '.gitlab')
    if os.path.isdir(gl):
        pipelines += ['.gitlab/' + a for a in sorted(os.listdir(gl)) if a.endswith(('.yml', '.yaml'))]
    if ci == 'unknown':
        if any(p.startswith('.github/') for p in pipelines): ci = 'github'
        elif any(p.startswith('azure-') for p in pipelines): ci = 'azure'
        elif any(p.startswith('.gitlab') for p in pipelines): ci = 'gitlab'
    if not remoto:
        avisos.append('No "origin" remote in git: could not tell where the repository lives (GitHub, Azure DevOps, GitLab).')

    # ── projetos de banco ──
    sqlproj, flyway, liquibase, sql_por_pasta = [], {}, [], {}
    for pasta, a in andar(raiz):
        al = a.lower()
        if al.endswith('.sqlproj'):
            sqlproj.append(os.path.join(pasta, a))
        elif re.match(r'^v\d+(_\d+)*__.+\.sql$', al):
            flyway.setdefault(pasta, 0); flyway[pasta] += 1
        elif re.match(r'^(db\.)?changelog.*\.(xml|ya?ml|json|sql)$', al) and 'liquibase' in ler(os.path.join(pasta, a), 4000).lower():
            liquibase.append(os.path.join(pasta, a))
        if al.endswith('.sql'):
            sql_por_pasta.setdefault(pasta, 0); sql_por_pasta[pasta] += 1

    def sql_sob(p):
        return sum(n for q, n in sql_por_pasta.items() if q == p or q.startswith(p + os.sep))

    projetos = []
    for p in sqlproj:
        pasta = os.path.dirname(p)
        projetos.append({'folder': rel(raiz, pasta), 'kind': 'state', 'evidence': rel(raiz, p), 'sql_files': sql_sob(pasta),
                         'refactorlog': any(a.lower().endswith('.refactorlog') for a in os.listdir(pasta))})
    for pasta, n in sorted(flyway.items(), key=lambda x: -x[1]):
        projetos.append({'folder': rel(raiz, pasta), 'kind': 'migrations', 'evidence': f'{n} V…__….sql file(s) (Flyway)', 'sql_files': n})
    for p in liquibase:
        projetos.append({'folder': rel(raiz, os.path.dirname(p)), 'kind': 'liquibase', 'evidence': rel(raiz, p),
                         'sql_files': sql_sob(os.path.dirname(p))})
    if not projetos and sql_por_pasta:
        # no tool marker: the folder with the most .sql files (counting those below) is the candidate
        topo = sorted({os.path.dirname(q) if sql_por_pasta.get(q, 0) < 2 else q for q in sql_por_pasta}, key=lambda q: -sql_sob(q))[:3]
        for pasta in topo:
            projetos.append({'folder': rel(raiz, pasta), 'kind': 'state', 'evidence': 'folder of .sql scripts with no recognized tool',
                             'sql_files': sql_sob(pasta)})
        avisos.append('No .sqlproj and no Flyway migration: the folders with .sql are guesses. Confirm with the person which one holds the database '
                      'and whether each file is the state of an object (one CREATE per object) or a migration (one ALTER per change).')
    if any(p['kind'] == 'liquibase' for p in projetos):
        avisos.append('Liquibase: the evolve step reads only .sql files. An XML/YAML changelog does not go in; changesets in .sql go in as migrations.')
    if not projetos:
        avisos.append('No .sql file in the repository. Repository → model sync needs the database scripts in git; '
                      'the other direction (model → repository, the PR with the migration) works anyway.')

    # ── dialeto ──
    dialeto = None
    for p in sqlproj:
        dsp = re.search(r'<DSP>([^<]+)</DSP>', ler(p, 200000))
        if dsp:
            dialeto = 'sqlserver'   # every SSDT schema provider is SQL Server or Azure SQL (Sql150…, SqlAzureV12…)
            break
    if not dialeto:
        amostra = ''
        for pr in projetos[:2]:
            base = os.path.join(raiz, pr['folder'])
            for pasta, a in andar(base):
                if a.lower().endswith('.sql') and len(amostra) < 400000:
                    amostra += ler(os.path.join(pasta, a), 8000) + '\n'
        dialeto = dialeto_do_sql(amostra) if amostra else None

    # ── o que já existe do Pull Schema ──
    ja = []
    for p in pipelines:
        t = ler(os.path.join(raiz, p), 200000)
        if 'pullschema/pull/evolve' in t or 'evolve.sh' in t: ja.append(f'{p}: repository → model (evolve)')
        if re.search(r'pullschema/pull@|pullschema/pull/v[\d.]+/pull\.sh|pull\.sh', t): ja.append(f'{p}: model → repository (pull)')
        if 'pullschema/pull/import' in t: ja.append(f'{p}: model.pullschema.json → model (import)')
    for pasta, a in andar(raiz):
        if a == '.pullschema.json':
            ja.append(f'{rel(raiz, os.path.join(pasta, a))}: state of the pull step (model → repository)')
            break

    # ── histórico (o evolve precisa) ──
    raso = git(raiz, 'rev-parse', '--is-shallow-repository') == 'true'
    if raso:
        avisos.append('This clone is shallow. In the pipeline, the checkout needs the whole history (fetch-depth: 0 / fetchDepth: 0).')

    ferramentas = {f: bool(shutil.which(f)) for f in ('git', 'bash', 'curl', 'python3')}
    if os.name == 'nt' and not ferramentas['python3'] and shutil.which('python'):
        ferramentas['python3'] = True
        avisos.append('On Windows, "python3" is not on the PATH, but "python" is. It only matters to run it by hand; the hosted runner has python3.')

    print(json.dumps({
        'repository': raiz, 'remote': re.sub(r'//[^@/]+@', '//', remoto), 'ci': ci, 'pipelines': pipelines,
        'projects': projetos, 'dialect': dialeto or '?', 'pullschema': ja, 'shallow_history': raso,
        'tools': ferramentas, 'warnings': avisos,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
