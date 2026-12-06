LEASES ?= testdata/dhcpd.leases

.PHONY: run build test cover vet fmt clean

run:
	go run ./cmd/leaseview -all $(LEASES)

build:
	go build -o bin/leaseview ./cmd/leaseview

test:
	go test -race ./...

cover:
	go test -coverprofile=coverage.out ./... && go tool cover -func=coverage.out

vet:
	go vet ./...

fmt:
	gofmt -w .

clean:
	rm -rf bin coverage.out
