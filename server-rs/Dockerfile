# Multi-stage production Dockerfile for server-rs
FROM rust:1.95-slim-bookworm AS builder

WORKDIR /usr/src/server-rs

# Copy manifests
COPY server-rs/Cargo.toml server-rs/Cargo.lock ./

# Stub every explicit Cargo target ([[bench]] sim_scale too) or cargo cannot load the manifest
RUN mkdir -p src benches \
    && echo "fn main() {}" > src/main.rs \
    && echo "" > src/lib.rs \
    && echo "fn main() {}" > benches/sim_scale.rs \
    && cargo build --release --locked --bin server-rs \
    && rm -rf src benches

# Copy real sources and embedded content
COPY schemas /usr/src/schemas
COPY contracts/content /usr/src/contracts/content
COPY content/bestiary /usr/src/content/bestiary
COPY content/dungeons /usr/src/content/dungeons
COPY content/generated /usr/src/content/generated
COPY content/towns /usr/src/content/towns
COPY content/maps /usr/src/content/maps
COPY content/story /usr/src/content/story
COPY server-rs/src ./src
COPY server-rs/benches ./benches
COPY server-rs/tests ./tests

# Build release binary
RUN touch src/main.rs src/lib.rs \
    && cargo build --release --locked --bin server-rs

# Runtime image
FROM debian:bookworm-slim AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --from=builder /usr/src/server-rs/target/release/server-rs /app/server-rs
# Maps that declare a baked "heightmap" read it at runtime and fail closed if it is missing.
COPY --from=builder /usr/src/content/maps /app/content/maps

# Run as non-root user
RUN useradd -m -u 1000 -U appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 2567

ENV BIND_ADDR=0.0.0.0:2567 \
    AGONES_ENABLED=false \
    NAKAMA_SERVER_KEY=defaultkey \
    RUST_LOG=info

CMD ["/app/server-rs"]
