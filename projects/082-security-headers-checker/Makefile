BIN := bin/secheaders

.PHONY: build test vet cover run-demo clean

build:
	go build -o $(BIN) ./cmd/secheaders

test:
	go test ./...

vet:
	go vet ./...

cover:
	go test -coverprofile=coverage.out ./...
	go tool cover -func=coverage.out

# Audit the bundled sample header dumps (no network needed).
run-demo: build
	./$(BIN) -file testdata/weak.txt
	./$(BIN) -file testdata/strong.txt

clean:
	rm -rf bin coverage.out coverage.html
