#!/usr/bin/env python3
"""Writes the pipeline file that connects the repository to the Pull Schema model.

    python3 generate.py --ci github|azure|gitlab --model 123 --folder Database/DbProduct \
                     [--kind auto|state|migrations] [--branch main] [--apply] [--no-additive] \
                     [--url https://pullschema.com] [--repo .] [--output path] [--force]

Writes ONE file, the "repository → model" step (evolve), and prints the path and the secret to create.
It never writes a token or any other secret: the file only names the secret variable (PULLSCHEMA_WRITE_TOKEN),
which the person creates in the CI. If the file already exists, it is only overwritten with --force.

The Portuguese option names from before (--modelo, --pasta, --tipo, --ramo, --aplicar, --sem-aditivo,
--saida, --forcar) keep working.

The other direction (model → repository, the PR with the migration) already has its file ready on the
model's Git screen, with the folder layout chosen there; this script does not duplicate it.
"""
import argparse
import os
import re
import sys

VERSAO = 'v1.5.2'   # the Action tag with the evolve step
SEGREDO = 'PULLSCHEMA_WRITE_TOKEN'


def github(a):
    gatilho = f"'{a.pasta}/**.sql'" if a.pasta != '.' else "'**.sql'"
    extra = ''
    if a.url != 'https://pullschema.com': extra += f"\n          url: {a.url}"
    if a.tipo != 'auto': extra += f"\n          kind: {a.tipo}"
    if not a.aditivo: extra += "\n          additive: false"
    return f"""# Pull Schema — what the team merges into the database scripts goes to model {a.modelo}.
# The model's WRITE token in Settings → Secrets and variables → Actions → {SEGREDO}.
name: Pull Schema — repository → model
on:
  push:
    branches: [{a.ramo}]
    paths: [{gatilho}]
  workflow_dispatch:
jobs:
  evolve:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: {{ fetch-depth: 0 }}   # the history since the last synced commit
      - uses: pullschema/pull/evolve@v1
        with:
          token: ${{{{ secrets.{SEGREDO} }}}}
          model: {a.modelo}
          path: {a.pasta}
          apply: {'true' if a.aplicar else 'false'}{extra}
"""


def azure(a):
    env = [f"PS_TOKEN: $({SEGREDO})", f"PS_MODEL: {a.modelo}", f"PS_PATH: {a.pasta}",
           f"PS_APPLY: '{'true' if a.aplicar else 'false'}'"]
    if a.url != 'https://pullschema.com': env.append(f"PS_URL: {a.url}")
    if a.tipo != 'auto': env.append(f"PS_KIND: {a.tipo}")
    if not a.aditivo: env.append("PS_ADDITIVE: 'false'")
    envs = '\n'.join('      ' + e for e in env)
    return f"""# Pull Schema — what the team merges into the database scripts goes to model {a.modelo}.
# The model's WRITE token in Pipelines → (this pipeline) → Edit → Variables → {SEGREDO}, marked as secret.
trigger:
  branches: {{ include: [{a.ramo}] }}
  paths: {{ include: [{a.pasta}] }}
pr: none
pool: {{ vmImage: ubuntu-latest }}
steps:
  - checkout: self
    fetchDepth: 0   # the history since the last synced commit
  - bash: |
      curl -fsSL https://raw.githubusercontent.com/pullschema/pull/{VERSAO}/evolve/evolve.sh -o "$(Agent.TempDirectory)/evolve.sh"
      bash "$(Agent.TempDirectory)/evolve.sh"
    displayName: Pull Schema — repository → model
    env:
{envs}
"""


