# RevertDrill

[![Rollback gate](https://github.com/ahmedsyedajaz8-art/RevertDrill/actions/workflows/rollback.yml/badge.svg?branch=main&event=push)](https://github.com/ahmedsyedajaz8-art/RevertDrill/actions/workflows/rollback.yml)

**Can the previous application version still handle orders after a database migration?**

A migration can pass every check in the new release and still make an emergency rollback impossible. RevertDrill tests that gap on **SQLite and PostgreSQL**. It switches application queries without undoing the schema change. A failed check exits nonzero so CI can stop a release.

[Run locally](#run-locally) · [Release SQL](./releases) · [Jenkins pipeline](./Jenkinsfile) · [GitHub Actions](./.github/workflows/rollback.yml)

![SQLite rollback report: both upgrades pass, but the renamed column breaks the first version 1 read.](./docs/rollback-report.png)

## Two migrations, two decisions

| Candidate | New version | Old version after rollback | Release check |
| --- | --- | --- | --- |
| `v2`: add currency with an INR default | Works | Reads and writes orders | PASS (0) |
| `rename`: also rename the total | Works | Cannot read `total_paise` | BLOCK (1) |

The rename is an intentional negative control. Compare the [old query](./releases/v1/read.sql) with the [new query](./releases/rename/read.sql). A compatible alternative is to expose `total_paise AS amount_paise` in the new query and keep writing to the original column until every old application instance is retired.

## Architecture

```mermaid
flowchart TD
    A[GitHub Actions or Jenkins] --> B[Build Docker runner]
    B --> C[Run regression suite]
    C --> D[SQLite: temporary database file]
    C --> E[PostgreSQL 16: isolated schema]
    D --> F[Release checks]
    E --> F
    F --> G[Archive HTML and JSON per engine]
    G --> H{Both compatible?}
    H -->|Yes| I[Pass release gate]
    H -->|No| J[Block release]
```

Each candidate starts with empty test data. Every phase opens a fresh connection to the same database or schema, so it only sees committed writes.

```mermaid
sequenceDiagram
    participant V1 as Version 1
    participant DB as Orders database
    participant V2 as Version 2
    V1->>DB: Create schema and order O-101 (₹249)
    V2->>DB: Apply migration
    V2->>DB: Read O-101, write O-102 (₹799), verify both
    Note over V1,V2: Roll back the application, not the schema
    V1->>DB: Read both orders with the original query
    alt Original column still exists
        V1->>DB: Write O-103 (₹125) and verify totals
        V2->>DB: Verify all three totals and currencies
    else Column renamed
        DB-->>V1: Missing total_paise → block and skip remaining checks
    end
```

This is a compatibility rehearsal using SQL files, not a service deployment, database downgrade, backup restore or production traffic test. It checks three example orders, not every possible access pattern.

## Run locally

From this directory use Python 3.10+ with SQLite 3.25+. No packages are needed for SQLite. Use `py` on Windows or `python3` on Linux/macOS.

```powershell
py drill.py demo
Start-Process .\reports\index.html
py -m unittest discover -s tests -v
```

The demo succeeds only when **both** expected outcomes occur. For a release decision, use **check** instead:

```powershell
py drill.py check --candidate v2 --out reports-pass
$LASTEXITCODE
py drill.py check --candidate rename --out reports-block
$LASTEXITCODE
```

Each run writes `index.html` and `results.json` under the output directory. Reusing a directory replaces its previous report. JSON includes the database engine and version, UTC timestamp, verdict, first failed step and error. The eight SQLite tests run by default; three integration tests require the PostgreSQL opt-in below.

## PostgreSQL

Use a **dedicated disposable test database** and a role with permission to create schemas. The runner creates a random schema for each candidate and drops it on exit. This isolates these fixtures, not arbitrary SQL: only run trusted migrations. Never point the runner at production. Use standard libpq settings (e.g. a local password file) rather than committing credentials.

```powershell
py -m pip install -r requirements-postgres.txt
$env:PGHOST = "127.0.0.1"
$env:PGPORT = "5432"
$env:PGDATABASE = "drill"
$env:PGUSER = "drill"
py drill.py demo --engine postgres --out reports-postgres
$env:REVERTDRILL_TEST_POSTGRES = "1"
py -m unittest discover -s tests -v
```

## Docker and CI

With a local Linux Docker daemon and Bash, run from the repository root:

```bash
docker build -t revertdrill:local .
bash ci/check.sh revertdrill:local v2 reports-pass
bash ci/check.sh revertdrill:local rename reports-block  # expected exit 1
```

The [shared CI script](./ci/check.sh) starts a disposable PostgreSQL 16 container on an internal Docker network without publishing a port. It runs all 11 tests, then checks the selected candidate on both engines. The SQLite check has no network. Inspect `sqlite/index.html` and `postgres/index.html` in the chosen output directory. A cleanup trap removes the database container and network.

For just the SQLite demo on Windows with Docker Desktop running Linux containers:

```powershell
docker build -t revertdrill:local .
New-Item -ItemType Directory -Force reports | Out-Null
docker run --rm --network none -v "${PWD}/reports:/app/reports" revertdrill:local demo
```

**GitHub Actions:** Pushes and pull requests check `v2`. Under **Actions → Rollback gate → Run workflow**, select `rename` to reproduce a blocked release. Download the **rollback-reports** artifact even on failure.

**Jenkins:** Use a trusted Linux agent with Bash, Docker access and a workspace the daemon can mount. Create a Pipeline from SCM with the repository root [Jenkinsfile](./Jenkinsfile). Run once to load parameters. Under **Build with Parameters**, select `rename` for a red build, then `v2` for green. Both archive per-engine reports under the build number. Docker access is highly privileged; do not let untrusted jobs run on that agent.

## Try a data failure

In a working copy, change the default in [the safe migration](./releases/v2/migrate.sql) from `INR` to `USD`. Run `py drill.py check`. The upgrade fails because the existing order has the wrong currency, even though the SQL executed successfully. Restore the default and rerun to see all six steps pass.
