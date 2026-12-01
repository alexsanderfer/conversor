# Migração Completa para Rust + Tauri v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reescrita completa da aplicação desktop `conversor` de Python/Tkinter para um binário nativo de alta performance em Rust (backend) e Tauri v2 com React, TypeScript e Tailwind CSS (frontend moderno).

**Architecture:** Arquitetura limpa dividida em backend Rust (lógica de negócio, motor de preços, parsing de CSV, licença HMAC) e frontend React/TypeScript via Tauri v2 IPC commands seguros.

**Tech Stack:** Rust, Tauri v2, Vite, React, TypeScript, Tailwind CSS, Serde, CSV, Reqwest, HMAC, SHA2, UUID.

**Spec:** `docs/superpowers/plans/2026-12-01-migracao-rust-tauri.md`

## Global Constraints

- O backend deve ser inteiramente em Rust puro, garantindo máxima performance e uso mínimo de memória.
- O frontend deve usar Tauri v2 com React, TypeScript e Tailwind CSS, substituindo o Tkinter por uma UI moderna e responsiva.
- Paridade exata de regras de negócio com o conversor Python atual (cálculo de preço, IVA, descontos, operadores de estoque e licenças HMAC).
- Suporte a multiplataforma (foco principal em Windows `.exe` / `.msi`).

## Review Focus

1. **Integridade de Fórmulas de Preço e IVA:** Garantir que as sequências de IVA e Lucro obtido (`max(0.0, estimado - desconto)`) batam exatamente com os testes Python legados.
2. **Robustez no Parsing de CSVs de Fornecedores:** Lidar com codificações variadas (`utf-8-sig`) e delimitadores (`;`) em grandes volumes de dados.
3. **Validação de Licença HMAC Offline:** Segurança anti-tamper e validação de fingerprint de máquina idêntica ao `license_manager.py`.
4. **Segurança IPC no Tauri v2:** Tipagem estrita de todos os comandos IPC entre frontend e backend.
5. **Tratamento de Estoque (`>` e `<`):** Conversão precisa de operadores de stock para estados `available` e `not-available`.

---

## Task 1: Inicialização do Projeto Tauri v2 & Estrutura Base (`conversor-tauri`)

**Files:**
- Create: `conversor-tauri/package.json`
- Create: `conversor-tauri/src-tauri/Cargo.toml`
- Create: `conversor-tauri/src-tauri/src/lib.rs`
- Test: `conversor-tauri/src-tauri/tests/engine_test.rs`

**Interfaces:**
- Consumes: Nenhum
- Produces: Estrutura inicial do Tauri v2 com Rust e dependências configuradas.

- [ ] **Step 1: Criar o esqueleto do Tauri v2**
Configurar o projeto `conversor-tauri` com Vite, React e TypeScript, e ajustar o `Cargo.toml` com as dependências `serde`, `serde_json`, `csv`, `tokio`, `reqwest`, `hmac`, `sha2`, `uuid`.
- [ ] **Step 2: Verificar compilação do backend Rust**
Executar `cargo check` dentro de `conversor-tauri/src-tauri` para garantir que todas as dependências do Rust resolvem corretamente.
- [ ] **Step 3: Commit**
```bash
git add conversor-tauri
git commit -m "feat(tauri): inicializar projeto Tauri v2 e dependências Rust"
```

---

## Task 2: Implementação do Motor de Negócios em Rust (`engine.rs`)

**Files:**
- Create: `conversor-tauri/src-tauri/src/engine.rs`
- Modify: `conversor-tauri/src-tauri/src/lib.rs`
- Test: `conversor-tauri/src-tauri/tests/engine_test.rs`

**Interfaces:**
- Consumes: Configurações de perfil e dados brutos de CSV.
- Produces: `calc_price()`, `parse_stock()`, `convert_row()`.

- [ ] **Step 1: Escrever testes unitários para cálculo de preço e IVA em Rust**
Criar `tests/engine_test.rs` testando as sequências de IVA e lucro obtido.
- [ ] **Step 2: Implementar `engine.rs` com as regras de preço e estoque**
Portar a lógica de `_calc_price` e operadores de stock de Python para Rust.
- [ ] **Step 3: Executar testes unitários**
Executar `cargo test` e verificar que passam com sucesso.
- [ ] **Step 4: Commit**
```bash
git add conversor-tauri/src-tauri/src/engine.rs conversor-tauri/src-tauri/tests/engine_test.rs
git commit -m "feat(rust): implementar motor de preços, IVA e estoque em Rust"
```

---

## Task 3: Comandos IPC e Integração Tauri (`lib.rs`)

**Files:**
- Modify: `conversor-tauri/src-tauri/src/lib.rs`
- Test: `conversor-tauri/src-tauri/tests/ipc_test.rs`

**Interfaces:**
- Consumes: Funções de `engine.rs`.
- Produces: Comandos Tauri (`load_csv_preview`, `save_field_mapping`, `convert_csv_file`, `verify_license`).

- [ ] **Step 1: Implementar comandos IPC no Tauri**
Definir os comandos Tauri assíncronos e registrá-los no construtor do Tauri em `lib.rs`.
- [ ] **Step 2: Validar compilação IPC**
Executar `cargo build` na pasta do Tauri.
- [ ] **Step 3: Commit**
```bash
git add conversor-tauri/src-tauri/src/lib.rs
git commit -m "feat(tauri): implementar comandos IPC para preview, conversão e licença"
```

---

## Task 4: Frontend Moderno (React + Tailwind CSS + Shadcn UI)

**Files:**
- Create: `conversor-tauri/src/App.tsx`
- Create: `conversor-tauri/src/components/CsvUploader.tsx`
- Create: `conversor-tauri/src/components/PriceSettings.tsx`

**Interfaces:**
- Consumes: Comandos IPC do Tauri.
- Produces: Interface gráfica moderna em React.

- [ ] **Step 1: Configurar Tailwind CSS e componentes base**
Configurar o design system moderno com modo escuro/claro e componentes responsivos.
- [ ] **Step 2: Implementar telas principais (Upload, Mapeamento, Preços, Conversão)**
Criar componentes para upload de CSV, ajuste de margens/IVA e disparo de conversão.
- [ ] **Step 3: Commit**
```bash
git add conversor-tauri/src
git commit -m "feat(ui): implementar interface moderna com React e Tailwind CSS"
```
