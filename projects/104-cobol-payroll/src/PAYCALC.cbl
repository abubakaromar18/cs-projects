       IDENTIFICATION DIVISION.
       PROGRAM-ID. PAYCALC.
      *================================================================
      * PAYCALC - weekly pay calculation for one employee.
      *
      * Called subprogram (CALL "PAYCALC" USING PAY-CALC-AREA).
      * Pure computation: no files, no DISPLAY, so it can be unit
      * tested in isolation by TESTCALC.
      *
      *   Gross pay
      *     hourly    first 40 hours at the rate, overtime at 1.5x
      *     salaried  annual salary / 52
      *   Deductions
      *     401(k)    gross * pct / 100          (pre-tax)
      *     federal   bracket table on taxable   (taxable = gross
      *     state     4.95% flat on taxable       minus 401(k))
      *     soc. sec. 6.2%  of gross
      *     medicare  1.45% of gross
      *
      * The federal table is a simplified, made-up weekly
      * withholding schedule for teaching purposes - it is NOT real
      * tax guidance.  Every money result is ROUNDED half away from
      * zero to the cent, as payroll systems traditionally do.
      *================================================================
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-CONSTANTS.
           05  WS-STD-HOURS            PIC 9(3)V99 VALUE 40.
           05  WS-OT-FACTOR            PIC 9V9     VALUE 1.5.
           05  WS-WEEKS-PER-YEAR       PIC 99      VALUE 52.
           05  WS-STATE-RATE           PIC V9999   VALUE .0495.
           05  WS-SS-RATE              PIC V9999   VALUE .0620.
           05  WS-MEDICARE-RATE        PIC V9999   VALUE .0145.

       01  WS-WORK.
           05  WS-REG-HOURS            PIC 9(3)V99.
           05  WS-OT-HOURS             PIC 9(3)V99.

      *----------------------------------------------------------------
      * Federal withholding brackets, highest first, so a forward
      * SEARCH finds the first bracket whose floor the wage exceeds.
      * Each 17-byte entry: floor 9(5)V99 | base tax 9(4)V99 |
      * marginal rate V9999.
      *   over 2500.00 : 300.00 + 24% of the excess
      *   over 1000.00 :  75.00 + 15% of the excess
      *   over  250.00 :          10% of the excess
      *   otherwise    :   0
      *----------------------------------------------------------------
       01  FED-TABLE-DATA.
           05  FILLER  PIC X(17) VALUE "02500000300002400".
           05  FILLER  PIC X(17) VALUE "01000000075001500".
           05  FILLER  PIC X(17) VALUE "00250000000001000".
           05  FILLER  PIC X(17) VALUE "00000000000000000".
       01  FED-TABLE REDEFINES FED-TABLE-DATA.
           05  FED-BRACKET OCCURS 4 TIMES INDEXED BY FB-IDX.
               10  FB-FLOOR            PIC 9(5)V99.
               10  FB-BASE             PIC 9(4)V99.
               10  FB-RATE             PIC V9999.

       LINKAGE SECTION.
       COPY PAYLINK.

       PROCEDURE DIVISION USING PAY-CALC-AREA.
       0000-MAIN.
           INITIALIZE PC-OUTPUTS
           EVALUATE TRUE
               WHEN PC-HOURLY
                   PERFORM 1000-HOURLY-GROSS
               WHEN PC-SALARIED
                   PERFORM 1100-SALARIED-GROSS
               WHEN OTHER
                   MOVE 08 TO PC-RETURN-CODE
                   GOBACK
           END-EVALUATE
           PERFORM 2000-DEDUCTIONS
           GOBACK.

       1000-HOURLY-GROSS.
           IF PC-HOURS > WS-STD-HOURS
               MOVE WS-STD-HOURS TO WS-REG-HOURS
               SUBTRACT WS-STD-HOURS FROM PC-HOURS
                   GIVING WS-OT-HOURS
           ELSE
               MOVE PC-HOURS TO WS-REG-HOURS
               MOVE ZERO     TO WS-OT-HOURS
           END-IF
           COMPUTE PC-REG-PAY ROUNDED = WS-REG-HOURS * PC-RATE
           COMPUTE PC-OT-PAY  ROUNDED =
               WS-OT-HOURS * PC-RATE * WS-OT-FACTOR
           ADD PC-REG-PAY PC-OT-PAY GIVING PC-GROSS.

       1100-SALARIED-GROSS.
           COMPUTE PC-REG-PAY ROUNDED = PC-RATE / WS-WEEKS-PER-YEAR
           MOVE PC-REG-PAY TO PC-GROSS.

       2000-DEDUCTIONS.
           COMPUTE PC-RETIRE ROUNDED =
               PC-GROSS * PC-RETIRE-PCT / 100
           SUBTRACT PC-RETIRE FROM PC-GROSS GIVING PC-TAXABLE
           PERFORM 2100-FEDERAL-TAX
           COMPUTE PC-STATE-TAX ROUNDED = PC-TAXABLE * WS-STATE-RATE
           COMPUTE PC-SOC-SEC   ROUNDED = PC-GROSS   * WS-SS-RATE
           COMPUTE PC-MEDICARE  ROUNDED =
               PC-GROSS * WS-MEDICARE-RATE
           ADD PC-RETIRE PC-FED-TAX PC-STATE-TAX
               PC-SOC-SEC PC-MEDICARE
               GIVING PC-TOTAL-DED
           SUBTRACT PC-TOTAL-DED FROM PC-GROSS GIVING PC-NET.

       2100-FEDERAL-TAX.
           SET FB-IDX TO 1
           SEARCH FED-BRACKET
               AT END
                   MOVE ZERO TO PC-FED-TAX
               WHEN PC-TAXABLE > FB-FLOOR (FB-IDX)
                   COMPUTE PC-FED-TAX ROUNDED =
                       FB-BASE (FB-IDX)
                       + (PC-TAXABLE - FB-FLOOR (FB-IDX))
                       * FB-RATE (FB-IDX)
           END-SEARCH.
