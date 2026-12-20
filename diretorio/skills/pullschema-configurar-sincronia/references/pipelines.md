# Modelos do pipeline

Troque os marcadores: `<MODELO>` (número do modelo), `<PASTA>` (pasta com os `.sql`), `<RAMO>` (onde o merge acontece) e `<APLICAR>` (`false` = só prévia; `true` = aplica). O arquivo nunca leva o token: só cita a variável secreta `PULLSCHEMA_WRITE_TOKEN`, que a pessoa cria no CI.

Opcionais, uma linha cada, só quando a pessoa pedir: `kind: state|migrations` (o padrão adivinha) e `additive: false` (aplica também o que apaga ou muda). No Azure e no GitLab, como variáveis `PS_KIND` e `PS_ADDITIVE`.

## GitHub — `.github/workflows/pullschema-evolve.yml`

Usa a Action pública `pullschema/pull/evolve@v1`.

```yaml
# Pull Schema — o que o time mergeou nos scripts do banco vai para o modelo <MODELO>.
# Token de ESCRITA do modelo em Settings → Secrets and variables → Actions → PULLSCHEMA_WRITE_TOKEN.
name: Pull Schema — repositório → modelo
on:
  push:
    branches: [<RAMO>]
    paths: ['<PASTA>/**.sql']
  workflow_dispatch:
jobs:
  evolve:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }   # o histórico desde o último commit sincronizado
      - uses: pullschema/pull/evolve@v1
        with:
          token: ${{ secrets.PULLSCHEMA_WRITE_TOKEN }}
          model: <MODELO>
          path: <PASTA>
          apply: <APLICAR>
```

## Azure DevOps — `azure-pipelines-pullschema.yml`

O passo baixa o `evolve.sh` do repositório público do Pull Schema numa tag fixa e o roda no agente.

```yaml
# Pull Schema — o que o time mergeou nos scripts do banco vai para o modelo <MODELO>.
# Token de ESCRITA do modelo em Pipelines → (este pipeline) → Edit → Variables → PULLSCHEMA_WRITE_TOKEN, marcado como secreto.
trigger:
  branches: { include: [<RAMO>] }
  paths: { include: [<PASTA>] }
pr: none
pool: { vmImage: ubuntu-latest }
steps:
  - checkout: self
    fetchDepth: 0   # o histórico desde o último commit sincronizado
  - bash: |
      curl -fsSL https://raw.githubusercontent.com/pullschema/pull/v1.5.2/evolve/evolve.sh -o "$(Agent.TempDirectory)/evolve.sh"
      bash "$(Agent.TempDirectory)/evolve.sh"
    displayName: Pull Schema — repositório → modelo
    env:
      PS_TOKEN: $(PULLSCHEMA_WRITE_TOKEN)
      PS_MODEL: <MODELO>
      PS_PATH: <PASTA>
      PS_APPLY: '<APLICAR>'
```

## GitLab — `.gitlab/pullschema-evolve.yml`

A pessoa inclui no `.gitlab-ci.yml` com `include: '.gitlab/pullschema-evolve.yml'`.

```yaml
# Pull Schema — o que o time mergeou nos scripts do banco vai para o modelo <MODELO>.
# Token de ESCRITA do modelo em Settings → CI/CD → Variables → PULLSCHEMA_WRITE_TOKEN (Masked e Protected).
pullschema-evolve:
  image: alpine:3.20
  variables:
    GIT_DEPTH: "0"   # o histórico desde o último commit sincronizado
    PS_MODEL: "<MODELO>"
    PS_PATH: "<PASTA>"
    PS_APPLY: "<APLICAR>"
  rules:
    - if: '$CI_COMMIT_BRANCH == "<RAMO>"'
      changes: ["<PASTA>/**/*.sql"]
  before_script:
    - apk add --no-cache bash curl git python3 >/dev/null
  script:
    - export PS_TOKEN="$PULLSCHEMA_WRITE_TOKEN"
    - curl -fsSL https://raw.githubusercontent.com/pullschema/pull/v1.5.2/evolve/evolve.sh -o /tmp/evolve.sh
    - bash /tmp/evolve.sh
```
