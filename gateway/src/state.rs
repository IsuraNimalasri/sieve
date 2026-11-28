#[derive(Default)]
pub struct AppState {
    // Next steps will add:
    // - pattern_matcher
    // - rate_limiter
}

impl AppState {
    pub fn new() -> Self {
        Self::default()
    }
}