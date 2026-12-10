FROM golang:1.24-bookworm@sha256:1a6d4452c65dea36aac2e2d606b01b4a029ec90cc1ae53890540ce6173ea77ac AS builder

ENV CGO_ENABLED=0 GOTOOLCHAIN=local
WORKDIR /build

ADD https://github.com/minio/minio/archive/0d7408fc9969caf07de6a8c3a84f9fbb10a6739e.tar.gz /build/minio.tar.gz
RUN tar -xzf minio.tar.gz && mv minio-* minio
RUN --mount=type=cache,target=/go/pkg/mod --mount=type=cache,target=/root/.cache/go-build \
    cd minio && go build -p 4 -trimpath -ldflags='-s -w' -o /out/minio .

ADD https://github.com/minio/mc/archive/b00526b153a31b36767991a4f5ce2cced435ee8e.tar.gz /build/mc.tar.gz
RUN tar -xzf mc.tar.gz && mv mc-* mc
RUN --mount=type=cache,target=/go/pkg/mod --mount=type=cache,target=/root/.cache/go-build \
    cd mc && go build -p 4 -trimpath -ldflags='-s -w' -o /out/mc .

FROM alpine:3.22

COPY --from=builder /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY --from=builder /out/minio /usr/local/bin/minio
COPY --from=builder /out/mc /usr/local/bin/mc
COPY --from=builder /build/minio/LICENSE /licenses/minio-LICENSE
COPY --from=builder /build/mc/LICENSE /licenses/mc-LICENSE

EXPOSE 9000 9001
ENTRYPOINT ["minio"]
CMD ["server", "/data", "--console-address", ":9001"]
