---
name: pullschema-configurar-sincronia
description: Liga um repositório de código ao modelo de dados do Pull Schema para que fiquem em sincronia sozinhos. Descobre onde estão os scripts do banco (projeto SSDT/.sqlproj, migrações Flyway, pasta de .sql), qual CI o repositório usa (GitHub Actions, Azure DevOps, GitLab) e o dialeto. Confere os pré-requisitos, diz qual token criar e onde guardar como segredo, sem nunca tocar no valor, e escreve o arquivo do pipeline que, a cada merge, manda ao modelo o que mudou nos scripts. Use quando a pessoa quiser "ligar o Pull Schema ao repositório", "sincronizar o modelo com o git", "configurar a esteira", "manter o modelo atualizado com os scripts do banco", "instalar a sincronia" ou perguntar o que precisa instalar para isso, mesmo sem dizer "skill".
---

# Configurar a sincronia repositório ⇄ modelo

O Pull Schema guarda o modelo de dados. O time guarda os scripts do banco no git. Este assistente liga os dois: depois dele, cada merge nos scripts chega ao modelo sem ninguém abrir a tela.

## O princípio que você explica à pessoa

**A sincronia roda no CI do próprio time, não nesta máquina e não no Pull Schema.** O runner do pipeline já tem git, bash, curl e python3. O Pull Schema nunca recebe credencial do Git nem do banco. O único segredo é um token de **ESCRITA** do modelo, guardado como variável secreta do CI.

Por isso **não há nada para instalar** na máquina da pessoa para a sincronia funcionar. O banco também não participa: os scripts do repositório bastam. Não ofereça instalar cliente de banco (sqlcmd, ODBC, Instant Client) para esse fim.

## Passo a passo

### 1. Descobrir

Leia o repositório (só ler; nada de rede, nada de segredo) e descubra:

| O quê | Como achar |
|---|---|
| **CI** | o remoto do git (`github.com`, `dev.azure.com`/`visualstudio.com`, `gitlab`) e os arquivos que já existem: `.github/workflows/`, `azure-pipelines*.yml`, `.gitlab-ci.yml` |
| **Pipelines existentes** | esses mesmos arquivos; procure neles `pullschema` para saber se o passo já está ligado |
| **Pasta do banco** | um `.sqlproj` (SSDT: um CREATE por objeto, tipo `state`); `V1__*.sql`, `V2__*.sql` (Flyway, tipo `migrations`); `changelog` do Liquibase; ou a pasta com mais `.sql` |
| **Dialeto** | o `DSP` do `.sqlproj` (SQL Server), o `flyway.conf` (`jdbc:postgresql`, `jdbc:mysql`, `jdbc:oracle`), ou a sintaxe dos `.sql` (`GO`/`[colchetes]`, `SERIAL`, `AUTO_INCREMENT`, `VARCHAR2`) |

Ignore `node_modules`, `bin`, `obj`, `vendor`, `dist`, `build` e afins.

Mostre à pessoa, em poucas linhas, o que achou, e **confirme a pasta do banco** quando houver mais de uma candidata ou quando o tipo for um palpite.

- **Já há passo do Pull Schema ligado:** diga isso e pergunte se ela quer trocar. Nunca escreva um segundo.
- **Liquibase em XML/YAML:** o passo lê só `.sql`. Diga isso.

### 2. Perguntar só o que falta

- **O número do modelo.** É o que aparece no endereço do modelo, em `pullschema.com/.../models/123`. Não invente.
- **O ramo** onde o merge acontece. O padrão é `main`.
- **Prévia ou aplicar.** Recomende começar com a **prévia** (o padrão): por uma semana, o pipeline mostra o que mudaria sem tocar no modelo. Depois a pessoa troca para aplicar.
- **Aditivo** (o padrão): o que apaga ou muda o que existe (DROP, renome, tipo, nulidade, PK) fica para revisão na tela, e o resto entra. Só desligue se a pessoa pedir.

### 3. O modelo já precisa estar alinhado

