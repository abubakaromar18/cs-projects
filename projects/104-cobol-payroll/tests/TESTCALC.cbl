       IDENTIFICATION DIVISION.
       PROGRAM-ID. TESTCALC.
      *================================================================
      * TESTCALC - unit tests for PAYCALC.
      *
      * Each test fills PC-INPUTS, calls PAYCALC, loads the expected
      * values (worked out by hand, see README) into WS-EXPECT and
      * performs CHECK-ALL, which compares every output field.
      * Exit status is 0 when every test passes, 1 otherwise.
      *================================================================
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       COPY PAYLINK.

       01  WS-EXPECT.
           05  EX-GROSS                PIC 9(7)V99.
           05  EX-RETIRE               PIC 9(7)V99.
           05  EX-FED                  PIC 9(7)V99.
           05  EX-STATE                PIC 9(7)V99.
           05  EX-SS                   PIC 9(7)V99.
           05  EX-MEDICARE             PIC 9(7)V99.
           05  EX-NET                  PIC S9(7)V99.

       01  WS-TEST-STATE.
           05  WS-TEST-NAME            PIC X(52).
           05  WS-FIELD-NAME           PIC X(10).
           05  WS-EXPECTED             PIC S9(7)V99.
           05  WS-ACTUAL               PIC S9(7)V99.
           05  WS-TEST-FAILED-SW       PIC X.
               88  TEST-FAILED         VALUE "Y".
           05  WS-TEST-COUNT           PIC 999    VALUE ZERO.
           05  WS-FAIL-COUNT           PIC 999    VALUE ZERO.
           05  WS-EDIT-EXP             PIC -Z,ZZZ,ZZ9.99.
           05  WS-EDIT-ACT             PIC -Z,ZZZ,ZZ9.99.
           05  WS-EDIT-COUNT           PIC ZZ9.

       PROCEDURE DIVISION.
       0000-MAIN.
           DISPLAY "PAYCALC unit tests"
           PERFORM T01-HOURLY-NO-OVERTIME
           PERFORM T02-HOURLY-OVERTIME
           PERFORM T03-FRACTIONAL-OVERTIME
           PERFORM T04-SALARIED-MIDDLE-BRACKET
           PERFORM T05-SALARIED-TOP-BRACKET
           PERFORM T06-SALARY-ROUNDING
           PERFORM T07-BELOW-TAX-THRESHOLD
           PERFORM T08-EXACTLY-250-BOUNDARY
           PERFORM T09-EXACTLY-1000-BOUNDARY
           PERFORM T10-INVALID-PAY-TYPE
           DISPLAY SPACE
           MOVE WS-TEST-COUNT TO WS-EDIT-COUNT
           DISPLAY FUNCTION TRIM (WS-EDIT-COUNT) " tests, "
                   WITH NO ADVANCING
           MOVE WS-FAIL-COUNT TO WS-EDIT-COUNT
           DISPLAY FUNCTION TRIM (WS-EDIT-COUNT) " failed"
           IF WS-FAIL-COUNT > ZERO
               MOVE 1 TO RETURN-CODE
           ELSE
               MOVE 0 TO RETURN-CODE
           END-IF
           STOP RUN.

      *----------------------------------------------------------------
      * Test cases
      *----------------------------------------------------------------
       T01-HOURLY-NO-OVERTIME.
           MOVE "hourly 40h @ 20.00, no 401(k)" TO WS-TEST-NAME
           MOVE "H" TO PC-PAY-TYPE
           MOVE 20.00 TO PC-RATE
           MOVE 40 TO PC-HOURS
           MOVE 0 TO PC-RETIRE-PCT
           PERFORM START-TEST
           CALL "PAYCALC" USING PAY-CALC-AREA
           MOVE 800.00 TO EX-GROSS
           MOVE 0      TO EX-RETIRE
           MOVE 55.00  TO EX-FED
           MOVE 39.60  TO EX-STATE
           MOVE 49.60  TO EX-SS
           MOVE 11.60  TO EX-MEDICARE
           MOVE 644.20 TO EX-NET
           PERFORM CHECK-ALL.

       T02-HOURLY-OVERTIME.
           MOVE "hourly 45h @ 20.00, 5% 401(k): 5h at 1.5x"
               TO WS-TEST-NAME
           MOVE "H" TO PC-PAY-TYPE
           MOVE 20.00 TO PC-RATE
           MOVE 45 TO PC-HOURS
           MOVE 5 TO PC-RETIRE-PCT
           PERFORM START-TEST
           CALL "PAYCALC" USING PAY-CALC-AREA
           MOVE 950.00 TO EX-GROSS
           MOVE 47.50  TO EX-RETIRE
           MOVE 65.25  TO EX-FED
           MOVE 44.67  TO EX-STATE
           MOVE 58.90  TO EX-SS
           MOVE 13.78  TO EX-MEDICARE
           MOVE 719.90 TO EX-NET
           MOVE "OT-PAY" TO WS-FIELD-NAME
           MOVE 150.00 TO WS-EXPECTED
           MOVE PC-OT-PAY TO WS-ACTUAL
           PERFORM ASSERT-EQUAL
           PERFORM CHECK-ALL.

       T03-FRACTIONAL-OVERTIME.
           MOVE "hourly 42.5h @ 18.40, 3% 401(k), half-cent rounds"
               TO WS-TEST-NAME
           MOVE "H" TO PC-PAY-TYPE
           MOVE 18.40 TO PC-RATE
           MOVE 42.50 TO PC-HOURS
           MOVE 3 TO PC-RETIRE-PCT
           PERFORM START-TEST
           CALL "PAYCALC" USING PAY-CALC-AREA
           MOVE 805.00 TO EX-GROSS
           MOVE 24.15  TO EX-RETIRE
           MOVE 53.09  TO EX-FED
           MOVE 38.65  TO EX-STATE
           MOVE 49.91  TO EX-SS
           MOVE 11.67  TO EX-MEDICARE
           MOVE 627.53 TO EX-NET
           PERFORM CHECK-ALL.

       T04-SALARIED-MIDDLE-BRACKET.
           MOVE "salaried 78,000/yr, 10% 401(k)" TO WS-TEST-NAME
           MOVE "S" TO PC-PAY-TYPE
           MOVE 78000.00 TO PC-RATE
           MOVE 0 TO PC-HOURS
           MOVE 10 TO PC-RETIRE-PCT
           PERFORM START-TEST
           CALL "PAYCALC" USING PAY-CALC-AREA
           MOVE 1500.00 TO EX-GROSS
           MOVE 150.00  TO EX-RETIRE
           MOVE 127.50  TO EX-FED
           MOVE 66.83   TO EX-STATE
           MOVE 93.00   TO EX-SS
           MOVE 21.75   TO EX-MEDICARE
           MOVE 1040.92 TO EX-NET
           PERFORM CHECK-ALL.

       T05-SALARIED-TOP-BRACKET.
           MOVE "salaried 156,000/yr, top 24% bracket" TO WS-TEST-NAME
           MOVE "S" TO PC-PAY-TYPE
           MOVE 156000.00 TO PC-RATE
           MOVE 0 TO PC-HOURS
           MOVE 0 TO PC-RETIRE-PCT
           PERFORM START-TEST
           CALL "PAYCALC" USING PAY-CALC-AREA
           MOVE 3000.00 TO EX-GROSS
           MOVE 0       TO EX-RETIRE
           MOVE 420.00  TO EX-FED
           MOVE 148.50  TO EX-STATE
           MOVE 186.00  TO EX-SS
           MOVE 43.50   TO EX-MEDICARE
           MOVE 2202.00 TO EX-NET
           PERFORM CHECK-ALL.

       T06-SALARY-ROUNDING.
           MOVE "salaried 50,000/yr: 961.538... rounds to 961.54"
               TO WS-TEST-NAME
           MOVE "S" TO PC-PAY-TYPE
           MOVE 50000.00 TO PC-RATE
           MOVE 0 TO PC-HOURS
           MOVE 0 TO PC-RETIRE-PCT
           PERFORM START-TEST
           CALL "PAYCALC" USING PAY-CALC-AREA
           MOVE 961.54 TO EX-GROSS
           MOVE 0      TO EX-RETIRE
           MOVE 71.15  TO EX-FED
           MOVE 47.60  TO EX-STATE
           MOVE 59.62  TO EX-SS
           MOVE 13.94  TO EX-MEDICARE
           MOVE 769.23 TO EX-NET
           PERFORM CHECK-ALL.

       T07-BELOW-TAX-THRESHOLD.
           MOVE "hourly 10h @ 15.00: no federal tax" TO WS-TEST-NAME
           MOVE "H" TO PC-PAY-TYPE
           MOVE 15.00 TO PC-RATE
           MOVE 10 TO PC-HOURS
           MOVE 0 TO PC-RETIRE-PCT
           PERFORM START-TEST
           CALL "PAYCALC" USING PAY-CALC-AREA
           MOVE 150.00 TO EX-GROSS
           MOVE 0      TO EX-RETIRE
           MOVE 0      TO EX-FED
           MOVE 7.43   TO EX-STATE
           MOVE 9.30   TO EX-SS
           MOVE 2.18   TO EX-MEDICARE
           MOVE 131.09 TO EX-NET
           PERFORM CHECK-ALL.

       T08-EXACTLY-250-BOUNDARY.
           MOVE "taxable exactly 250.00 stays in the 0% bracket"
               TO WS-TEST-NAME
           MOVE "H" TO PC-PAY-TYPE
           MOVE 25.00 TO PC-RATE
           MOVE 10 TO PC-HOURS
           MOVE 0 TO PC-RETIRE-PCT
           PERFORM START-TEST
           CALL "PAYCALC" USING PAY-CALC-AREA
           MOVE 250.00 TO EX-GROSS
           MOVE 0      TO EX-RETIRE
           MOVE 0      TO EX-FED
           MOVE 12.38  TO EX-STATE
           MOVE 15.50  TO EX-SS
           MOVE 3.63   TO EX-MEDICARE
           MOVE 218.49 TO EX-NET
           PERFORM CHECK-ALL.

       T09-EXACTLY-1000-BOUNDARY.
           MOVE "taxable exactly 1000.00 uses the 10% bracket"
               TO WS-TEST-NAME
           MOVE "H" TO PC-PAY-TYPE
           MOVE 25.00 TO PC-RATE
           MOVE 40 TO PC-HOURS
           MOVE 0 TO PC-RETIRE-PCT
           PERFORM START-TEST
           CALL "PAYCALC" USING PAY-CALC-AREA
           MOVE 1000.00 TO EX-GROSS
           MOVE 0       TO EX-RETIRE
           MOVE 75.00   TO EX-FED
           MOVE 49.50   TO EX-STATE
           MOVE 62.00   TO EX-SS
           MOVE 14.50   TO EX-MEDICARE
           MOVE 799.00  TO EX-NET
           PERFORM CHECK-ALL.

       T10-INVALID-PAY-TYPE.
           MOVE "unknown pay type X returns RC 08, zero pay"
               TO WS-TEST-NAME
           MOVE "X" TO PC-PAY-TYPE
           MOVE 25.00 TO PC-RATE
           MOVE 40 TO PC-HOURS
           MOVE 0 TO PC-RETIRE-PCT
           CALL "PAYCALC" USING PAY-CALC-AREA
           PERFORM START-TEST
           MOVE "RC" TO WS-FIELD-NAME
           MOVE 8 TO WS-EXPECTED
           MOVE PC-RETURN-CODE TO WS-ACTUAL
           PERFORM ASSERT-EQUAL
           MOVE "GROSS" TO WS-FIELD-NAME
           MOVE 0 TO WS-EXPECTED
           MOVE PC-GROSS TO WS-ACTUAL
           PERFORM ASSERT-EQUAL
           PERFORM REPORT-RESULT.

      *----------------------------------------------------------------
      * Assertion helpers
      *----------------------------------------------------------------
       START-TEST.
           ADD 1 TO WS-TEST-COUNT
           MOVE "N" TO WS-TEST-FAILED-SW.

      *    Assert every output field, then report the test.
       CHECK-ALL.
           MOVE "RC" TO WS-FIELD-NAME
           MOVE 0 TO WS-EXPECTED
           MOVE PC-RETURN-CODE TO WS-ACTUAL
           PERFORM ASSERT-EQUAL
           MOVE "GROSS" TO WS-FIELD-NAME
           MOVE EX-GROSS TO WS-EXPECTED
           MOVE PC-GROSS TO WS-ACTUAL
           PERFORM ASSERT-EQUAL
           MOVE "401(K)" TO WS-FIELD-NAME
           MOVE EX-RETIRE TO WS-EXPECTED
           MOVE PC-RETIRE TO WS-ACTUAL
           PERFORM ASSERT-EQUAL
           MOVE "FED TAX" TO WS-FIELD-NAME
           MOVE EX-FED TO WS-EXPECTED
           MOVE PC-FED-TAX TO WS-ACTUAL
           PERFORM ASSERT-EQUAL
           MOVE "STATE TAX" TO WS-FIELD-NAME
           MOVE EX-STATE TO WS-EXPECTED
           MOVE PC-STATE-TAX TO WS-ACTUAL
           PERFORM ASSERT-EQUAL
           MOVE "SOC SEC" TO WS-FIELD-NAME
           MOVE EX-SS TO WS-EXPECTED
           MOVE PC-SOC-SEC TO WS-ACTUAL
           PERFORM ASSERT-EQUAL
           MOVE "MEDICARE" TO WS-FIELD-NAME
           MOVE EX-MEDICARE TO WS-EXPECTED
           MOVE PC-MEDICARE TO WS-ACTUAL
           PERFORM ASSERT-EQUAL
           MOVE "NET" TO WS-FIELD-NAME
           MOVE EX-NET TO WS-EXPECTED
           MOVE PC-NET TO WS-ACTUAL
           PERFORM ASSERT-EQUAL
           PERFORM REPORT-RESULT.

       ASSERT-EQUAL.
           IF WS-ACTUAL NOT = WS-EXPECTED
               MOVE "Y" TO WS-TEST-FAILED-SW
               MOVE WS-EXPECTED TO WS-EDIT-EXP
               MOVE WS-ACTUAL   TO WS-EDIT-ACT
               DISPLAY "    " WS-FIELD-NAME " expected "
                       WS-EDIT-EXP " got " WS-EDIT-ACT
           END-IF.

      *    Called once per test, after all of its asserts.
       REPORT-RESULT.
           IF TEST-FAILED
               ADD 1 TO WS-FAIL-COUNT
               DISPLAY "  FAIL  " FUNCTION TRIM (WS-TEST-NAME)
           ELSE
               DISPLAY "  PASS  " FUNCTION TRIM (WS-TEST-NAME)
           END-IF.
