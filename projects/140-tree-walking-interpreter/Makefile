.PHONY: build test run vet clean

build:
	go build -o bin/monkey ./cmd/monkey

test:
	go test ./...

vet:
	go vet ./...

run: build
	./bin/monkey

clean:
	rm -rf bin
