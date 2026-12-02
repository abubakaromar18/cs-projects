BIN := bin/configdiff

.PHONY: build test vet cover demo clean

build:
	go build -o $(BIN) ./cmd/configdiff

test:
	go test ./...

vet:
	go vet ./...

cover:
	go test -coverprofile=coverage.out ./...
	go tool cover -func=coverage.out

# Diff the bundled sample configs. The leading '-' tells make that a
# non-zero exit (1 = "configs differ") is expected here.
demo: build
	-./$(BIN) testdata/app-v1.yaml testdata/app-v1.json
	-./$(BIN) testdata/app-v1.yaml testdata/app-v2.yaml
	-./$(BIN) -key name -ignore metadata testdata/app-v1.yaml testdata/app-v2.yaml

clean:
	rm -rf bin coverage.out coverage.html
