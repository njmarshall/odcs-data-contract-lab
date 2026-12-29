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
   `type: sql` rule on `settlements` with `method: reconciliation`. ODCS also has a
   `relationships` field for foreign keys, which this harness does not run. A sum across two
   tables still needs SQL, so the query is the only place that says the rule reads both.

5. **The reconciliation rule is sensitive.** Changing one payment by one cent made the
   rule report one bad settlement.

6. **Tool note.** DuckDB 2.0 removed `fetchone()` on relations. `con.execute(...)` still
   works. Pin library versions.

7. **One typo, two identical errors.** The schema reaches a property through two paths, so a misspelled key like `logicalTyp` was reported twice. The loader removes repeated messages and keeps their order.

## Day 2 (harness)

1. **DuckDB matches typed CSV columns by position, not name.** When the CSV is loaded
   with the contract's column types, the header names are not compared. A renamed column
   still lands in the right slot, but two swapped columns would land in the wrong ones. The harness checks the header before
   loading.

2. **Count the checks.** The harness builds 25 checks from the fintech contract, and a
   test asserts that exact count. This catches a regression, where a rule that used to
   become a check stops becoming one. It does not catch rules the builder never handled.
   Quality rules whose type is not sql, and property fields other than required, unique,
   enum and pattern, are skipped without any message, and adding one leaves the count
   unchanged. To see those, the builder would need to report what it skipped.

3. **One bad value can break more than one rule.** A negative amount on a captured
   payment also breaks the settlement reconciliation. Failure reports need to help the
   reader tell the cause from the side effect.

4. **The same rule can be written two ways.** ODCS allows `unique: true` on a property
   and also a SQL quality rule that checks the same thing. Both styles exist in this
   contract. Teams need a style rule for which to use.

5. **The demo catches 6 of 8 breaking changes.** It misses `amounts_in_cents`: every
   amount is wrong by 100 times, but the tables still agree with each other. The amount
   description says the value is in the major unit, but no rule checks it. A documented
   requirement is not a verified requirement. It also misses `currency_mismatch`: one
   payment's currency no longer matches its settlement's, but both codes are in the enum
   and no rule compares them. Each value is valid alone, and the contract has no rule for
   how the values relate.

6. **Allowed is not the same as tested.** The contract allows `USD`, but no row in the
   generated data uses it. The generator picks one currency at random for each merchant,
   and with this seed none of the 8 merchants got `USD`. Supporting a value in a
   contract does not mean the test data uses it.

## Day 3 (CI gate)

1. **The gate works both ways.** It passes on `main` and fails on a branch where the
   producer renames `amount` to `amt`.

2. **One cause, many failures.** That one renamed column caused 14 failed tests and 28
   errors in CI, because most tests load the same file. A reader has to dig to find the
   single cause. A gate should fail fast on header errors so the build shows one clear
   cause.

## Day 4 (review of the gate)

1. **The gate was not reading the delivered files.** The tests made their own clean data on
   every run. With a renamed column and an `XYZ` currency in `data/fintech/payments.csv`,
   all 55 tests still passed. The gate tested the generator, not a delivery. Now
   `contract_lab.gate` reads the committed files, and CI no longer regenerates them first.

2. **Empty files passed every check.** Each rule counts bad rows, and an empty file has no
   bad rows. Loading now fails when a file has no rows. A missing file or a value of the
   wrong type also gives a clear contract error instead of a raw crash.

3. **One cause, one failure.** The gate runs before the test suite and stops at the first
   load problem, so a renamed column now gives one clear message in place of 42.

## Day 5 (no silent skips, number limits)

1. **A skipped rule looks like a passed rule.** The harness ignored library rules, custom rules,
   number limits, relationships, and rules on a column. Now it stops and names each one. This
   replaces the weakness in Day 2 item 2, where only the number of checks was counted.

2. **YAML can drop rules too.** With two `quality` blocks on one table, YAML loading keeps only
   the last one and says nothing. The loader now refuses a repeated key.

3. **ODCS defines the limit, not the number.** `maximum` is a standard field. The value must come
   from the business.

4. **A loose limit catches nothing.** With a maximum of 1,000,000, dollars sent as cents still
   pass, because the largest wrong amount is 49,665.00. With a maximum of 1,000, 294 of the 300
   payments fail. The rule was enforced both times. Only one number was useful.

5. **A standard field is worth more than the same rule in SQL.** `amount > 0` was a SQL rule. As
   `exclusiveMinimum: 0`, the harness can read the limit, show the bad rows, and work out the
   boundary tests. From SQL text it can do none of these.

6. **Tests that follow the contract also follow its mistakes.** If someone types one zero too
   many, the boundary tests move with it and pass. So the contract change itself must be
   visible, with a new version, for a person to approve.

7. **Loading changed values without a message.** 238.084 became 238.08. The gate now compares the
   text in the file with the loaded value.

8. **A review found gaps in the new checks.** The change check missed swapped columns and a new
   rule with a repeated name. The load check missed 4.4 in a whole number column, a time in a date
   column, a time zone offset, and nanoseconds. Three broken contracts crashed with a Python error.
   All are fixed and have tests. The first version of each check passed its own tests, so a second
   review was needed.

## Day 6 (a useful limit)

1. **The limit moved from 1,000,000 to 1,000.** The same standard field now catches dollars sent as
   cents: 294 of 300 payments fail. The demo goes from 6 of 8 to 7 of 8. The harness did not
   change. Only the business number did.

2. **No value is not a pass.** A `mustNotBe: 0` rule passed when its query returned NULL, because
   NULL is not 0. A rule with no value now fails.

## Day 7 (rules that link two tables)

1. **A valid value can still be wrong.** A payment in EUR inside a GBP settlement passed every
   check, because both codes are allowed. Rules now compare currency and merchant, keep failed
   payments out of settlements, and reject a settlement dated before its payment.

2. **Catching more moved the limits.** The demo now catches 8 of 10. It misses a whole batch that
   never arrives, and two errors that cancel each other. What is left in the files agrees with
   itself, so catching these needs a source outside the files.

## Day 8 (compared with the official tool)

1. **A declared type is not always the type used.** Data Contract CLI 1.3.1 reads a CSV
   `number` column as DOUBLE, even when the contract says DECIMAL(12,2). It rejected the clean
   data. Test a gate on good data first, then on bad data.

2. **With a small fix, the official tool does as well on the demo.** After casting two money
   columns in one SQL rule, it catches the same 8 changes and misses the same 2, with no
   harness code. For most teams it is the better place to start.

3. **A workaround can hide a problem.** A cast to 2 decimal places rounded a third decimal
   away. Casting to 6 places keeps it.

Full results: [cli-comparison.md](cli-comparison.md).
