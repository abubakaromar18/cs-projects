.PHONY: build test race vet cover run clean

build:
	go build -o bin/gitstats ./cmd/gitstats

test:
	go test ./...

race:
	go test -race ./...

vet:
	go vet ./...

cover:
	go test -coverprofile=coverage.out ./...
	go tool cover -func=coverage.out

# Analyze the enclosing cs-projects repository.
run: build
	./bin/gitstats -repo ../.. -top 5 -exclude "*.lock,package-lock.json"

clean:
	rm -rf bin coverage.out
