.PHONY: build test race run clean

build:
	go build -o bin/kv ./cmd/kv

test:
	go test ./...

race:
	go test -race ./...

run: build
	./bin/kv -dir data

clean:
	rm -rf bin data coverage.out
