# MinIO server + mc client built from the official source (github.com/minio).
# Reason: minio/minio and minio/mc images are no longer pullable from Docker Hub
# or quay.io (pull access denied / 401, checked 2026-12-10). Same software, built locally.
FROM golang:1 AS build
ENV CGO_ENABLED=0
RUN git clone --depth 1 https://github.com/minio/minio.git /src/minio && \
    cd /src/minio && go build -trimpath -o /out/minio . && \
    git clone --depth 1 https://github.com/minio/mc.git /src/mc && \
    cd /src/mc && go build -trimpath -o /out/mc .

FROM alpine:3
RUN apk add --no-cache ca-certificates
COPY --from=build /out/minio /out/mc /usr/bin/
EXPOSE 9000 9001
ENTRYPOINT ["minio"]
