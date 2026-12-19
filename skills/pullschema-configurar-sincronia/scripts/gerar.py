#!/usr/bin/env python3
"""Escreve o arquivo do pipeline que liga o repositório ao modelo do Pull Schema.

    python3 gerar.py --ci github|azure|gitlab --modelo 123 --pasta Database/DbProduto \
                     [--tipo auto|state|migrations] [--ramo main] [--aplicar] [--sem-aditivo] \
                     [--url https://pullschema.com] [--repo .] [--saida caminho] [--forcar]

Escreve UM arquivo, o passo "repositório → modelo" (evolve), e imprime o caminho e o segredo a criar.
Nunca escreve token nem outro segredo: o arquivo só cita a variável secreta (PULLSCHEMA_WRITE_TOKEN), que a
pessoa cria no CI. Se o arquivo já existe, só o sobrescreve com --forcar.

O caminho inverso (modelo → repositório, o PR com a migração) já tem o arquivo pronto na tela Git do modelo,
com o desenho de pastas escolhido lá; este script não o duplica.
"""
import argparse
import os
import re
import sys

VERSAO = 'v1.5.2'   # a tag da Action com o passo evolve
SEGREDO = 'PULLSCHEMA_WRITE_TOKEN'


def github(a):
    gatilho = f"'{a.pasta}/**.sql'" if a.pasta != '.' else "'**.sql'"
    extra = ''
    if a.url != 'https://pullschema.com': extra += f"\n          url: {a.url}"
    if a.tipo != 'auto': extra += f"\n          kind: {a.tipo}"
    if not a.aditivo: extra += "\n          additive: false"
    return f"""# Pull Schema — o que o time mergeou nos scripts do banco vai para o modelo {a.modelo}.
# Token de ESCRITA do modelo em Settings → Secrets and variables → Actions → {SEGREDO}.
name: Pull Schema — repositório → modelo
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
        with: {{ fetch-depth: 0 }}   # o histórico desde o último commit sincronizado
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
    return f"""# Pull Schema — o que o time mergeou nos scripts do banco vai para o modelo {a.modelo}.
# Token de ESCRITA do modelo em Pipelines → (este pipeline) → Edit → Variables → {SEGREDO}, marcado como secreto.
trigger:
  branches: {{ include: [{a.ramo}] }}
  paths: {{ include: [{a.pasta}] }}
pr: none
pool: {{ vmImage: ubuntu-latest }}
steps:
  - checkout: self
    fetchDepth: 0   # o histórico desde o último commit sincronizado
  - bash: |
      curl -fsSL https://raw.githubusercontent.com/pullschema/pull/{VERSAO}/evolve/evolve.sh -o "$(Agent.TempDirectory)/evolve.sh"
      bash "$(Agent.TempDirectory)/evolve.sh"
    displayName: Pull Schema — repositório → modelo
    env:
{envs}
"""


def gitlab(a):
    var = [f'PS_MODEL: "{a.modelo}"', f'PS_PATH: "{a.pasta}"', f'PS_APPLY: "{"true" if a.aplicar else "false"}"']
    if a.url != 'https://pullschema.com': var.append(f'PS_URL: "{a.url}"')
    if a.tipo != 'auto': var.append(f'PS_KIND: "{a.tipo}"')
    if not a.aditivo: var.append('PS_ADDITIVE: "false"')
    vs = '\n'.join('    ' + v for v in var)
    return f"""# Pull Schema — o que o time mergeou nos scripts do banco vai para o modelo {a.modelo}.
# Token de ESCRITA do modelo em Settings → CI/CD → Variables → {SEGREDO} (Masked e Protected).
# Inclua no .gitlab-ci.yml:   include: '.gitlab/pullschema-evolve.yml'
pullschema-evolve:
  image: alpine:3.20
  variables:
    GIT_DEPTH: "0"   # o histórico desde o último commit sincronizado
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
    ap.add_argument('--modelo', required=True)
    ap.add_argument('--pasta', required=True)
    ap.add_argument('--tipo', default='auto', choices=['auto', 'state', 'migrations'])
    ap.add_argument('--ramo', default='main')
    ap.add_argument('--aplicar', action='store_true', help='aplica (sem isto, o pipeline só mostra a prévia)')
    ap.add_argument('--sem-aditivo', dest='aditivo', action='store_false', help='aplica também o que apaga ou muda')
    ap.add_argument('--url', default='https://pullschema.com')
    ap.add_argument('--repo', default='.')
    ap.add_argument('--saida')
    ap.add_argument('--forcar', action='store_true')
    a = ap.parse_args()

    if not re.fullmatch(r'\d+', a.modelo): sys.exit('--modelo é o número do modelo (o que aparece no endereço dele).')
    if not re.fullmatch(r'[\w./ -]+', a.pasta) or '..' in a.pasta.split('/'): sys.exit('--pasta: caminho relativo dentro do repositório.')
    if not re.fullmatch(r'[\w./-]+', a.ramo): sys.exit('--ramo inválido.')
    if not re.fullmatch(r'https://[\w.-]+(:\d+)?(/[\w./-]*)?|http://(localhost|127\.0\.0\.1)(:\d+)?', a.url): sys.exit('--url precisa ser https://.')
    a.pasta = a.pasta.strip('/').replace('\\', '/') or '.'
    a.url = a.url.rstrip('/')
    if not os.path.isdir(os.path.join(a.repo, a.pasta)): sys.exit(f'A pasta {a.pasta} não existe em {os.path.abspath(a.repo)}.')

    texto = {'github': github, 'azure': azure, 'gitlab': gitlab}[a.ci](a)
    alvo = os.path.join(a.repo, a.saida or DESTINO[a.ci])
    if os.path.exists(alvo) and not a.forcar:
        sys.exit(f'{alvo} já existe. Mostre-o à pessoa; para sobrescrever, rode de novo com --forcar.')
    os.makedirs(os.path.dirname(os.path.abspath(alvo)), exist_ok=True)
    with open(alvo, 'w', encoding='utf-8', newline='\n') as f:
        f.write(texto)
    print(f'escrito: {os.path.relpath(alvo, a.repo)}')
    print(f'segredo a criar no CI: {SEGREDO} = um token de ESCRITA do modelo {a.modelo} (Pull Schema → Tokens → token de ESCRITA)')
    print('modo: ' + ('aplica' if a.aplicar else 'só prévia') + (', retém o que apaga ou muda' if a.aditivo else ', aplica tudo'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
