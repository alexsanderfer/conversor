# Remodelação da Aba "Categorias I" e Pré-visualização Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remodelar a aba "Categorias I" na GUI Tkinter (`gui/csv_converter_gui.py`) para corrigir a ordem e campos dos 3 mapeamentos, ajustar os botões e texto de remoção, e inserir um painel de pré-visualização (preview) ao lado da lista de regras aplicadas.

**Architecture:** A interface da aba "Categorias I" será reorganizada com três blocos distintos de mapeamento (Mapeamento 1, 2 e 3), um bloco inferior de gestão de regras com o texto instrucional e botões, e um painel de pré-visualização lado a lado.

**Tech Stack:** Python 3.14, Tkinter, Pytest/Unittest.

**Spec:** `docs/superpowers/specs/2026-11-30-categorias-i-remodelagem-design.md`

## Global Constraints
- Utilizar Português Europeu em todos os textos da interface.
- Manter compatibilidade retroativa com `field_mapping_config.json` e regras existentes (`mapping_mode` 1, 2, 3).
- Não quebrar testes existentes.

## Review Focus
1. **Validação de campos obrigatórios**: Garantir que cada mapeamento valida corretamente a seleção antes de adicionar a regra.
2. **Atualização da pré-visualização**: Verificar se o preview é atualizado quando regras são adicionadas ou removidas.
3. **Consistência de layout**: Garantir que os três mapeamentos e o preview ficam bem dimensionados no Tkinter.

---

### Task 1: Reestruturar os 3 Mapeamentos na Aba "Categorias I"

**Files:**
- Modify: `gui/csv_converter_gui.py`
- Test: `tests/test_category_mappings_modes.py`

**Interfaces:**
- Consumes: `add_keyword_rule`, `get_keyword_rules`, `remove_keyword_rule`
- Produces: `_add_map1_rule`, `_add_map2_rule`, `_add_map3_rule`

- [ ] **Step 1: Escrever teste unitário para adicionar regras de mapeamento 1, 2 e 3**

```python
def test_add_mapping_rules_individual(self):
    from gui.csv_converter_gui import add_keyword_rule, get_keyword_rules
    # Testar mapeamento 1 (mode 2)
    add_keyword_rule("Informatica", "", "Tech", mapping_mode=2)
    # Testar mapeamento 2 (mode 1)
    add_keyword_rule("Livros", "", "Cultura", mapping_mode=1)
    # Testar mapeamento 3 (mode 3)
    add_keyword_rule("", "Romance", "Cultura", mapping_mode=3)
    rules = get_keyword_rules()
    self.assertTrue(any(r.get("mapping_mode") == 2 for r in rules))
    self.assertTrue(any(r.get("mapping_mode") == 1 for r in rules))
    self.assertTrue(any(r.get("mapping_mode") == 3 for r in rules))
```

- [ ] **Step 2: Atualizar `_build_tab_caturas_individuais` em `gui/csv_converter_gui.py` com os 3 mapeamentos ordenados e com os campos solicitados**

- [ ] **Step 3: Executar testes para verificar se passam**

Run: `uv run python -m unittest tests/test_category_mappings_modes.py -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add gui/csv_converter_gui.py tests/test_category_mappings_modes.py
git commit -m "feat: reestruturar 3 mapeamentos na aba Categorias I"
```

---

### Task 2: Adicionar Painel de Pré-visualização e Gestão de Regras

**Files:**
- Modify: `gui/csv_converter_gui.py`

**Interfaces:**
- Consumes: `_adv_rules_listbox`, `convert_row`
- Produces: Painel de preview lateral com regras aplicadas na aba Categorias I.

- [ ] **Step 1: Adicionar Treeview de preview ao lado da lista de regras avançadas na aba Categorias I**

- [ ] **Step 2: Implementar atualização dinâmica do preview ao adicionar/remover regras**

- [ ] **Step 3: Verificar testes gerais de integração e conversão**

Run: `uv run python -m unittest discover -s tests -p "test_*.py" -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add gui/csv_converter_gui.py
git commit -m "feat: adicionar pré-visualização ao lado da lista de regras em Categorias I"
```
