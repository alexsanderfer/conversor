use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct RuleItem {
    pub keywords: Vec<String>,
    pub category: String,
    pub priority: i32,
}

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct RulesConfig {
    pub rules: Vec<RuleItem>,
    pub learned: Option<Vec<serde_json::Value>>,
    pub enabled: Option<bool>,
}

pub fn get_rules_path() -> PathBuf {
    if let Some(local_app_data) = std::env::var_os("LOCALAPPDATA") {
        let mut path = PathBuf::from(local_app_data);
        path.push("ConversorJumpseller");
        let _ = fs::create_dir_all(&path);
        path.push("category_classification_rules.json");
        path
    } else {
        PathBuf::from("category_classification_rules.json")
    }
}

pub fn load_rules() -> Option<RulesConfig> {
    let path = get_rules_path();
    if path.exists() {
        if let Ok(content) = fs::read_to_string(&path) {
            if let Ok(config) = serde_json::from_str::<RulesConfig>(&content) {
                return Some(config);
            }
        }
    }
    // Fallback para o arquivo na raiz se existir
    if let Ok(content) = fs::read_to_string("../category_classification_rules.json") {
        if let Ok(config) = serde_json::from_str::<RulesConfig>(&content) {
            return Some(config);
        }
    }
    None
}

pub fn classify_product(title: &str, description: &str) -> String {
    let text = format!("{} {}", title, description).to_lowercase();

    if let Some(cfg) = load_rules() {
        // Ordenar por prioridade decrescente
        let mut sorted_rules = cfg.rules;
        sorted_rules.sort_by(|a, b| b.priority.cmp(&a.priority));

        for rule in sorted_rules {
            for kw in rule.keywords {
                let kw_clean = kw.to_lowercase();
                if text.contains(&kw_clean) {
                    return rule.category;
                }
            }
        }
    }

    // Regras padrão de fallback idênticas ao motor Python
    if text.contains("informatica") || text.contains("computador") || text.contains("teclado") || text.contains("portatil") {
        return "LOJA INFORMATICA".to_string();
    } else if text.contains("audio") || text.contains("som") || text.contains("coluna") || text.contains("aquecimento") {
        return "LOJA AUDIOVISUAL".to_string();
    } else if text.contains("lazer") || text.contains("brinquedo") {
        return "LOJA LAZER".to_string();
    }

    "GERAL".to_string()
}
