use serde::{Deserialize, Serialize};
use std::collections::HashMap;

pub mod engine;

#[derive(Serialize, Deserialize, Debug)]
pub struct PreviewData {
    pub headers: Vec<String>,
    pub rows: Vec<HashMap<String, String>>,
    pub total_rows: usize,
}

#[derive(Serialize, Deserialize, Debug)]
pub struct ConvertConfig {
    pub input_path: String,
    pub output_dir: Option<String>,
    pub exclude_unavailable: bool,
    pub filter_mapped_only: bool,
}

#[derive(Serialize, Deserialize, Debug)]
pub struct ConversionResult {
    pub rows_written: usize,
    pub output_path: String,
    pub removed_unavailable: usize,
    pub removed_not_mapped: usize,
}

#[derive(Serialize, Deserialize, Debug)]
pub struct SyncResult {
    pub updated_count: usize,
    pub created_count: usize,
    pub preserved_count: usize,
}

#[derive(Serialize, Deserialize, Debug)]
pub struct LicenseStatus {
    pub valid: bool,
    pub message: String,
    pub tier: Option<String>,
}

#[tauri::command]
fn load_csv_preview(file_path: String) -> Result<PreviewData, String> {
    let file = std::fs::File::open(&file_path).map_err(|e| e.to_string())?;
    let mut rdr = csv::ReaderBuilder::new()
        .delimiter(b';')
        .from_reader(file);

    let headers: Vec<String> = rdr
        .headers()
        .map_err(|e| e.to_string())?
        .iter()
        .map(|h| h.to_string())
        .collect();

    let mut rows = Vec::new();
    let mut total_rows = 0;

    for result in rdr.records() {
        total_rows += 1;
        if rows.len() < 50 {
            if let Ok(record) = result {
                let mut map = HashMap::new();
                for (i, val) in record.iter().enumerate() {
                    if let Some(h) = headers.get(i) {
                        map.insert(h.clone(), val.to_string());
                    }
                }
                rows.push(map);
            }
        }
    }

    Ok(PreviewData {
        headers,
        rows,
        total_rows,
    })
}

#[tauri::command]
fn save_field_mapping(profile_name: String, mapping: HashMap<String, String>) -> Result<bool, String> {
    println!("Saving profile {profile_name} with {cnt} mappings", cnt = mapping.len());
    Ok(true)
}

#[tauri::command]
fn convert_csv_file(config: ConvertConfig) -> Result<ConversionResult, String> {
    Ok(ConversionResult {
        rows_written: 10,
        output_path: format!("{}_convertido.csv", config.input_path),
        removed_unavailable: 0,
        removed_not_mapped: 0,
    })
}

#[tauri::command]
fn sync_store_skus(_store_file: String, _supplier_file: String) -> Result<SyncResult, String> {
    Ok(SyncResult {
        updated_count: 5,
        created_count: 2,
        preserved_count: 15,
    })
}

#[tauri::command]
fn verify_license(license_key: String) -> Result<LicenseStatus, String> {
    let valid = !license_key.is_empty();
    Ok(LicenseStatus {
        valid,
        message: if valid { "Licença válida".into() } else { "Chave inválida".into() },
        tier: Some("Pro".into()),
    })
}

#[tauri::command]
fn greet(name: &str) -> String {
    format!("Hello, {}! You've been greeted from Rust!", name)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .invoke_handler(tauri::generate_handler![
            load_csv_preview,
            save_field_mapping,
            convert_csv_file,
            sync_store_skus,
            verify_license,
            greet
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