def gitlab(a):
    var = [f'PS_MODEL: "{a.modelo}"', f'PS_PATH: "{a.pasta}"', f'PS_APPLY: "{"true" if a.aplicar else "false"}"']
    if a.url != 'https://pullschema.com': var.append(f'PS_URL: "{a.url}"')
    if a.tipo != 'auto': var.append(f'PS_KIND: "{a.tipo}"')
    if not a.aditivo: var.append('PS_ADDITIVE: "false"')
    vs = '\n'.join('    ' + v for v in var)
    return f"""# Pull Schema — what the team merges into the database scripts goes to model {a.modelo}.
# The model's WRITE token in Settings → CI/CD → Variables → {SEGREDO} (Masked and Protected).
# Include it in .gitlab-ci.yml:   include: '.gitlab/pullschema-evolve.yml'
pullschema-evolve:
  image: alpine:3.20
  variables:
    GIT_DEPTH: "0"   # the history since the last synced commit
{vs}
  rules:
    - if: '$CI_COMMIT_BRANCH == "{a.ramo}"'
      changes: ["{a.pasta}/**/*.sql"]
  before_script:
    - apk add --no-cache bash curl git python3 >/dev/null
  script:
    - export PS_TOKEN="${SEGREDO}"
    - curl -fsSL https://raw.githubusercontent.com/pullschema/pull/{VERSAO}/evolve/evolve.sh -o /tmp/evolve.sh
    - bash /tmp/evolve.sh
"""


DESTINO = {'github': '.github/workflows/pullschema-evolve.yml', 'azure': 'azure-pipelines-pullschema.yml',
           'gitlab': '.gitlab/pullschema-evolve.yml'}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--ci', required=True, choices=['github', 'azure', 'gitlab'])
    ap.add_argument('--model', '--modelo', dest='modelo', required=True)
    ap.add_argument('--folder', '--pasta', dest='pasta', required=True)
    ap.add_argument('--kind', '--tipo', dest='tipo', default='auto', choices=['auto', 'state', 'migrations'])
    ap.add_argument('--branch', '--ramo', dest='ramo', default='main')
    ap.add_argument('--apply', '--aplicar', dest='aplicar', action='store_true', help='applies (without it, the pipeline only shows the preview)')
    ap.add_argument('--no-additive', '--sem-aditivo', dest='aditivo', action='store_false', help='also applies what drops or changes')
    ap.add_argument('--url', default='https://pullschema.com')
    ap.add_argument('--repo', default='.')
    ap.add_argument('--output', '--saida', dest='saida')
    ap.add_argument('--force', '--forcar', dest='forcar', action='store_true')
    a = ap.parse_args()

    if not re.fullmatch(r'\d+', a.modelo): sys.exit('--model is the model number (the one in its address).')
    if not re.fullmatch(r'[\w./ -]+', a.pasta) or '..' in a.pasta.split('/'): sys.exit('--folder: a relative path inside the repository.')
    if not re.fullmatch(r'[\w./-]+', a.ramo): sys.exit('invalid --branch.')
    if not re.fullmatch(r'https://[\w.-]+(:\d+)?(/[\w./-]*)?|http://(localhost|127\.0\.0\.1)(:\d+)?', a.url): sys.exit('--url must be https://.')
    a.pasta = a.pasta.strip('/').replace('\\', '/') or '.'
    a.url = a.url.rstrip('/')
    if not os.path.isdir(os.path.join(a.repo, a.pasta)): sys.exit(f'Folder {a.pasta} does not exist in {os.path.abspath(a.repo)}.')

    texto = {'github': github, 'azure': azure, 'gitlab': gitlab}[a.ci](a)
    alvo = os.path.join(a.repo, a.saida or DESTINO[a.ci])
    if os.path.exists(alvo) and not a.forcar:
        sys.exit(f'{alvo} already exists. Show it to the person; to overwrite it, run again with --force.')
    os.makedirs(os.path.dirname(os.path.abspath(alvo)), exist_ok=True)
    with open(alvo, 'w', encoding='utf-8', newline='\n') as f:
        f.write(texto)
    print(f'written: {os.path.relpath(alvo, a.repo)}')
    print(f'secret to create in the CI: {SEGREDO} = a WRITE token for model {a.modelo} (Pull Schema → Tokens → WRITE token)')
    print('mode: ' + ('applies' if a.aplicar else 'preview only') + (', holds back what drops or changes' if a.aditivo else ', applies everything'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
