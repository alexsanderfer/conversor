use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::fs;
use std::path::PathBuf;

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct AppSettings {
    pub profit_margin: f64,
    pub profit_percentage: f64,
    pub iva_percentage: f64,
    pub shipping_cost: f64,
    pub price_formula: String,
    pub language: String,
}

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct AppConfig {
    pub active_profile: String,
    pub profiles: HashMap<String, HashMap<String, String>>,
    pub settings: AppSettings,
}

impl Default for AppConfig {
    fn default() -> Self {
        let mut profiles = HashMap::new();
        let mut p1 = HashMap::new();
        p1.insert("sku_prefix".to_string(), "VIP-".to_string());
        profiles.insert("Padrão".to_string(), p1.clone());
        profiles.insert("Viptronica".to_string(), p1);

        Self {
            active_profile: "Viptronica".to_string(),
            profiles,
            settings: AppSettings {
                profit_margin: 1.40,
                profit_percentage: 40.0,
                iva_percentage: 23.0,
                shipping_cost: 0.0,
                price_formula: "vat_then_profit".to_string(),
                language: "pt-PT".to_string(),
            },
        }
    }
}

pub fn get_config_path() -> PathBuf {
    if let Some(local_app_data) = std::env::var_os("LOCALAPPDATA") {
        let mut path = PathBuf::from(local_app_data);
        path.push("ConversorJumpseller");
        let _ = fs::create_dir_all(&path);
        path.push("field_mapping_config.json");
        path
    } else {
        PathBuf::from("field_mapping_config.json")
    }
}

pub fn load_config() -> AppConfig {
    let path = get_config_path();
    if path.exists() {
        if let Ok(content) = fs::read_to_string(&path) {
            if let Ok(config) = serde_json::from_str::<AppConfig>(&content) {
                return config;
            }
        }
    }
    let default_config = AppConfig::default();
    let _ = save_config(&default_config);
    default_config
}

pub fn save_config(config: &AppConfig) -> Result<(), String> {
    let path = get_config_path();
    let content = serde_json::to_string_pretty(config).map_err(|e| e.to_string())?;
    fs::write(path, content).map_err(|e| e.to_string())
}
