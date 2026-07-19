# Migrations

`schema.sql` (one level up) is the full, current schema — it runs
automatically on every boot and is safe to re-run (everything uses
`IF NOT EXISTS`), so a fresh deployment just needs that one file.

This folder tracks the history of schema changes over time for
reference and for anyone auditing what changed and when. When you
change the schema:

1. Add a new file here: `000N_description.sql` (next number, short
   description), containing only the new `ALTER TABLE` / `CREATE
   TABLE` statements for that change.
2. Also apply the same change to `../schema.sql` so fresh installs
   still get the full up-to-date schema in one shot, and to
   `../schema_sqlite.sql` (the SQLite dialect of the same schema, used
   automatically whenever `POSTGRES_DSN` isn't set).

`0001_initial.sql` is a snapshot of the original schema this project
shipped with.
