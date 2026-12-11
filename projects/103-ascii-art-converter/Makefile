BIN := bin/asciiart

.PHONY: build test cover demo fmt vet clean

build:
	go build -o $(BIN) ./cmd/asciiart

test:
	go test ./...

cover:
	go test -coverprofile=coverage.out ./... && go tool cover -func=coverage.out

demo: build
	$(BIN) -demo sphere -w 60

fmt:
	gofmt -w .

vet:
	go vet ./...

clean:
	rm -rf bin coverage.out
