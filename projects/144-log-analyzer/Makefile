.PHONY: build test race fuzz bench run fmt vet clean

build:
	go build -o bin/loganalyzer ./cmd/loganalyzer

test:
	go test ./...

race:
	go test -race ./...

fuzz:
	go test -run='^$$' -fuzz=FuzzParse -fuzztime=30s ./parser

bench:
	go test -run='^$$' -bench=. -benchmem ./parser

run:
	go run ./cmd/loganalyzer testdata/sample.log

fmt:
	gofmt -w .

vet:
	go vet ./...

clean:
	rm -rf bin
