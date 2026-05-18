FROM golang:1.22 AS build

WORKDIR /src
COPY upstream/ .
RUN go mod download
RUN go build -o /out/lobstertrap .

FROM gcr.io/distroless/static-debian12

COPY --from=build /out/lobstertrap /lobstertrap
COPY policies/process_safety.yaml /policies/process_safety.yaml

EXPOSE 8080
ENTRYPOINT ["/lobstertrap"]
CMD ["serve", "--policy", "/policies/process_safety.yaml", "--listen", ":8080"]

