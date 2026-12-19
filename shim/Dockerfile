# Static ha-shim on an empty image. Go cross-compiles, so the arm64 image is built without emulation.
FROM --platform=$BUILDPLATFORM golang:1.24-alpine AS build
ARG TARGETOS TARGETARCH
WORKDIR /src
COPY go.mod ./
COPY *.go ./
RUN CGO_ENABLED=0 GOOS=$TARGETOS GOARCH=$TARGETARCH go build -trimpath -ldflags "-s -w" -o /ha-shim .

FROM scratch
COPY --from=build /ha-shim /ha-shim
COPY personas /personas
ENV HOST=0.0.0.0 PORT=8081 UPSTREAM=http://llama:8080 PERSONA_DIR=/personas
EXPOSE 8081
USER 65534:65534
ENTRYPOINT ["/ha-shim"]
