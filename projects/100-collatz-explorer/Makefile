N ?= 27

.PHONY: run build test bench cover vet fmt clean

run:
	go run ./cmd/collatz seq -chart -log $(N)

build:
	go build -o bin/collatz ./cmd/collatz

test:
	go test -race ./...

bench:
	go test -bench=. -benchmem ./internal/collatz

cover:
	go test -coverprofile=coverage.out ./... && go tool cover -func=coverage.out

vet:
	go vet ./...

fmt:
	gofmt -w .

clean:
	rm -rf bin coverage.out *.svg
