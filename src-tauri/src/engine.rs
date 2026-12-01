use serde::{Deserialize, Serialize};
use std::collections::HashMap;

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct PricingConfig {
    pub base_price: f64,
    pub profit_margin: f64,
    pub discount_percentage: f64,
    pub vat_rate: f64,
    pub vat_included: bool,
    pub calculation_sequence: String,
}

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct ConvertedRow {
    pub sku: String,
    pub name: String,
    pub description: String,
    pub price: String,
    pub stock: String,
    pub category: String,
    pub status: String,
    pub brand: String,
    pub barcode: String,
    pub images: String,
    pub weight: String,
}

pub fn parse_stock(stock_str: &str) -> i32 {
    let trimmed = stock_str.trim();
    if trimmed.starts_with('>') {
        if let Ok(val) = trimmed[1..].trim().parse::<i32>() {
            return val + 1;
        }
    } else if trimmed.starts_with('<') {
        if let Ok(val) = trimmed[1..].trim().parse::<i32>() {
            return (val - 1).max(0);
        }
    } else if let Ok(val) = trimmed.parse::<i32>() {
        return val;
    }
    0
}

pub fn parse_stock_status(stock_str: &str) -> (i32, String) {
    let qty = parse_stock(stock_str);
    let status = if qty > 0 { "available".to_string() } else { "not-available".to_string() };
    (qty, status)
}

pub fn calculate_final_price(base: f64, est_margin: f64, discount: f64, vat: f64, vat_regime: &str, sequence: &str) -> f64 {
    let obtained_margin = (est_margin - discount).max(0.0);
    let final_price;

    if sequence == "vat_then_profit" {
        let with_vat = if vat_regime == "company" { base * (1.0 + vat / 100.0) } else { base };
        final_price = with_vat * (1.0 + obtained_margin / 100.0);
    } else {
        let with_profit = base * (1.0 + obtained_margin / 100.0);
        final_price = if vat_regime == "company" { with_profit * (1.0 + vat / 100.0) } else { with_profit };
    }

    (final_price * 100.0).round() / 100.0
}

pub fn convert_row_full(row: &HashMap<String, String>, sku_prefix: &str, margin: f64, discount: f64, vat: f64, vat_regime: &str, sequence: &str) -> ConvertedRow {
    let name = row.get("design").or_else(|| row.get("nome")).cloned().unwrap_or_default();
    let desc = row.get("descricao").cloned().unwrap_or_default();
    let raw_price = row.get("preco").or_else(|| row.get("price")).cloned().unwrap_or_else(|| "0".into());
    let raw_stock = row.get("stock").cloned().unwrap_or_else(|| "0".into());
    let raw_ref = row.get("ref").or_else(|| row.get("codigo")).or_else(|| row.get("sku")).cloned().unwrap_or_else(|| "000".into());
    let brand = row.get("marca").cloned().unwrap_or_default();
    let barcode = row.get("codigo").cloned().unwrap_or_default();
    let images = row.get("imagem").cloned().unwrap_or_default();
    let weight = row.get("peso").cloned().unwrap_or_else(|| "0".into());

    let (qty, status) = parse_stock_status(&raw_stock);

    let clean_price = raw_price.replace("€", "").replace(" ", "").replace(",", ".");
    let base = clean_price.parse::<f64>().unwrap_or(0.0);
    let final_price_val = calculate_final_price(base, margin, discount, vat, vat_regime, sequence);
    let price = format!("{:.2}", final_price_val);

    let mut sku = raw_ref;
    if !sku_prefix.is_empty() && !sku.starts_with(sku_prefix) {
        sku = format!("{}{}", sku_prefix, sku);
    }

    let category = crate::categories::classify_product(&name, &desc);

    ConvertedRow {
        sku,
        name,
        description: desc,
        price,
        stock: qty.to_string(),
        category,
        status,
        brand,
        barcode,
        images,
        weight,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_parse_stock() {
        assert_eq!(parse_stock("> 5"), 6);
        assert_eq!(parse_stock("10"), 10);
    }

    #[test]
    fn test_calculate_final_price() {
        let p = calculate_final_price(10.0, 40.0, 0.0, 23.0, "company", "profit_then_vat");
        assert!(p > 10.0);
    }
}
