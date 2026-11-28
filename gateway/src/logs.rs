use tracing_subscriber::{fmt, layer::SubscriberExt, util::SubscriberInitExt, EnvFilter};

/// Initializes industry-standard structured JSON logging for the gateway.
/// Controlled via the `RUST_LOG` environment variable (defaults to `info`).
pub fn init_logging() {
    let env_filter = EnvFilter::try_from_default_env()
        .unwrap_or_else(|_| EnvFilter::new("gateway=info,tower_http=info"));

    tracing_subscriber::registry()
        .with(env_filter)
        .with(
            fmt::layer()
                .json() // Industry-standard machine-readable JSON logs
                .with_target(true)
                .with_current_span(true)
                .flatten_event(true),
        )
        .init();
}