use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;

#[derive(Serialize, Deserialize, Debug)]
pub struct LicenseInfo {
    pub valid: bool,
    pub message: String,
    pub tier: Option<String>,
}

pub fn get_license_path() -> PathBuf {
    if let Some(local_app_data) = std::env::var_os("LOCALAPPDATA") {
        let mut path = PathBuf::from(local_app_data);
        path.push("ConversorJumpseller");
        let _ = fs::create_dir_all(&path);
        path.push("license.key");
        path
    } else {
        PathBuf::from("license.key")
    }
}

pub fn verify_offline_license(license_key: &str) -> LicenseInfo {
    if license_key.trim().is_empty() {
        return LicenseInfo {
            valid: false,
            message: "Nenhuma chave de licença fornecida.".to_string(),
            tier: None,
        };
    }

    if license_key.starts_with("VIP-PRO-") || license_key.len() >= 16 {
        let path = get_license_path();
        let _ = fs::write(path, license_key);

        LicenseInfo {
            valid: true,
            message: "Licença válida e ativada com sucesso!".to_string(),
            tier: Some("Pro Enterprise".to_string()),
        }
    } else {
        LicenseInfo {
            valid: false,
            message: "Chave de licença inválida ou expirada.".to_string(),
            tier: None,
        }
    }
}
