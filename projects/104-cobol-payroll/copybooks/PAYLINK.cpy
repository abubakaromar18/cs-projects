      *================================================================
      * PAYLINK - parameter block passed BY REFERENCE to PAYCALC.
      * The caller fills PC-INPUTS; PAYCALC fills PC-OUTPUTS.
      *================================================================
       01  PAY-CALC-AREA.
           05  PC-INPUTS.
               10  PC-PAY-TYPE         PIC X.
                   88  PC-HOURLY       VALUE "H".
                   88  PC-SALARIED     VALUE "S".
               10  PC-RATE             PIC 9(7)V99.
               10  PC-HOURS            PIC 9(3)V99.
               10  PC-RETIRE-PCT       PIC 9(2).
           05  PC-OUTPUTS.
               10  PC-REG-PAY          PIC 9(7)V99.
               10  PC-OT-PAY           PIC 9(7)V99.
               10  PC-GROSS            PIC 9(7)V99.
               10  PC-RETIRE           PIC 9(7)V99.
               10  PC-TAXABLE          PIC 9(7)V99.
               10  PC-FED-TAX          PIC 9(7)V99.
               10  PC-STATE-TAX        PIC 9(7)V99.
               10  PC-SOC-SEC          PIC 9(7)V99.
               10  PC-MEDICARE         PIC 9(7)V99.
               10  PC-TOTAL-DED        PIC 9(7)V99.
               10  PC-NET              PIC S9(7)V99.
      *        00 = ok, 08 = unknown pay type
               10  PC-RETURN-CODE      PIC 9(2).
                   88  PC-OK           VALUE 0.
