# Where to look in the code

Start wide and narrow down. The first step works for any language: search the whole repository for the table name as a whole word (so `order` does not match inside `order_item`), skipping dependency folders (`vendor/`, `node_modules/`, `bin/`, `obj/`, `target/`) and minified files, which almost never say anything about the business. Then, for each column of interest, search for the column name in the files where the table appeared.

## What to look for, by how much it pays off

### 1. Database creation and evolution

- Migrations: `migrations/`, `db/migrate/` (Rails), `Migrations/` (EF Core), `src/main/resources/db/migration` (Flyway), `liquibase/`, `alembic/versions/`, `database/migrations/` (Laravel and similar), loose `.sql` scripts.
- The comment in the migration that created or changed the column often holds the reason. The version history can point to the commit that introduced the column, and its message helps too.

### 2. Writes — where accepted values come from

- Raw SQL: `INSERT INTO table`, `UPDATE table SET column =`, `MERGE`. In procedures, triggers and jobs as well.
- ORM: the mapped object and where it is saved.
  - Java/JPA: `@Table(name = "x")`, `@Column(name = "y")`, `@Enumerated`, `@Convert`; the `Repository` and whoever calls `save`.
  - C#/EF: `ToTable("x")`, `HasColumnName("y")`, `HasConversion`, `[Column("y")]`; `SaveChanges`.
  - Python: Django `db_table`, `choices=`; SQLAlchemy `__tablename__`, `Enum(...)`.
  - Ruby/Rails: `self.table_name`, `enum status: {...}`, `validates`.
  - PHP: the Eloquent model's table, casts and fillable properties; Doctrine `#[ORM\Column]`.
  - Node: Prisma `@@map`/`@map` and `enum`, TypeORM `@Entity("x")`/`@Column`, Sequelize `tableName`.
  - Legacy Delphi/VB: `SQL.Text :=`, `FieldByName('y')`, `ParamByName`.
- State transitions: find every place that writes the status column and note from which value to which, and in what situation.

### 3. Constants and enums that mirror the column

The database often has an `int` or a `varchar` while the code has the named list: `const STATUS_CANCELLED = 9`, `enum Status { Open = 1, ... }`, `CHOICES = [...]`, dictionaries that translate codes into text, `CASE column WHEN 1 THEN 'Open'` in views and reports.

### 4. Validation

Form and API validators (`@NotNull`, `@Size`, `[Required]`, `[StringLength]`, `validates`, Laravel rules, Zod/Yup/Joi, `pattern`), input masks (national ID, postcode, phone), checks in the service before saving. They tell business-required (which can be stronger than the database's `NOT NULL`), format, range and uniqueness.

### 5. Screens — the logical name

The field label on the form or the list: `<label>`, `placeholder`, translation keys (`messages.en.json`, `.resx`, `.po`, `strings.xml`), grid columns, report headers. It is the name the user knows.

### 6. Reads and joins

`JOIN other ON other.id = t.column` and `WHERE t.column = other.id` reveal an implicit FK. Report queries reveal how the column is interpreted (sum, period filter, grouping) — and sometimes that it is interpreted two different ways in two reports, which is a divergence.

### 7. Jobs, queues and integrations

Schedulers, workers, queue consumers, webhooks: who fills columns "by themselves" (`processed_at`, `attempts`, `error`), how often, and what happens on failure. Integrations tell where an external value comes from (ERP code, payment gateway id).

### 8. Tests and sample data

Fixtures, seeds, factories: real values, edge cases and the expected meaning in assertions (`assertEquals(9, order.status)` after cancelling).

## Modules, for subject areas

The grouping a team recognizes is the code's, not the table prefix's. Look, in this order:

- the top-level folders or namespaces of the application (`src/Billing`, `com.acme.claims`, `app/Http/Controllers/Finance`);
- the menu or the route table (`routes/web.php`, `urls.py`, the Angular/React router, the sidebar component) — the menu labels are the business names. In many older systems the menu lives in the DATABASE (MENU, MENU_IDIOMA, FUNCIONALIDADE tables), not in the code: read it there if you can, only to name the areas; it is optional;
- the modules of a monolith's build (Maven modules, .NET projects in the solution, Django apps, Rails engines);
- per table, which of those modules **writes** it (INSERT/UPDATE, `save()`, repository) — that is its home area; a table written by one module and read by all is shared registry.

`scripts/writers.py CODE_DIR --model MODEL.pullschema.json` does that count for you: SQL writes, ORM mappings and the model's own procedures and triggers, grouped by the folder of the nearest project file (.csproj, package.json, pom.xml…), into a CSV with the owner module of each table. A hand-rolled data layer that receives the table name (`makeSql.doInsert("ORDERS")`, `repo.Save("ORDERS", …)`) needs `--pattern` with that call and one group for the name. What is still without a write is loaded by procedure, ETL or dynamic SQL: place it by name family with `medium` confidence, or ask.

Counting, per module, the tables it writes gives the areas; the evidence for an area is the folder or menu that defines it.

## Unused column

Only claim it after searching for the column name across the whole repository (including SQL inside strings, views, procedures and reports) and finding no read and no write. Say where you looked. A column read only through `SELECT *` is not "unused" — it has no known use.

## Common noise

- Dead code, `old/`, `backup/`, `legacy/` folders: check whether it is still called before using it as evidence.
- The same table used by two systems: the repository you have may be only one of them. When in doubt, `confianca: media`, and say in the text where the conclusion came from.
- Outdated comments: the code wins over the comment next to it.
