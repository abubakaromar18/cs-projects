# GnuCOBOL build for the batch payroll register.
COBC     ?= cobc
COBFLAGS ?= -Wall -I copybooks
BIN      := bin

SRC      := src/PAYROLL.cbl src/PAYCALC.cbl
COPY     := $(wildcard copybooks/*.cpy)

.PHONY: all run test unit integration clean

all: $(BIN)/payroll

# -x builds an executable; the first source holds the entry point,
# PAYCALC is linked in and reached with CALL "PAYCALC".
$(BIN)/payroll: $(SRC) $(COPY)
	@mkdir -p $(BIN)
	$(COBC) -x $(COBFLAGS) -o $@ $(SRC)

$(BIN)/testcalc: tests/TESTCALC.cbl src/PAYCALC.cbl $(COPY)
	@mkdir -p $(BIN)
	$(COBC) -x $(COBFLAGS) -o $@ tests/TESTCALC.cbl src/PAYCALC.cbl

# RC 4 means "completed, some records rejected" - not a failure.
run: $(BIN)/payroll
	@mkdir -p out
	./$(BIN)/payroll || [ $$? -eq 4 ]
	@echo; cat out/register.txt; echo; cat out/rejects.txt

test: unit integration

unit: $(BIN)/testcalc
	./$(BIN)/testcalc

integration: $(BIN)/payroll
	./tests/integration_test.sh

clean:
	rm -rf $(BIN) out
