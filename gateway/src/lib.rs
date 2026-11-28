pub mod config;
pub mod error;
pub mod logs;
pub mod state;

use axum::{extract::State, routing::get, Json, Router};
use serde::Serialize;
use state::AppState;
use std::sync::Arc;
// use tower_http::trace::TraceLayer;


#[derive(Serialize)]
struct HealthResponse {
    status: &'static str,
    service: &'static str,
}

// create_router is the entry point for the router. It takes in the AppState and returns a Router.
pub fn create_router(state: Arc<AppState>) -> Router {
    Router::new()
        .route("/health", get(health_check))
        .with_state(state)
}

async fn health_check(State(_state): State<Arc<AppState>>) -> Json<HealthResponse> {
    Json(HealthResponse {
        status: "ok",
        service: "sieve-gateway",
    })
}
