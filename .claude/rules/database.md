# Database

## Schema Changes
- Change the schema only through migrations. Never edit the database by hand.
- Make migrations incremental and reversible.
- Never drop a table or column that contains data without explicit approval. Migrate the data first, then change the schema.
- Back up the database before running migrations in any shared environment.

## Seeding
- Provide seed scripts that populate development and test databases with fake data.
- Never seed production with fake data.

## Backups
- Back up regularly and automatically.
- Store backups encrypted and on separate storage from the primary data.
- Define a retention period and monitor that backups and restores succeed.

## Access
- Give each service database credentials with only the permissions it needs.
- Use parameterized queries only.
