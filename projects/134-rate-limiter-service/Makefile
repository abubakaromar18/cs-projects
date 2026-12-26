.PHONY: build test race cover run bench vet

build:
	go build -o bin/ratelimitd ./cmd/ratelimitd

test:
	go test ./...

race:
	go test -race ./...

vet:
	go vet ./...

bench:
	go test -bench=. -benchmem ./limiter

cover:
	go test -coverprofile=coverage.out ./...
	go tool cover -func=coverage.out

run: build
	./bin/ratelimitd -algo token-bucket -limit 5 -window 10s
