BIN := bin/locc

.PHONY: build test cover run vet clean

build:
	go build -o $(BIN) ./cmd/locc

test:
	go test -race ./...

cover:
	go test -coverprofile=coverage.out ./...
	go tool cover -func=coverage.out

run: build
	./$(BIN) .

vet:
	go vet ./...

clean:
	rm -rf bin coverage.out
