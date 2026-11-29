# Inventory DB App

A command-line stock tracker written in Java on plain **JDBC**, backed by the
embedded H2 SQL database. You create products, receive and ship stock, and ship
multi-line orders. Every change is a database **transaction**, and every change is
recorded in an append-only movement ledger that can be audited.

## CS concepts demonstrated

| Concept | Where |
|---|---|
| **ACID transactions:** `setAutoCommit(false)`, `commit`, `rollback` | `InventoryService.inTransaction` |
| **Atomicity across statements:** a multi-line order where one short line undoes every line | `InventoryService.shipOrder`, test `orderWithOneShortLineRollsBackEveryLine` |
| **Race conditions and how to avoid them:** check-and-decrement in a single guarded `UPDATE ... WHERE quantity + ? >= 0` instead of SELECT-then-UPDATE | `ProductRepository.applyDelta`, test `concurrentShipmentsNeverOversell` (8 threads, 160 attempts, 50 units) |
| **Isolation levels:** why READ COMMITTED plus a row-locking UPDATE is enough here | comment in `inTransaction` |
| **Integrity constraints in the schema:** `UNIQUE`, `CHECK (quantity >= 0)`, `FOREIGN KEY` | `Database.migrate` |
| **SQL-injection safety:** every query is a `PreparedStatement` with bound parameters | `ProductRepository` |
| **Event ledger / derived state:** quantity is a cached sum of movements; `audit` re-derives it with `LEFT JOIN ... GROUP BY ... HAVING` | `findLedgerMismatches` |
| **Exact money arithmetic:** integer cents and `BigDecimal` parsing, never `double` | `Main.parsePrice` |
| **Layering:** CLI, then service (transactions and rules), then repository (SQL) | package layout |

## Layout

```
src/main/java/dev/csprojects/inventory/
  Main.java                CLI parsing and output; exit codes 0 ok, 1 rule failure, 2 usage
  InventoryService.java    business operations, transaction template
  ProductRepository.java   SQL over a caller-supplied Connection
  Database.java            connection factory and schema migration
  Product.java, StockMovement.java, InventoryException.java
src/test/java/...          JUnit 5 tests on fresh in-memory H2 databases
```

## Build, run, test

Requires JDK 17+ and Maven.

```bash
mvn test                                   # run the 17 tests
mvn -q compile exec:java -Dexec.args="demo"
mvn -q compile exec:java -Dexec.args="list"
```

The database file is `./inventory.mv.db`. Use `--db <jdbc-url>` to point elsewhere,
for example `--db jdbc:h2:mem:x` for a throwaway run.

**No Maven Central access?** The `Makefile` has `offline-*` targets that use plain
`javac` with jars that are already installed. On Debian/Ubuntu,
`apt install junit5 libh2-java` provides them:

```bash
make offline-test
make offline-run ARGS="demo"
```

This project was verified that way: all 17 tests pass, with H2 2.2.220 and the
JUnit Platform 1.9.1 console runner.

## Commands

```
add SKU NAME PRICE [REORDER_LEVEL]   create a product (price like 12.50)
receive SKU QTY [REF]                add stock from a supplier
ship SKU QTY [REF]                   remove stock (fails if short)
adjust SKU DELTA [REF]               stock-take correction (+/-)
order REF SKU=QTY[,SKU=QTY...]       ship several lines atomically
list | low | history SKU | report | audit | demo
```

## Example session

```
$ inventory demo
loaded 3 demo products
$ inventory list
SKU        NAME                      PRICE    QTY REORDER
BOLT-M6    M6 bolt                    0.12    150     200  !
GAD-002    Gadget pro                29.50      8       5
WID-001    Blue widget                4.99     15      10
$ inventory order SO-7 WID-001=5,GAD-002=20
error: insufficient stock for GAD-002 (requested 20)     # WID-001 is untouched
$ inventory order SO-8 WID-001=5,GAD-002=3
order SO-8 shipped (2 lines)
$ inventory history WID-001
2026-11-28T20:46:11 RECEIVE    +40  PO-1001
2026-11-28T20:46:12 SHIP       -25  SO-5001
2026-11-28T20:46:18 SHIP        -5  SO-8
$ inventory report
total stock value: 215.40
$ inventory audit
ledger consistent
```

(`!` marks products at or below their reorder level.)

## Possible extensions

- Multiple warehouses with a `transfer` command: two rows updated in one transaction,
  with locks taken in a consistent order to avoid deadlocks.
- Optimistic locking with a `version` column, as an alternative to the guarded UPDATE.
- Purchase orders that auto-generate when stock drops below the reorder level.
- A connection pool (HikariCP), and a switch to PostgreSQL by changing only the JDBC URL.
- Versioned schema migrations with Flyway instead of `CREATE TABLE IF NOT EXISTS`.
- CSV import and export of products, using JDBC batch inserts (`addBatch`/`executeBatch`).
