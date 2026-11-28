use serde::Deserialize;
use std::{fs, path::Path};


#[derive(Debug, Deserialize, Clone)]
#[serde(default)]
pub struct GatewayConfig {
    pub server: ServerConfig,
    pub rate_limit: RateLimitConfig,
}


/// IP address or hostname the gateway binds to (e.g., "0.0.0.0").
/// TCP port the gateway listens on for incoming requests (0–65535, defaults to 3080).
#[derive(Debug, Deserialize, Clone)]
#[serde(default)]
pub struct ServerConfig {
    pub host: String,
    pub port: u16,  
}


#[derive(Debug, Deserialize, Clone)]
#[serde(default)]
pub struct RateLimitConfig {
    pub enabled: bool,
    pub requests_per_minute: u32,
    pub burst_size: u32,
    pub fallback_key: String,
}

// --------------------------- Default Implementations -----------------


impl Default for GatewayConfig {
    fn default() -> Self {
        Self {
            server: ServerConfig::default(),
            rate_limit: RateLimitConfig::default(),
        }
    }
}

impl Default for ServerConfig {
    fn default() -> Self {
        Self {
            host: "0.0.0.0".to_string(),
            port: 3080,
        }
    }
}

impl Default for RateLimitConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            requests_per_minute: 20,
            burst_size: 5,
            fallback_key: "anonymous".to_string(),
        }
    }
}

impl GatewayConfig {
    pub fn from_file<P: AsRef<Path>>(path: P) -> Result<Self, String> {
        let content = fs::read_to_string(path.as_ref())
            .map_err(|e| format!("failed to read config file: {e}"))?;

        serde_yml::from_str(&content)
            .map_err(|e| format!("failed to parse YAML config: {e}"))
    }
}

// --------------------------- test Functions -----------------
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_valid_yaml_config() {
        let yaml = r#"
server:
  host: "127.0.0.1"
  port: 8080
rate_limit:
  enabled: true
  requests_per_minute: 60
  burst_size: 10
  fallback_key: "guest"
"#;
        let cfg: GatewayConfig = serde_yml::from_str(yaml).unwrap();
        assert_eq!(cfg.server.host, "127.0.0.1");
        assert_eq!(cfg.server.port, 8080);
        assert_eq!(cfg.rate_limit.requests_per_minute, 60);
        assert_eq!(cfg.rate_limit.burst_size, 10);
        assert_eq!(cfg.rate_limit.fallback_key, "guest");
    }

    #[test]
    fn falls_back_to_defaults_for_missing_fields() {
        let yaml = r#"
server:
  port: 9000
"#;
        let cfg: GatewayConfig = serde_yml::from_str(yaml).unwrap();
        assert_eq!(cfg.server.host, "0.0.0.0");
        assert_eq!(cfg.server.port, 9000);
        assert!(cfg.rate_limit.enabled);
        assert_eq!(cfg.rate_limit.requests_per_minute, 20);
    }
}