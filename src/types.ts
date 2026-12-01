export interface PreviewData {
  headers: string[];
  rows: Record<string, string>[];
  total_rows: number;
}

export interface AppSettings {
  profit_margin: number;
  profit_percentage: number;
  iva_percentage: number;
  shipping_cost: number;
  price_formula: string;
  language: string;
}

export interface AppConfig {
  active_profile: string;
  profiles: Record<string, Record<string, string>>;
  settings: AppSettings;
}

export type TabType =
  | "fornecedores"
  | "novo_ficheiro"
  | "atualizar_loja"
  | "lucro_taxas"
  | "prefixo_sku"
  | "categorias_i"
  | "categorias_m"
  | "destaques"
  | "marcas"
  | "definicoes";

export interface MassiveRule {
  description: string;
  source_categories: string[];
  parent_category: string;
  priority: number;
  mapping_mode: number;
}

export interface HighlightRule {
  keyword: string;
  parent_category: string;
  priority: number;
}

export interface BrandRule {
  brand: string;
  category: string;
  subcategory: string;
  parent_category: string;
  priority: number;
}
