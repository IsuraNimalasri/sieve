
use gateway::{config::GatewayConfig, create_router, logs::init_logging, state::AppState};
use std::sync::Arc;
use tokio::net::TcpListener;

#[tokio::main]
async fn main() {
    init_logging();

    let config = GatewayConfig::from_file("gateway.yml").unwrap_or_else(|err| {
        tracing::warn!(error = %err, "Failed to read gateway.yml, using default config");
        GatewayConfig::default()
    });

    let addr = format!("{}:{}", config.server.host, config.server.port);
    let state = Arc::new(AppState::new());
    let app = create_router(state);

    let listener = TcpListener::bind(&addr)
        .await
        .unwrap_or_else(|e| panic!("failed to bind {addr}: {e}"));

    tracing::info!(address = %addr, "SIEVE Layer 0 gateway listening");
    axum::serve(listener, app)
        .await
        .expect("server error");
}