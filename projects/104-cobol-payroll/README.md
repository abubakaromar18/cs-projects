# 104 · COBOL Payroll

A classic **batch payroll run** written in COBOL, the way it was done on
mainframes for decades. It reads a file of fixed-width employee records, rejects
bad ones, sorts the rest by department, works out each person's weekly pay and
deductions, and prints a paginated **payroll register** with department
subtotals and a grand-total page.

```
RUN DATE: 2026-12-11                    WEEKLY PAYROLL REGISTER                               PAGE:   3
DEPARTMENT: OPS

EMP-ID  EMPLOYEE NAME        T  HOURS      GROSS     401(K)    FED TAX     ST TAX       FICA    NET PAY
-------------------------------------------------------------------------------------------------------
200031  Tomas Okafor         H  40.00     896.00      44.80      60.12      42.13      68.54     680.41
200077  Priya Raman          H  52.00   1,223.80       0.00     108.57      60.58      93.63     961.02
200145  Diego Alvarez        H  36.75     683.55      13.67      41.99      33.16      52.29     542.44
200290  Sofia Petrova        S          1,175.00      70.50      90.68      54.67      89.89     869.26
-------------------------------------------------------------------------------------------------------
** DEPT OPS TOTAL (4 EMPLOYEES)         3,978.35     128.97     301.36     190.54     304.35   3,053.13
```

Rejected input goes to its own listing, with the input line number:

```
 LINE  REASON                    RECORD IMAGE
-------------------------------------------------------------------------------------
    9  INVALID PAY TYPE          200333Nora Lindqvist           OPS X0000023000400004
   16  HOURS EXCEED 168          100999Night Owl                ENG H0000030001750000
   28  INVALID EMPLOYEE ID       00A123Bad Id Record            OPSH00000200000400000
```

## Key CS concepts

| Concept | Where |
|---|---|
| **Fixed-width record layouts** with implied decimal points (`PIC 9(7)V99`): `0000019750` is 197.50, with no float or separator. | `copybooks/EMPREC.cpy` |
| **Exact decimal arithmetic**: COBOL computes in base 10, so 0.1 + 0.2 really is 0.3. `ROUNDED` gives half-away-from-zero cent rounding, which matters for money. | `src/PAYCALC.cbl` |
| **Copybooks** (shared record definitions pulled in with `COPY`) act as the interface contract between programs. | `copybooks/` |
| **Separately compiled subprogram** called with `CALL … USING` (pass by reference). The calculation has no I/O, so it can be unit tested on its own. | `PAYCALC`, `PAYLINK.cpy` |
| **Table lookup**: the tax brackets are a literal table laid over an `OCCURS` array with `REDEFINES`, then searched with `SEARCH`. | `FED-TABLE` in PAYCALC |
| **SORT with INPUT/OUTPUT PROCEDUREs**: records are validated *on the way into* the sort and reported *on the way out*, with no intermediate files. | `0000-MAIN` in PAYROLL |
| **Control-break processing**: when the department changes, print a subtotal, roll it up, and reset. `ADD CORRESPONDING` and `MOVE CORRESPONDING` move all six money columns in one statement. | `5000-DEPT-BREAK` |
| **Report pagination**: line counting, page overflow, repeated headings, form-feed page ejects. | `4000-NEW-PAGE` |
| **Input validation** and a reject file instead of a crash. The first failing rule wins (`EVALUATE TRUE`). | `2200-VALIDATE-RECORD` |
| **Batch conventions**: return codes 0 (clean), 4 (warnings) and 12 (abend), plus environment variables used like JCL DD names for file assignment. | `8000-FINALIZE`, `1100-GET-PARAMETERS` |

## Pay rules

All rules are applied to one **weekly** pay period.

| Item | Rule |
|---|---|
| Hourly gross | first 40 h × rate + hours over 40 × rate × 1.5 |
| Salaried gross | annual salary ÷ 52 |
| 401(k) | gross × percent (0–50). This is pre-tax, so it lowers taxable pay. |
| Federal tax | made-up bracket table on taxable pay: 0 up to 250; 10 % over 250; 75 + 15 % over 1,000; 300 + 24 % over 2,500 |
| State tax | 4.95 % of taxable pay |
| FICA | Social Security 6.2 % + Medicare 1.45 % of gross (no wage cap) |
| Net | gross − all deductions |

> The tax table is invented for teaching. It is **not** real withholding guidance.

## Layout

```
src/PAYROLL.cbl        main batch program: validate → sort → register
src/PAYCALC.cbl        pay calculation subprogram (pure, no I/O)
copybooks/EMPREC.cpy   52-byte employee input record
copybooks/PAYLINK.cpy  PAYCALC parameter block
data/employees.dat     sample input: 20 valid records + 5 deliberately bad ones
tests/TESTCALC.cbl     unit tests for PAYCALC (10 hand-worked cases)
tests/integration_test.sh  golden-file + return-code tests for the full run
tests/expected/        golden register, reject list and console output
```

### Input record (`EMPREC`)

```
cols  1-6   employee id      9(6)
cols  7-31  name             X(25)
cols 32-35  department       X(4)
col  36     pay type         H hourly / S salaried
cols 37-45  rate             9(7)V99   hourly rate or annual salary
cols 46-50  hours            9(3)V99
cols 51-52  401(k) percent   9(2)
```

Blank lines and lines starting with `*` are treated as comments.

## Build, run, test

Requires [GnuCOBOL](https://gnucobol.sourceforge.io/) 3.x
(`apt install gnucobol`, `brew install gnucobol`).

```sh
make                 # → bin/payroll
make run             # process data/employees.dat → out/register.txt, out/rejects.txt
make test            # unit tests + integration tests
make clean
```

Point it at other files the way a JCL step would, with one variable per file:

```sh
EMPFILE=my/input.dat RPTFILE=/tmp/reg.txt ERRFILE=/tmp/rej.txt \
PAYROLL_DATE=2026-12-11 ./bin/payroll
echo $?              # 0 clean · 4 some records rejected · 12 could not open a file
```

The console summary:

```
PAYROLL RUN 2026-12-11 COMPLETE
  RECORDS READ     : 00025
  EMPLOYEES PAID   : 00020
  RECORDS REJECTED : 00005
  TOTAL NET PAY    : $26,703.86
```

### Tests

* **Unit (`tests/TESTCALC.cbl`)**: a small COBOL test driver that calls
  `PAYCALC` directly. The 10 cases were worked out by hand and cover overtime,
  fractional hours, every tax bracket, the exact bracket boundaries (250.00 and
  1,000.00), half-cent rounding, salary division rounding, and an invalid pay
  type.
* **Integration (`tests/integration_test.sh`)** runs the real executable and
  checks that the sample run matches the golden register, reject list and
  console output byte for byte, with RC 4. It also checks that a clean file
  gives RC 0 with the expected net pay, that an empty file still produces a
  zero-total report, and that a missing file abends with RC 12.

## Possible extensions

* Year-to-date master file (indexed `ORGANIZATION IS INDEXED`) so the Social
  Security wage cap can be enforced, with an updated master written out.
* Read the tax brackets from a parameter file instead of a compiled-in table.
* A direct-deposit (NACHA-style) output file and printed pay stubs.
* Duplicate employee-id detection across the whole input.
* `REPORT SECTION` / Report Writer version of the register, to compare with
  the hand-coded control breaks.
* Checkpoint/restart for very large inputs.
