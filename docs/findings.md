# Findings log

Running notes, written as we build. These feed the article. This is an experiment
with synthetic data, not production experience.

## Day 1 (fintech contract)

1. **Version drift in the public docs.** The ODCS GitHub README and Wikipedia still said
   v3.0.2. The official changelog lists v3.2.0 as the approved release. Lesson: pin the
   JSON Schema file in the repo and check the changelog, not secondary pages.

2. **The official JSON Schema is strict.** It uses `unevaluatedProperties: false`, so a
   misspelled field fails validation. A test where `logicalType` was set to an invalid
   value was rejected. Good for catching typos in contracts.

3. **Money and floating point.** Without the contract's types, DuckDB guessed `amount`
   as DOUBLE. Summing doubles for a reconciliation rule can produce false mismatches.
   Loading the CSV with the contract's `physicalType` (DECIMAL(12,2)) fixed this.
   Lesson: the contract's types must drive how data is loaded, not just document it.

4. **Cross table rules fit, but only as raw SQL.** ODCS quality rules live on one schema
   object. The settlement reconciliation compares two tables, so it is written as a
   `type: sql` rule on `settlements` with `method: reconciliation`. It works, but the
   contract cannot say formally that the rule depends on `payments`. Now the SQL
   is the only place that says the rule reads both tables.

5. **The reconciliation rule is sensitive.** Changing one payment by one cent made the
   rule report one bad settlement.

6. **Tool note.** DuckDB 2.0 removed `fetchone()` on relations. `con.execute(...)` still
   works. Pin library versions.

7. **One typo, two identical errors.** The schema reaches a property through two paths, so a misspelled key like `logicalTyp` was reported twice. The loader removes repeated messages and keeps their order.
