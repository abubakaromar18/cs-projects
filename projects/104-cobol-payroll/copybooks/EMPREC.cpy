      *================================================================
      * EMPREC - employee master record (52 bytes, fixed width).
      *
      *   cols  1-6   employee id        9(6)
      *   cols  7-31  employee name      X(25)
      *   cols 32-35  department code    X(4)
      *   col  36     pay type           H = hourly, S = salaried
      *   cols 37-45  pay rate           9(7)V99  hourly rate or
      *                                  annual salary, no point
      *   cols 46-50  hours this week    9(3)V99  no decimal point
      *   cols 51-52  401(k) percent     9(2)
      *================================================================
       01  EMP-RECORD.
           05  EMP-ID                  PIC 9(6).
           05  EMP-NAME                PIC X(25).
           05  EMP-DEPT                PIC X(4).
           05  EMP-PAY-TYPE            PIC X.
               88  EMP-HOURLY          VALUE "H".
               88  EMP-SALARIED        VALUE "S".
           05  EMP-RATE                PIC 9(7)V99.
           05  EMP-HOURS               PIC 9(3)V99.
           05  EMP-RETIRE-PCT          PIC 9(2).
