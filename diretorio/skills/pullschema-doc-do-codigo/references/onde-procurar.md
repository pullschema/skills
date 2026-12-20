# Onde procurar no código

Comece amplo e afunile. O primeiro passo serve para qualquer linguagem:

```bash
grep -rnw --include='*.*' -e 'nome_da_tabela' CAMINHO_DO_REPO | grep -v -e node_modules -e vendor -e '\.min\.' | head -80
```

`-w` evita casar `pedido` dentro de `pedido_item`. Para cada coluna que interessa, repita com o nome da coluna restrito aos arquivos que a tabela apareceu. Pastas de dependência (`vendor/`, `node_modules/`, `bin/`, `obj/`, `target/`) quase nunca dizem nada sobre o negócio.

## O que procurar, em ordem de rendimento

### 1. Criação e evolução do banco

- Migrations: `migrations/`, `db/migrate/` (Rails), `Migrations/` (EF Core), `src/main/resources/db/migration` (Flyway), `liquibase/`, `alembic/versions/`, `database/migrations/` (Laravel e afins), scripts `.sql` soltos.
- O comentário da migration que criou ou alterou a coluna costuma ter o porquê. `git log -S 'nome_coluna' --oneline` acha o commit que a introduziu, e a mensagem dele também.

### 2. Escritas — de onde saem os valores aceitos

- SQL cru: `INSERT INTO tabela`, `UPDATE tabela SET coluna =`, `MERGE`. Em procedures, triggers e jobs também.
- ORM: o objeto mapeado e onde ele é salvo.
  - Java/JPA: `@Table(name = "x")`, `@Column(name = "y")`, `@Enumerated`, `@Convert`; o `Repository` e quem chama `save`.
  - C#/EF: `ToTable("x")`, `HasColumnName("y")`, `HasConversion`, `[Column("y")]`; `SaveChanges`.
  - Python: Django `db_table`, `choices=`; SQLAlchemy `__tablename__`, `Enum(...)`.
  - Ruby/Rails: `self.table_name`, `enum status: {...}`, `validates`.
  - PHP: Eloquent `$table`, `$casts`, `$fillable`; Doctrine `#[ORM\Column]`.
  - Node: Prisma `@@map`/`@map` e `enum`, TypeORM `@Entity("x")`/`@Column`, Sequelize `tableName`.
  - Delphi/VB legado: `SQL.Text :=`, `FieldByName('y')`, `ParamByName`.
- Transições de estado: procure cada lugar que grava a coluna de status e anote de qual valor para qual, e em que situação.

### 3. Constantes e enums que espelham a coluna

Muitas vezes o banco tem `int` ou `varchar` e o código tem a lista com nome:
`const STATUS_CANCELADO = 9`, `enum Situacao { Aberto = 1, ... }`, `CHOICES = [...]`, dicionários de tradução de código para texto, `CASE coluna WHEN 1 THEN 'Aberto'` em views e relatórios.

### 4. Validação

Validadores de formulário e de API (`@NotNull`, `@Size`, `[Required]`, `[StringLength]`, `validates`, regras de Laravel, Zod/Yup/Joi, `pattern`), máscaras de tela (CPF, CEP, telefone), checagens no serviço antes de gravar. Dizem obrigatoriedade de negócio (que pode ser mais forte que o `NOT NULL` do banco), formato, faixa e unicidade.

### 5. Telas — o nome lógico

O rótulo do campo no formulário ou na listagem: `<label>`, `placeholder`, chaves de tradução (`messages.pt.json`, `.resx`, `.po`, `strings.xml`), colunas de grade, cabeçalhos de relatório. É o nome que o usuário conhece.

### 6. Leituras e junções

`JOIN outra ON outra.id = t.coluna` e `WHERE t.coluna = outra.id` revelam FK implícita. Consultas de relatório revelam como a coluna é interpretada (soma, filtro de período, agrupamento) — e às vezes que ela é interpretada de dois jeitos diferentes em dois relatórios, o que é uma divergência.

### 7. Jobs, filas e integrações

Cron, workers, consumidores de fila, webhooks: quem preenche colunas "sozinhas" (`processado_em`, `tentativas`, `erro`), com que frequência, e o que acontece no erro. Integrações dizem de onde vem um dado externo (código do ERP, id do gateway).

### 8. Testes e dados de exemplo

Fixtures, seeds, factories: valores reais, casos de borda e o significado esperado em asserções (`assertEquals(9, pedido.status)` depois de cancelar).

## Coluna sem uso

Só afirme depois de procurar pelo nome da coluna no repositório inteiro (incluindo SQL em strings, views, procedures e relatórios) e não achar leitura nem escrita. Diga onde procurou. Coluna lida só por `SELECT *` não está "sem uso" — está sem uso conhecido.

## Ruído comum

- Código morto, pastas `old/`, `backup/`, `legado/`: confira se ainda é chamado antes de usar como evidência.
- Mesma tabela usada por dois sistemas: o repositório que você tem pode ser só um deles. Na dúvida, `confianca: media` e diga no texto de onde veio a conclusão.
- Comentário desatualizado: o código manda mais que o comentário ao lado dele.