A primeira execução com `apply` **só marca o ponto de partida**: daquele commit em diante, cada merge manda o que mudou. O que já era diferente antes não vai.

Pergunte se o modelo já foi alinhado com o banco ou com o projeto. Se não foi, a ordem que funciona é esta:

1. **Importar** o projeto no Pull Schema (Importar → SQL / DACPAC), ou comparar com ele.
2. **Aplicar a deriva** pelo **Evoluir o modelo com um script**: tipos, nulidade, corpos de view e rotina.
3. **Aplicar as FKs** por último: nomes e colunas.

### 4. Escrever o arquivo do pipeline

Copie o modelo do CI de `references/pipelines.md` e troque os marcadores (`<MODELO>`, `<PASTA>`, `<RAMO>`, `<APLICAR>`) pelo que a pessoa confirmou. Valide antes de escrever:

- `<MODELO>` só dígitos;
- `<PASTA>` caminho relativo dentro do repositório, sem `..`, e que existe;
- `<RAMO>` sem espaço;
- `<APLICAR>` é `false` (prévia, o padrão) ou `true`.

| CI | Arquivo |
|---|---|
| GitHub | `.github/workflows/pullschema-evolve.yml` |
| Azure DevOps | `azure-pipelines-pullschema.yml` (a pessoa cria o pipeline apontando para ele) |
| GitLab | `.gitlab/pullschema-evolve.yml` (a pessoa inclui no `.gitlab-ci.yml`) |

Se o arquivo já existe, mostre-o à pessoa e só o substitua com o OK dela.

**Não faça commit nem push.** Mostre o arquivo e deixe a pessoa revisar e subir.

### 5. O segredo: a pessoa cria, você só diz onde

1. No Pull Schema: **Tokens → token de ESCRITA**, para este modelo. O token só aparece uma vez.
2. No CI, a variável secreta `PULLSCHEMA_WRITE_TOKEN`:

| CI | Onde criar | Marcar |
|---|---|---|
| GitHub | Settings → Secrets and variables → Actions → New repository secret | — |
| Azure DevOps | no pipeline, Edit → Variables | *Keep this value secret* |
| GitLab | Settings → CI/CD → Variables | *Masked* e *Protected* |

**Nunca peça o token, nunca o escreva em arquivo, nunca o coloque no comando.** Se a pessoa colar o valor na conversa, diga que ele foi exposto e que é melhor revogar e criar outro.

### 6. Fechar

Resuma em três linhas:
- o arquivo escrito;
- o segredo a criar;
- o que acontece no próximo merge: na primeira execução, a marca do ponto de partida, e depois a prévia ou a aplicação.

Diga também como acompanhar: o resumo de cada execução aparece no próprio CI, e no Pull Schema, cada aplicação guarda uma versão do modelo antes, para desfazer.

## O que mais existe, se a pessoa perguntar

- **Modelo → repositório:** o PR com a migração escrita, quando o modelo muda na tela. O arquivo pronto está na tela **Git** do modelo, com o desenho de pastas escolhido lá. Não o recrie aqui.
- **Banco → alerta:** a vigia compara o banco de QA com o modelo e avisa da divergência. Ela precisa do cliente do banco no runner, como sqlcmd, psql, mysql, Instant Client, SnowSQL ou bq, e de um runner com rede até o banco.
- **Código → dicionário:** a skill `pullschema-doc-do-codigo` documenta as tabelas lendo o código do sistema.

## Referência rápida do passo

| Entrada | Padrão | O que é |
|---|---|---|
| `path` / `PS_PATH` | `db` | pasta com os `.sql` |
| `kind` / `PS_KIND` | `auto` | `state` (SSDT, um CREATE por objeto) ou `migrations` (um arquivo novo por mudança) |
| `apply` / `PS_APPLY` | `false` | `true` aplica; sem isso, só prévia |
| `additive` / `PS_ADDITIVE` | `true` | retém o que apaga ou muda |
| `base` / `PS_BASE` | o último sincronizado | commit de onde recomeçar |

A ajuda completa está em https://pullschema.com/ajuda/git, na seção "O passo pronto".
