       IDENTIFICATION DIVISION.
       PROGRAM-ID. PAYROLL.
      *================================================================
      * PAYROLL - weekly batch payroll register.
      *
      *   EMPFILE  in   employee records (EMPREC layout), any order;
      *                 blank lines and lines starting "*" are skipped
      *   RPTFILE  out  paginated payroll register, one department
      *                 per page group, with control-break subtotals
      *                 and a grand-total summary page
      *   ERRFILE  out  rejected records with line number and reason
      *
      * File names default to data/employees.dat, out/register.txt
      * and out/rejects.txt and can be overridden with environment
      * variables of the same names (think JCL DD statements).
      * PAYROLL_DATE=YYYY-MM-DD fixes the run date for repeatable
      * output.
      *
      * Flow:
      *   SORT on department + employee id
      *     INPUT  PROCEDURE  read, validate, RELEASE good records
      *     OUTPUT PROCEDURE  RETURN in order, CALL PAYCALC,
      *                       print detail lines and control breaks
      *
      * RETURN-CODE: 0 clean run, 4 records rejected, 12 file error.
      *================================================================
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT EMP-FILE  ASSIGN TO WS-EMP-PATH
                  ORGANIZATION IS LINE SEQUENTIAL
                  FILE STATUS IS WS-EMP-STATUS.
           SELECT RPT-FILE  ASSIGN TO WS-RPT-PATH
                  ORGANIZATION IS LINE SEQUENTIAL
                  FILE STATUS IS WS-RPT-STATUS.
           SELECT ERR-FILE  ASSIGN TO WS-ERR-PATH
                  ORGANIZATION IS LINE SEQUENTIAL
                  FILE STATUS IS WS-ERR-STATUS.
           SELECT SORT-FILE ASSIGN TO "SORTWK1".

       DATA DIVISION.
       FILE SECTION.
       FD  EMP-FILE.
       01  EMP-IN-REC                  PIC X(52).

       FD  RPT-FILE.
       01  RPT-LINE                    PIC X(103).

       FD  ERR-FILE.
       01  ERR-LINE                    PIC X(85).

      * Sort record: same 52 bytes as EMPREC, only the keys named.
       SD  SORT-FILE.
       01  SORT-REC.
           05  SR-ID                   PIC 9(6).
           05  FILLER                  PIC X(25).
           05  SR-DEPT                 PIC X(4).
           05  FILLER                  PIC X(17).

       WORKING-STORAGE SECTION.
       COPY EMPREC.
       COPY PAYLINK.

       01  WS-FILE-PATHS.
           05  WS-EMP-PATH             PIC X(256)
                                       VALUE "data/employees.dat".
           05  WS-RPT-PATH             PIC X(256)
                                       VALUE "out/register.txt".
           05  WS-ERR-PATH             PIC X(256)
                                       VALUE "out/rejects.txt".
           05  WS-ENV-VALUE            PIC X(256).

       01  WS-FILE-STATUSES.
           05  WS-EMP-STATUS           PIC XX.
           05  WS-RPT-STATUS           PIC XX.
           05  WS-ERR-STATUS           PIC XX.
           05  WS-ABEND-FILE           PIC X(8).
           05  WS-ABEND-STATUS         PIC XX.

       01  WS-SWITCHES.
           05  WS-EMP-EOF-SW           PIC X      VALUE "N".
               88  EMP-EOF                        VALUE "Y".
           05  WS-SORT-EOF-SW          PIC X      VALUE "N".
               88  SORT-EOF                       VALUE "Y".
           05  WS-FIRST-REC-SW         PIC X      VALUE "Y".
               88  FIRST-RECORD                   VALUE "Y".

       01  WS-LIMITS.
           05  WS-MAX-HOURS            PIC 9(3)V99 VALUE 168.
           05  WS-MAX-RETIRE-PCT       PIC 99      VALUE 50.
           05  WS-LINES-PER-PAGE       PIC 99      VALUE 15.

       01  WS-CONTROL.
           05  WS-RUN-DATE             PIC X(10).
           05  WS-TODAY                PIC X(8).
           05  WS-PREV-DEPT            PIC X(4).
           05  WS-REJECT-REASON        PIC X(24).
           05  WS-LINE-COUNT           PIC 99     VALUE ZERO.
           05  WS-PAGE-NO              PIC 999    VALUE ZERO.

       01  WS-COUNTERS.
           05  WS-INPUT-LINE-NO        PIC 9(5)   VALUE ZERO.
           05  WS-READ-COUNT           PIC 9(5)   VALUE ZERO.
           05  WS-PAID-COUNT           PIC 9(5)   VALUE ZERO.
           05  WS-REJECT-COUNT         PIC 9(5)   VALUE ZERO.
           05  WS-DEPT-COUNT           PIC 9(5)   VALUE ZERO.
           05  WS-COUNT-EDIT           PIC ZZZZ9.

      *----------------------------------------------------------------
      * Accumulators.  Department and grand totals share field names
      * so the control break can roll one into the other with
      * ADD CORRESPONDING and print either with MOVE CORRESPONDING.
      *----------------------------------------------------------------
       01  WS-DEPT-TOTALS.
           05  TOT-GROSS               PIC 9(7)V99 VALUE ZERO.
           05  TOT-RETIRE              PIC 9(7)V99 VALUE ZERO.
           05  TOT-FED                 PIC 9(7)V99 VALUE ZERO.
           05  TOT-STATE               PIC 9(7)V99 VALUE ZERO.
           05  TOT-FICA                PIC 9(7)V99 VALUE ZERO.
           05  TOT-NET                 PIC 9(7)V99 VALUE ZERO.

       01  WS-GRAND-TOTALS.
           05  TOT-GROSS               PIC 9(7)V99 VALUE ZERO.
           05  TOT-RETIRE              PIC 9(7)V99 VALUE ZERO.
           05  TOT-FED                 PIC 9(7)V99 VALUE ZERO.
           05  TOT-STATE               PIC 9(7)V99 VALUE ZERO.
           05  TOT-FICA                PIC 9(7)V99 VALUE ZERO.
           05  TOT-NET                 PIC 9(7)V99 VALUE ZERO.

      *----------------------------------------------------------------
      * Report lines (103 columns).
      *----------------------------------------------------------------
       01  HDG-LINE-1.
           05  FILLER                  PIC X(10) VALUE "RUN DATE: ".
           05  H1-DATE                 PIC X(10).
           05  FILLER                  PIC X(20) VALUE SPACES.
           05  FILLER                  PIC X(23)
                                 VALUE "WEEKLY PAYROLL REGISTER".
           05  FILLER                  PIC X(31) VALUE SPACES.
           05  FILLER                  PIC X(6)  VALUE "PAGE: ".
           05  H1-PAGE                 PIC ZZ9.

       01  HDG-LINE-2.
           05  FILLER                  PIC X(12) VALUE "DEPARTMENT: ".
           05  H2-DEPT                 PIC X(4).

       01  HDG-LINE-3.
           05  FILLER                  PIC X(8)  VALUE "EMP-ID".
           05  FILLER                  PIC X(21) VALUE "EMPLOYEE NAME".
           05  FILLER                  PIC X(2)  VALUE "T".
           05  FILLER                  PIC X(6)  VALUE " HOURS".
           05  FILLER                  PIC X(11) VALUE "      GROSS".
           05  FILLER                  PIC X(11) VALUE "     401(K)".
           05  FILLER                  PIC X(11) VALUE "    FED TAX".
           05  FILLER                  PIC X(11) VALUE "     ST TAX".
           05  FILLER                  PIC X(11) VALUE "       FICA".
           05  FILLER                  PIC X(11) VALUE "    NET PAY".

       01  RULE-LINE                   PIC X(103) VALUE ALL "-".

       01  DETAIL-LINE.
           05  DL-ID                   PIC 9(6).
           05  FILLER                  PIC X(2)  VALUE SPACES.
           05  DL-NAME                 PIC X(20).
           05  FILLER                  PIC X     VALUE SPACE.
           05  DL-TYPE                 PIC X.
           05  FILLER                  PIC X     VALUE SPACE.
           05  DL-HOURS                PIC ZZ9.99 BLANK WHEN ZERO.
           05  FILLER                  PIC X     VALUE SPACE.
           05  DL-GROSS                PIC ZZZ,ZZ9.99.
           05  FILLER                  PIC X     VALUE SPACE.
           05  DL-RETIRE               PIC ZZZ,ZZ9.99.
           05  FILLER                  PIC X     VALUE SPACE.
           05  DL-FED                  PIC ZZZ,ZZ9.99.
           05  FILLER                  PIC X     VALUE SPACE.
           05  DL-STATE                PIC ZZZ,ZZ9.99.
           05  FILLER                  PIC X     VALUE SPACE.
           05  DL-FICA                 PIC ZZZ,ZZ9.99.
           05  FILLER                  PIC X     VALUE SPACE.
           05  DL-NET                  PIC ZZZ,ZZ9.99.

       01  TOTAL-LINE.
           05  TL-LABEL                PIC X(37).
           05  FILLER                  PIC X     VALUE SPACE.
           05  TOT-GROSS               PIC ZZZ,ZZ9.99.
           05  FILLER                  PIC X     VALUE SPACE.
           05  TOT-RETIRE              PIC ZZZ,ZZ9.99.
           05  FILLER                  PIC X     VALUE SPACE.
           05  TOT-FED                 PIC ZZZ,ZZ9.99.
           05  FILLER                  PIC X     VALUE SPACE.
           05  TOT-STATE               PIC ZZZ,ZZ9.99.
           05  FILLER                  PIC X     VALUE SPACE.
           05  TOT-FICA                PIC ZZZ,ZZ9.99.
           05  FILLER                  PIC X     VALUE SPACE.
           05  TOT-NET                 PIC ZZZ,ZZ9.99.

       01  SUMMARY-LINE.
           05  SL-LABEL                PIC X(22).
           05  SL-COUNT                PIC ZZ,ZZ9.

       01  ERR-HEADING.
           05  FILLER                  PIC X(7)  VALUE " LINE".
           05  FILLER                  PIC X(26) VALUE "REASON".
           05  FILLER                  PIC X(12) VALUE "RECORD IMAGE".

       01  ERR-DETAIL.
           05  ED-LINE-NO              PIC ZZZZ9.
           05  FILLER                  PIC X(2)  VALUE SPACES.
           05  ED-REASON               PIC X(24).
           05  FILLER                  PIC X(2)  VALUE SPACES.
           05  ED-IMAGE                PIC X(52).

       01  WS-NET-EDIT                 PIC $$,$$$,$$9.99.
      * Printer page eject: an ASCII form feed on a line of its own.
       01  WS-FORM-FEED                PIC X      VALUE X"0C".

       PROCEDURE DIVISION.
      *================================================================
       0000-MAIN SECTION.
           PERFORM 1000-INITIALIZE
           SORT SORT-FILE
               ON ASCENDING KEY SR-DEPT
               ON ASCENDING KEY SR-ID
               INPUT  PROCEDURE IS 2000-VALIDATE-INPUT
               OUTPUT PROCEDURE IS 3000-PRODUCE-REGISTER
           PERFORM 8000-FINALIZE
           STOP RUN.

      *================================================================
       1000-INITIALIZE SECTION.
           PERFORM 1100-GET-PARAMETERS
           OPEN OUTPUT RPT-FILE
           IF WS-RPT-STATUS NOT = "00"
               MOVE "RPTFILE"     TO WS-ABEND-FILE
               MOVE WS-RPT-STATUS TO WS-ABEND-STATUS
               PERFORM 9900-ABEND
           END-IF
           OPEN OUTPUT ERR-FILE
           IF WS-ERR-STATUS NOT = "00"
               MOVE "ERRFILE"     TO WS-ABEND-FILE
               MOVE WS-ERR-STATUS TO WS-ABEND-STATUS
               PERFORM 9900-ABEND
           END-IF
           WRITE ERR-LINE FROM ERR-HEADING
           WRITE ERR-LINE FROM RULE-LINE.

       1100-GET-PARAMETERS SECTION.
      *    Environment overrides, like DD statements in batch JCL.
           MOVE SPACES TO WS-ENV-VALUE
           ACCEPT WS-ENV-VALUE FROM ENVIRONMENT "EMPFILE"
           IF WS-ENV-VALUE NOT = SPACES
               MOVE WS-ENV-VALUE TO WS-EMP-PATH
           END-IF
           MOVE SPACES TO WS-ENV-VALUE
           ACCEPT WS-ENV-VALUE FROM ENVIRONMENT "RPTFILE"
           IF WS-ENV-VALUE NOT = SPACES
               MOVE WS-ENV-VALUE TO WS-RPT-PATH
           END-IF
           MOVE SPACES TO WS-ENV-VALUE
           ACCEPT WS-ENV-VALUE FROM ENVIRONMENT "ERRFILE"
           IF WS-ENV-VALUE NOT = SPACES
               MOVE WS-ENV-VALUE TO WS-ERR-PATH
           END-IF
           MOVE SPACES TO WS-ENV-VALUE
           ACCEPT WS-ENV-VALUE FROM ENVIRONMENT "PAYROLL_DATE"
           IF WS-ENV-VALUE NOT = SPACES
               MOVE WS-ENV-VALUE (1:10) TO WS-RUN-DATE
           ELSE
               MOVE FUNCTION CURRENT-DATE (1:8) TO WS-TODAY
               STRING WS-TODAY (1:4) "-" WS-TODAY (5:2) "-"
                      WS-TODAY (7:2)
                      DELIMITED BY SIZE INTO WS-RUN-DATE
           END-IF.

      *================================================================
      * SORT INPUT PROCEDURE: validate every record; RELEASE the good
      * ones to the sort, write the bad ones to the reject file.
      *================================================================
       2000-VALIDATE-INPUT SECTION.
           OPEN INPUT EMP-FILE
           IF WS-EMP-STATUS NOT = "00"
               MOVE "EMPFILE"     TO WS-ABEND-FILE
               MOVE WS-EMP-STATUS TO WS-ABEND-STATUS
               PERFORM 9900-ABEND
           END-IF
           PERFORM 2100-READ-EMPLOYEE
           PERFORM UNTIL EMP-EOF
               PERFORM 2200-VALIDATE-RECORD
               IF WS-REJECT-REASON = SPACES
                   RELEASE SORT-REC FROM EMP-RECORD
               ELSE
                   PERFORM 2300-WRITE-REJECT
               END-IF
               PERFORM 2100-READ-EMPLOYEE
           END-PERFORM
           CLOSE EMP-FILE.

       2100-READ-EMPLOYEE SECTION.
      *    Next data record, skipping blank and "*" comment lines.
           PERFORM WITH TEST AFTER
                   UNTIL EMP-EOF
                      OR (EMP-IN-REC NOT = SPACES
                          AND EMP-IN-REC (1:1) NOT = "*")
               READ EMP-FILE
                   AT END
                       SET EMP-EOF TO TRUE
                   NOT AT END
                       ADD 1 TO WS-INPUT-LINE-NO
               END-READ
           END-PERFORM
           IF NOT EMP-EOF
               ADD 1 TO WS-READ-COUNT
               MOVE EMP-IN-REC TO EMP-RECORD
           END-IF.

       2200-VALIDATE-RECORD SECTION.
      *    First failing rule wins; SPACES means the record is good.
           MOVE SPACES TO WS-REJECT-REASON
           EVALUATE TRUE
               WHEN EMP-ID NOT NUMERIC
                   MOVE "INVALID EMPLOYEE ID"    TO WS-REJECT-REASON
               WHEN EMP-ID = ZERO
                   MOVE "INVALID EMPLOYEE ID"    TO WS-REJECT-REASON
               WHEN EMP-NAME = SPACES
                   MOVE "MISSING EMPLOYEE NAME"  TO WS-REJECT-REASON
               WHEN EMP-DEPT = SPACES
                   MOVE "MISSING DEPARTMENT"     TO WS-REJECT-REASON
               WHEN NOT (EMP-HOURLY OR EMP-SALARIED)
                   MOVE "INVALID PAY TYPE"       TO WS-REJECT-REASON
               WHEN EMP-RATE NOT NUMERIC
                   MOVE "INVALID PAY RATE"       TO WS-REJECT-REASON
               WHEN EMP-RATE = ZERO
                   MOVE "INVALID PAY RATE"       TO WS-REJECT-REASON
               WHEN EMP-HOURS NOT NUMERIC
                   MOVE "INVALID HOURS"          TO WS-REJECT-REASON
               WHEN EMP-HOURLY AND EMP-HOURS > WS-MAX-HOURS
                   MOVE "HOURS EXCEED 168"       TO WS-REJECT-REASON
               WHEN EMP-RETIRE-PCT NOT NUMERIC
                   MOVE "INVALID 401(K) PERCENT" TO WS-REJECT-REASON
               WHEN EMP-RETIRE-PCT > WS-MAX-RETIRE-PCT
                   MOVE "INVALID 401(K) PERCENT" TO WS-REJECT-REASON
           END-EVALUATE.

       2300-WRITE-REJECT SECTION.
           ADD 1 TO WS-REJECT-COUNT
           MOVE WS-INPUT-LINE-NO TO ED-LINE-NO
           MOVE WS-REJECT-REASON TO ED-REASON
           MOVE EMP-RECORD       TO ED-IMAGE
           WRITE ERR-LINE FROM ERR-DETAIL.

      *================================================================
      * SORT OUTPUT PROCEDURE: records arrive in department/id order.
      * A change of department is a control break.
      *================================================================
       3000-PRODUCE-REGISTER SECTION.
           PERFORM 3100-RETURN-SORTED
           PERFORM UNTIL SORT-EOF
               EVALUATE TRUE
                   WHEN FIRST-RECORD
                       MOVE "N"      TO WS-FIRST-REC-SW
                       MOVE EMP-DEPT TO WS-PREV-DEPT
                       PERFORM 4000-NEW-PAGE
                   WHEN EMP-DEPT NOT = WS-PREV-DEPT
                       PERFORM 5000-DEPT-BREAK
                       MOVE EMP-DEPT TO WS-PREV-DEPT
                       PERFORM 4000-NEW-PAGE
               END-EVALUATE
               PERFORM 3200-PROCESS-EMPLOYEE
               PERFORM 3100-RETURN-SORTED
           END-PERFORM
           IF NOT FIRST-RECORD
               PERFORM 5000-DEPT-BREAK
           END-IF
           PERFORM 6000-GRAND-TOTALS.

       3100-RETURN-SORTED SECTION.
           RETURN SORT-FILE INTO EMP-RECORD
               AT END
                   SET SORT-EOF TO TRUE
           END-RETURN.

       3200-PROCESS-EMPLOYEE SECTION.
           MOVE EMP-PAY-TYPE   TO PC-PAY-TYPE
           MOVE EMP-RATE       TO PC-RATE
           MOVE EMP-HOURS      TO PC-HOURS
           MOVE EMP-RETIRE-PCT TO PC-RETIRE-PCT
           CALL "PAYCALC" USING PAY-CALC-AREA
           IF NOT PC-OK
      *        Cannot happen for validated input; guard anyway.
               DISPLAY "PAYROLL: PAYCALC RC " PC-RETURN-CODE
                       " FOR EMPLOYEE " EMP-ID UPON SYSERR
           ELSE
               IF WS-LINE-COUNT >= WS-LINES-PER-PAGE
                   PERFORM 4000-NEW-PAGE
               END-IF
               PERFORM 3300-PRINT-DETAIL
               PERFORM 3400-ACCUMULATE
           END-IF.

       3300-PRINT-DETAIL SECTION.
           MOVE EMP-ID       TO DL-ID
           MOVE EMP-NAME     TO DL-NAME
           MOVE EMP-PAY-TYPE TO DL-TYPE
           IF EMP-HOURLY
               MOVE EMP-HOURS TO DL-HOURS
           ELSE
               MOVE ZERO      TO DL-HOURS
           END-IF
           MOVE PC-GROSS     TO DL-GROSS
           MOVE PC-RETIRE    TO DL-RETIRE
           MOVE PC-FED-TAX   TO DL-FED
           MOVE PC-STATE-TAX TO DL-STATE
           ADD PC-SOC-SEC PC-MEDICARE GIVING DL-FICA
           MOVE PC-NET       TO DL-NET
           WRITE RPT-LINE FROM DETAIL-LINE
           ADD 1 TO WS-LINE-COUNT.

       3400-ACCUMULATE SECTION.
           ADD PC-GROSS     TO TOT-GROSS  OF WS-DEPT-TOTALS
           ADD PC-RETIRE    TO TOT-RETIRE OF WS-DEPT-TOTALS
           ADD PC-FED-TAX   TO TOT-FED    OF WS-DEPT-TOTALS
           ADD PC-STATE-TAX TO TOT-STATE  OF WS-DEPT-TOTALS
           ADD PC-SOC-SEC PC-MEDICARE
                            TO TOT-FICA   OF WS-DEPT-TOTALS
           ADD PC-NET       TO TOT-NET    OF WS-DEPT-TOTALS
           ADD 1 TO WS-DEPT-COUNT WS-PAID-COUNT.

      *================================================================
       4000-NEW-PAGE SECTION.
      *    Page heading; a form feed separates pages after the first.
           ADD 1 TO WS-PAGE-NO
           MOVE WS-PAGE-NO   TO H1-PAGE
           MOVE WS-RUN-DATE  TO H1-DATE
           MOVE WS-PREV-DEPT TO H2-DEPT
           IF WS-PAGE-NO > 1
               WRITE RPT-LINE FROM WS-FORM-FEED
           END-IF
           WRITE RPT-LINE FROM HDG-LINE-1
           WRITE RPT-LINE FROM HDG-LINE-2
           MOVE SPACES TO RPT-LINE
           WRITE RPT-LINE
           WRITE RPT-LINE FROM HDG-LINE-3
           WRITE RPT-LINE FROM RULE-LINE
           MOVE 5 TO WS-LINE-COUNT.

      *================================================================
       5000-DEPT-BREAK SECTION.
      *    Print the department subtotal, roll it into the grand
      *    totals, then reset for the next department.
           MOVE WS-DEPT-COUNT TO WS-COUNT-EDIT
           MOVE SPACES TO TL-LABEL
           STRING "** DEPT " DELIMITED BY SIZE
                  WS-PREV-DEPT DELIMITED BY SPACE
                  " TOTAL (" DELIMITED BY SIZE
                  FUNCTION TRIM (WS-COUNT-EDIT) DELIMITED BY SIZE
                  " EMPLOYEES)" DELIMITED BY SIZE
                  INTO TL-LABEL
           MOVE CORRESPONDING WS-DEPT-TOTALS TO TOTAL-LINE
           WRITE RPT-LINE FROM RULE-LINE
           WRITE RPT-LINE FROM TOTAL-LINE
           ADD 2 TO WS-LINE-COUNT
           ADD CORRESPONDING WS-DEPT-TOTALS TO WS-GRAND-TOTALS
           INITIALIZE WS-DEPT-TOTALS
           MOVE ZERO TO WS-DEPT-COUNT.

      *================================================================
       6000-GRAND-TOTALS SECTION.
           MOVE "ALL" TO WS-PREV-DEPT
           PERFORM 4000-NEW-PAGE
           MOVE WS-PAID-COUNT TO WS-COUNT-EDIT
           MOVE SPACES TO TL-LABEL
           STRING "*** GRAND TOTAL (" DELIMITED BY SIZE
                  FUNCTION TRIM (WS-COUNT-EDIT) DELIMITED BY SIZE
                  " EMPLOYEES)" DELIMITED BY SIZE
                  INTO TL-LABEL
           MOVE CORRESPONDING WS-GRAND-TOTALS TO TOTAL-LINE
           WRITE RPT-LINE FROM TOTAL-LINE
           MOVE SPACES TO RPT-LINE
           WRITE RPT-LINE
           MOVE "RECORDS READ" TO SL-LABEL
           MOVE WS-READ-COUNT  TO SL-COUNT
           WRITE RPT-LINE FROM SUMMARY-LINE
           MOVE "EMPLOYEES PAID" TO SL-LABEL
           MOVE WS-PAID-COUNT    TO SL-COUNT
           WRITE RPT-LINE FROM SUMMARY-LINE
           MOVE "RECORDS REJECTED" TO SL-LABEL
           MOVE WS-REJECT-COUNT    TO SL-COUNT
           WRITE RPT-LINE FROM SUMMARY-LINE.

      *================================================================
       8000-FINALIZE SECTION.
           CLOSE RPT-FILE ERR-FILE
           MOVE TOT-NET OF WS-GRAND-TOTALS TO WS-NET-EDIT
           DISPLAY "PAYROLL RUN " WS-RUN-DATE " COMPLETE"
           DISPLAY "  RECORDS READ     : " WS-READ-COUNT
           DISPLAY "  EMPLOYEES PAID   : " WS-PAID-COUNT
           DISPLAY "  RECORDS REJECTED : " WS-REJECT-COUNT
           DISPLAY "  TOTAL NET PAY    : "
                   FUNCTION TRIM (WS-NET-EDIT)
           IF WS-REJECT-COUNT > ZERO
               MOVE 4 TO RETURN-CODE
           ELSE
               MOVE 0 TO RETURN-CODE
           END-IF.

       9900-ABEND SECTION.
           DISPLAY "PAYROLL ABEND: CANNOT OPEN " WS-ABEND-FILE
                   " (FILE STATUS " WS-ABEND-STATUS ")" UPON SYSERR
           MOVE 12 TO RETURN-CODE
           STOP RUN.
