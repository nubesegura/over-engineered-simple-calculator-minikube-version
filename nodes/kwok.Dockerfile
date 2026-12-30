FROM golang:1.26-trixie AS build
WORKDIR /src
COPY . .
RUN CGO_ENABLED=0 go build -p 2 -trimpath -ldflags="-s -w" -o /karpenter ./kwok
FROM gcr.io/distroless/static-debian13:nonroot
COPY --from=build /karpenter /karpenter
ENTRYPOINT ["/karpenter"]
