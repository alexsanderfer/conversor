# Plano de Migração e Replicação: Python/Tkinter para Rust + Tauri v2

**Objetivo:** Reescrita completa da aplicação desktop `conversor` (conversor de CSVs de fornecedores para Jumpseller, Woocomerce, Shopify e atualização por SKU) de Python 3.14/Tkinter para Rust (backend nativo ultrarrápido com `cargo`/`rustc`) e Tauri v2 (frontend moderno com TypeScript, Vite, React/Tailwind CSS e Shadcn UI).

---

## Fase 1: Fundação do Novo Projeto (Tauri + Frontend Moderno)

1. **Inicialização do Tauri v2 & Vite**:
   - Criar o projeto Tauri: `npm create tauri-app@latest` (selecionando TypeScript, React e Vite).
   - Configurar o `Cargo.toml` do Rust com as dependências essenciais: `serde`, `serde_json`, `csv`, `tokio`, `reqwest`, `hmac`, `sha2`, `uuid`.
2. **Design System & UI (Estilo Moderno / Industrial / Clean)**:
   - Configurar Tailwind CSS e Shadcn UI (ou componentes acessíveis equivalentes) para uma interface limpa, com suporte nativo a modo escuro/claro (Dark/Light mode).
   - Substituir janelas modais simples do Tkinter por diálogos deslizantes (`Dialog`, `Sheet`), tabelas virtuais performáticas (`TanStack Table` ou `Ag-Grid`) para pré-visualização de grandes CSVs, e notificações toast elegantes.

---

## Fase 2: Estruturação da Camada de Comunicação (IPC)

1. **Definição dos Comandos IPC (Tauri Commands)**:
   - Substituir chamadas diretas de Python por comandos assíncronos seguros em Rust:
     - `load_csv_preview(file_path: String) -> PreviewData`
     - `save_field_mapping(profile_name: String, mapping: HashMap<String, String>) -> bool`
     - `convert_csv_file(config: ConvertConfig) -> ConversionResult`
     - `sync_store_skus(store_file: String, supplier_file: String) -> SyncResult`
     - `verify_license(license_key: String) -> LicenseStatus`

---

## Fase 3: Migração das Regras de Negócio e Funcionalidades

1. **Mapeamento de Campos e Perfis (`field_mapping.py`)**:
   - Migrar a persistência JSON (`field_mapping_config.json`) para structs Rust com serialização `serde`.
   - Criar tela de mapeamento drag-and-drop ou seleção intuitiva de colunas.
2. **Regras de Preço, IVA, Desconto e Estoque (`_calc_price`)**:
   - Replicar o motor de cálculo em Rust:
     - Lucro estimado %, Desconto %, Lucro obtido % (`max(0.0, estimado - desconto)`).
     - Regimes de IVA (Empresa com IVA / Isenta de IVA).
     - Sequências de aplicação:
       - a) Preço » Lucro obtido » IVA
       - b) Preço » IVA » Lucro obtido
     - Operadores de estoque (`>`, `<`) e estado (`available` / `not-available`).
3. **Classificação Automática de Categorias (`category_classifier.py`)**:
   - Migrar o classificador de palavras-chave e regras massivas/individuais (Mapeamento 1, 2 e 3) para motor em Rust com correspondência por caminhos (`path matching`).
4. **Atualização de Loja por SKU e Preços Auxiliares (`_jumpseller_precos.json`)**:
   - Implementar o cruzamento de produtos por SKU em Rust, gravando estado auxiliar e gerando logs detalhados de produtos criados e atualizados.
5. **Gerenciamento de Licenciamento HMAC e Machine Fingerprint (`license_manager.py`)**:
   - Portar a validação offline baseada em HMAC-SHA256, verificação de relógio (anti-tamper) e estado em `%LOCALAPPDATA%/ConversorJumpseller`.

---

## Fase 4: Testes, Empacotamento e Distribuição

1. **Testes Unitários (Cargo Test)**:
   - Traduzir os testes unitários de Python (`tests/`) para testes em Rust (`cargo test`), garantindo 100% de cobertura nos cálculos de preço, regras de categoria e fluxos de conversão.
2. **Build de Produção e Distribuição**:
   - Configurar o Tauri Bundler para gerar instaladores nativos ultracompactos e assinados para Windows (`.msi` / `.exe`), macOS (`.dmg`) e Linux (`.AppImage` / `.deb`), substituindo o PyInstaller por binários nativos de alta performance e baixo consumo de memória.
