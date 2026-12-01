use serde::{Deserialize, Serialize};

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct PricingConfig {
    pub base_price: f64,
    pub profit_margin: f64, // percentual ex: 20.0 para 20%
    pub discount_percentage: f64, // percentual ex: 5.0 para 5%
    pub vat_rate: f64, // percentual ex: 23.0 para 23%
    pub vat_included: bool,
    pub calculation_sequence: String, // "profit_then_vat" ou "vat_then_profit"
}

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct CalculatedPrice {
    pub final_price: f64,
    pub estimated_profit: f64,
    pub obtained_profit: f64,
    pub vat_amount: f64,
}

pub fn calculate_price(config: &PricingConfig) -> CalculatedPrice {
    let base = config.base_price;
    let obtained_margin = (config.profit_margin - config.discount_percentage).max(0.0);
    let obtained_mult = 1.0 + (obtained_margin / 100.0);
    let vat_mult = 1.0 + (config.vat_rate / 100.0);

    let final_price;
    let estimated_profit = base * (config.profit_margin / 100.0);
    let obtained_profit;
    let vat_amount;

    if config.calculation_sequence == "vat_then_profit" {
        // Preço » IVA » Lucro obtido
        let with_vat = if !config.vat_included {
            base * vat_mult
        } else {
            base
        };
        vat_amount = if !config.vat_included { with_vat - base } else { with_vat - (base / vat_mult) };
        final_price = with_vat * obtained_mult;
        obtained_profit = final_price - with_vat;
    } else {
        // Preço » Lucro obtido » IVA (Padrão)
        let with_profit = base * obtained_mult;
        obtained_profit = with_profit - base;

        final_price = if !config.vat_included {
            with_profit * vat_mult
        } else {
            with_profit
        };
        vat_amount = if !config.vat_included { final_price - with_profit } else { final_price - (final_price / vat_mult) };
    }

    CalculatedPrice {
        final_price: (final_price * 100.0).round() / 100.0,
        estimated_profit: (estimated_profit * 100.0).round() / 100.0,
        obtained_profit: (obtained_profit * 100.0).round() / 100.0,
        vat_amount: (vat_amount * 100.0).round() / 100.0,
    }
}

pub fn parse_stock_status(stock_str: &str) -> (i32, String) {
    let trimmed = stock_str.trim();
    let mut qty = 0;

    if trimmed.starts_with('>') {
        if let Ok(val) = trimmed[1..].trim().parse::<i32>() {
            qty = val + 1;
        }
    } else if trimmed.starts_with('<') {
        if let Ok(val) = trimmed[1..].trim().parse::<i32>() {
            qty = (val - 1).max(0);
        }
    } else if let Ok(val) = trimmed.parse::<i32>() {
        qty = val;
    }

    let status = if qty > 0 { "available".to_string() } else { "not-available".to_string() };
    (qty, status)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_calculate_price_standard() {
        let config = PricingConfig {
            base_price: 100.0,
            profit_margin: 20.0,
            discount_percentage: 5.0,
            vat_rate: 23.0,
            vat_included: false,
            calculation_sequence: "profit_then_vat".into(),
        };
        let res = calculate_price(&config);
        assert!(res.final_price > 100.0);
        assert_eq!(res.obtained_profit, 15.0);
    }

    #[test]
    fn test_parse_stock_operators() {
        let (q1, s1) = parse_stock_status("> 5");
        assert_eq!(q1, 6);
        assert_eq!(s1, "available");

        let (q2, s2) = parse_stock_status("0");
        assert_eq!(q2, 0);
        assert_eq!(s2, "not-available");
    }
}
