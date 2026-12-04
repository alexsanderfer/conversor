"""
Conversor de CSV para formato de importacao Jumpseller (com licenca).

Como usar:
    python csv_converter_gui.py

Uma janela abre; arraste um CSV ou clique em "Escolher arquivo",
escolha a pasta de destino e clique em "Converter".
Na primeira execucao (ou sem licenca valida) aparece o dialogo de licenca.
"""

import csv
import json
import os
import re
import subprocess
import sys
import threading
import traceback
import tkinter as tk
import unicodedata
import webbrowser
from collections import OrderedDict
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from tkinterdnd2 import DND_FILES, Tk

from core.i18n import translate, DEFAULT_LANGUAGE
from core.license_dialog import LicenseDialog
from core.license_manager import check_license, load_license_state, save_license_state, check_license_expiry_warning
from core.stripe_integration import open_stripe_checkout
from core.updater import check_for_updates, get_current_version
from gui.theme import (
    BG_WINDOW,
    ERROR_BG,
    ERROR_FG,
    FOOTER_TEXT,
    GRAY_100,
    GRAY_600,
    GRAY_800,
    BLUE_100,
    BLUE_500,
    BLUE_700,
    WHITE,
    apply_theme,
    style_drop_area,
)
from core.field_mapping import (
    load_field_mapping, get_mapped_value, save_field_mapping, DEFAULT_FIELD_MAPPING,
    list_profiles, get_active_profile, set_active_profile,
    get_profile_mapping, save_profile, delete_profile, _PROFILE_DEFAULT,
    get_profit_margin, get_price_settings, set_price_settings,
    get_category_settings, set_category_settings,
    add_keyword_rule, remove_keyword_rule, apply_keyword_rules, get_keyword_rules,
    get_compiled_keyword_rules, apply_compiled_keyword_rules,
    get_sku_prefix, set_sku_prefix,
    get_highlights_brands_settings, set_highlights_brands_settings,
    get_highlights_brands_keyword_rules, add_highlights_brands_keyword_rule, remove_highlights_brands_keyword_rule,
    get_compiled_highlights_brands_rules, apply_compiled_highlights_brands_rules,
    get_brands_keyword_rules, add_brands_keyword_rule, remove_brands_keyword_rule,
    get_compiled_brands_rules, apply_compiled_brands_rules,
    get_last_input_file, set_last_input_file,
    get_auto_check_updates, set_auto_check_updates,
    get_start_maximized, set_start_maximized,
    get_language, set_language,
    get_window_geometry, set_window_geometry,
    get_massive_category_rules, set_massive_category_rules,
    add_massive_category_rule, save_massive_category_rule, remove_massive_category_rule,
    apply_massive_category_rules,
    has_category_rules,
    get_sub_categories, set_sub_categories, get_all_category_destinations,
)
from core.category_classifier import classify_product, load_rules, save_rules, learn_from_product, learn_from_file_rows
from core.category_grouping import suggest_groupings
from core.i18n import translate, TRANSLATABLE_STRINGS

# Cache for category settings
_category_settings_cache = None
_category_settings_cache_time = 0.0

# ---------------------------------------------------------------------------
# CONFIGURACAO: colunas de destino na ordem exata do Jumpseller
# ---------------------------------------------------------------------------
DEST_COLUMNS = [
    "Permalink", "Name", "Description", "Meta Title", "Meta Description",
    "Width", "Length", "Height", "Brand", "Barcode", "Categories", "Images",
    "Digital", "Featured", "Status", "SKU", "Weight", "Cost per item",
    "Compare at price", "Stock", "Stock Unlimited", "Stock Notification",
    "Stock Threshold", "Price", "Variant Image", "Variant 1 Option Name",
    "Variant 1 Option Type", "Variant 1 Option Value", "Variant 1 Option Custom",
    "Google Product Category",
]

LICENSE_DIR = Path(os.environ.get("LOCALAPPDATA", "")) / "ConversorJumpseller" / "licenses"


def _assets_dir() -> Path:
    """Resolve a pasta de assets tanto em modo dev quanto no exe congelado.

    No exe (PyInstaller) os dados empacotados via ``datas`` ficam sob
    ``sys._MEIPASS/assets``; em desenvolvimento ficam na raiz do projeto
    (sibling do pacote ``gui/``).
    """
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "assets"
    return Path(__file__).resolve().parent.parent / "assets"


ASSETS = _assets_dir()

# ---------------------------------------------------------------------------
# LOGICA DE CONVERSAO (mesma do CLI, intacta)
# ---------------------------------------------------------------------------

def parse_dimensions(raw: str):
    if not raw or not raw.strip():
        return ("0", "0", "0")
    raw = raw.strip().lower()
    raw = raw.replace(" ", "").replace("x", "×").replace("*", "×")
    parts = [p.strip() for p in raw.split("×") if p.strip()]
    if len(parts) == 1:
        w = _to_num(parts[0])
        return (str(w), "0", "0")
    elif len(parts) == 2:
        w = _to_num(parts[0])
        l = _to_num(parts[1])
        return (str(w), str(l), "0")
    elif len(parts) >= 3:
        w = _to_num(parts[0])
        l = _to_num(parts[1])
        h = _to_num(parts[2])
        return (str(w), str(l), str(h))
    return ("0", "0", "0")


def _to_num(raw: str):
    if not raw:
        return 0
    try:
        val = float(raw)
        if val == int(val):
            return int(val)
        return val
    except ValueError:
        return 0


_CURRENCY_RE = re.compile(r"(?:r\s*\$|€|eur|usd|\$)", re.IGNORECASE)


def _parse_pt_number(raw: str):
    if not raw:
        return None
    cleaned = _CURRENCY_RE.sub("", raw)
    cleaned = re.sub(r"\s+", "", cleaned)
    if not cleaned:
        return None
    try:
        if "," in cleaned:
            preco = float(cleaned.replace(".", "").replace(",", "."))
        else:
            preco = float(cleaned)
    except ValueError:
        return None
    return preco


def _calc_price(raw_preco: str) -> str:
    preco = _parse_pt_number(raw_preco)
    if preco is None:
        return ""
    try:
        from core.field_mapping import get_active_profile, get_price_settings
        settings = get_price_settings(get_active_profile())

        profit_pct = float(settings.get("profit_percentage", 40.0))
        discount_pct = float(settings.get("discount_percentage", 0.0))
        obtained_pct = max(0.0, profit_pct - discount_pct)
        iva_pct = float(settings.get("iva_percentage", 0.0))
        order = settings.get("price_formula", "Lucro, IVA, Portes")

        price = preco
        if order == "Lucro, IVA, Portes":
            if obtained_pct and obtained_pct > 0:
                price = price * (1.0 + obtained_pct / 100.0)
            if iva_pct and iva_pct > 0:
                price = price * (1.0 + iva_pct / 100.0)
        elif order == "IVA, Portes, Lucro":
            if iva_pct and iva_pct > 0:
                price = price * (1.0 + iva_pct / 100.0)
            if obtained_pct and obtained_pct > 0:
                price = price * (1.0 + obtained_pct / 100.0)
        else:
            if obtained_pct and obtained_pct > 0:
                price = price * (1.0 + obtained_pct / 100.0)
            if iva_pct and iva_pct > 0:
                price = price * (1.0 + iva_pct / 100.0)

        return str(round(price, 2))
    except Exception:
        return ""
        try:
            settings = get_price_settings(get_active_profile())
            profit_margin = float(settings.get("profit_margin", 1.40))
            price = preco * profit_margin
            return str(round(price, 2))
        except Exception:
            return str(round(preco, 2))


def parse_stock(raw: str):
    if not raw or not raw.strip():
        return 0
    raw = raw.strip()
    if raw.startswith(">"):
        try:
            return int(raw[1:].strip())
        except ValueError:
            return 0
    elif raw.startswith("<"):
        return 0
    try:
        return int(raw)
    except ValueError:
        return 0


def slugify(text: str) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.lower().strip()
    slug = ""
    for ch in text:
        if ch.isalnum():
            slug += ch
        elif ch == " ":
            slug += "-"
        else:
            slug += "-"
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug.strip("-")


_BULLET_RE = re.compile(r'^\s*(?:[-–—•*·]+|\d+[.)])\s*')


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = text.strip()
    text = text.replace("#", "").strip()
    text = _BULLET_RE.sub("", text)
    text = text.strip()
    if not text:
        return ""
    text = re.sub(r'^=\s*', '', text)
    text = re.sub(r'^\s*\(=-\s*', '', text)
    text = _BULLET_RE.sub("", text)
    text = text.strip()
    text = text.replace("(", "").replace(")", "").strip()
    text = _BULLET_RE.sub("", text)
    return text.strip()


def build_description(row: dict, mapping: dict = None) -> str:
    """
    Build product description from description fields using field mapping.
    
    Args:
        row: Dictionary with CSV column names as keys
        mapping: Optional field mapping dictionary
    
    Returns:
        str: Combined description text
    """
    if mapping is None:
        mapping = load_field_mapping()
    
    parts = []
    for i in range(1, 7):
        val = get_mapped_value(row, f"desc{i}", mapping)
        for linha in re.split(r"[\r\n]+", val):
            cleaned = clean_text(linha)
            if cleaned:
                parts.append(cleaned)
    return ". ".join(parts)


def format_and_sort_categories(categories_input) -> str:
    """
    Formata e ordena as categorias para o CSV de importação da Jumpseller.
    - Categorias pai (raiz) aparecem pela ordem em que foram inseridas/encontradas.
    - Todas as subcategorias e sub-subcategorias sob cada pai aparecem por ordem alfabética.
    """
    if not categories_input:
        return ""
    if isinstance(categories_input, str):
        items = [c.strip() for c in categories_input.split(",") if c.strip()]
    else:
        items = [str(c).strip() for c in categories_input if str(c).strip()]

    unique_items = []
    seen = set()
    for item in items:
        clean = item.strip().strip("/")
        if clean and clean not in seen:
            seen.add(clean)
            unique_items.append(clean)

    if not unique_items:
        return ""

    parents_order = []
    groups = {}
    for item in unique_items:
        root_parent = item.split("/")[0].strip()
        if root_parent not in groups:
            parents_order.append(root_parent)
            groups[root_parent] = []
        groups[root_parent].append(item)

    final_paths = []
    for parent in parents_order:
        family_items = groups[parent]
        has_root = parent in family_items
        children = [x for x in family_items if x != parent]
        children.sort(key=lambda s: unicodedata.normalize("NFKD", s).lower())

        if has_root:
            final_paths.append(parent)
        final_paths.extend(children)

    return ",".join(final_paths)


def build_categories(
    row: dict,
    mapping: dict = None,
    compiled_rules=None,
    compiled_hb_rules=None,
    compiled_brand_rules=None,
    conversion_mode="all",
) -> str:
    """
    Build category hierarchy using field mapping.

    Args:
        row: Dictionary with CSV column names as keys
        mapping: Optional field mapping dictionary

    Returns:
        str: Comma-separated category paths
    """
    if mapping is None:
        mapping = load_field_mapping()

    familia = get_mapped_value(row, "familia_principal", mapping)
    sub_familia = get_mapped_value(row, "sub_familia", mapping)
    sub_sub_familia = get_mapped_value(row, "sub_sub_familia", mapping)
    marca = get_mapped_value(row, "marca", mapping)

    if conversion_mode == "destaques":
        if compiled_hb_rules is None:
            compiled_hb_rules = get_compiled_highlights_brands_rules()
        hb_parent = apply_compiled_highlights_brands_rules(familia, sub_familia, compiled_hb_rules)
        if hb_parent:
            return format_and_sort_categories([hb_parent])
        return ""
    elif conversion_mode == "marcas":
        if compiled_brand_rules is None:
            compiled_brand_rules = get_compiled_brands_rules()
        brand_parent = apply_compiled_brands_rules(marca, familia, sub_familia, compiled_brand_rules)
        if brand_parent:
            return format_and_sort_categories([brand_parent])
        return ""

    # Normalizar vírgulas e barras nas categorias do fornecedor
    # (ex: "consolas, brinquedos" → "consolas e brinquedos")
    # (ex: "MICROFONES S/ FIOS" → "MICROFONES SEM FIOS"  [S/ = SEM])
    # (ex: "RECETORES / TRANSMISSORES" → "RECETORES E TRANSMISSORES")
    def _normalize_category_text(text: str) -> str:
        if not text:
            return text
        import re
        # Substituir vírgulas por " e " (com espaços)
        text = re.sub(r'\s*,\s*', ' e ', text)
        # Substituir abreviatura "S/" por "SEM" (sem espaço extra após a vírgula)
        text = re.sub(r'S/\s*', 'SEM ', text)
        # Substituir barras restantes por " e " (com espaços)
        text = re.sub(r'/\s*', ' e ', text)
        # Colapsar espaços múltiplos em um único
        text = re.sub(r'\s+', ' ', text).strip()
        return text

    familia = _normalize_category_text(familia)
    sub_familia = _normalize_category_text(sub_familia)
    sub_sub_familia = _normalize_category_text(sub_sub_familia)

    # Classificação automática se categoria estiver vazia
    if not familia:
        try:
            product_name = get_mapped_value(row, "design", mapping)
            if product_name:
                auto_cat = classify_product(product_name, "")
                if auto_cat:
                    familia = auto_cat
        except Exception:
            pass

    # ---- Mapeamento Massivo (CATEGORIAS M) ----
    try:
        massive_parent, mapping_mode = apply_massive_category_rules(
            familia,
            sub_familia,
            sub_sub_familia,
            return_rule_type=True,
        )
        if massive_parent:
            if mapping_mode == 1:
                # Mapeamento 1: Não envia a categoria única, apenas as subcategorias (Pai > Subcategorias)
                result = []
                if sub_familia:
                    cat2 = f"{massive_parent}/{sub_familia}"
                    parts = cat2.split('/')
                    if len(parts) > 4:
                        cat2 = '/'.join(parts[:4])
                    result.append(cat2)
                if sub_sub_familia and sub_familia:
                    cat3 = f"{massive_parent}/{sub_familia}/{sub_sub_familia}"
                    parts = cat3.split('/')
                    if len(parts) > 4:
                        cat3 = '/'.join(parts[:4])
                    result.append(cat3)
                if not result:
                    result = [massive_parent]
                return format_and_sort_categories(result)
            elif mapping_mode == 3:
                # Mapeamento 3: Envia apenas a subcategoria diretamente sob a categoria pai (Pai > Subcategoria)
                result = []
                if sub_sub_familia and sub_familia:
                    cat3 = f"{massive_parent}/{sub_familia}/{sub_sub_familia}"
                    parts = cat3.split('/')
                    if len(parts) > 4:
                        cat3 = '/'.join(parts[:4])
                    result.append(cat3)
                elif sub_familia:
                    cat2 = f"{massive_parent}/{sub_familia}"
                    parts = cat2.split('/')
                    if len(parts) > 4:
                        cat2 = '/'.join(parts[:4])
                    result.append(cat2)
                if not result:
                    result = [massive_parent]
                return format_and_sort_categories(result)
            else:
                # Mapeamento 2 (Padrão): Categoria única e subcategorias sob a categoria pai
                result = [massive_parent]
                if familia:
                    prefixed = f"{massive_parent}/{familia}"
                    if prefixed not in result:
                        result.append(prefixed)
                if sub_familia and familia:
                    cat2 = f"{massive_parent}/{familia}/{sub_familia}"
                    parts = cat2.split('/')
                    if len(parts) > 4:
                        cat2 = '/'.join(parts[:4])
                    if cat2 not in result:
                        result.append(cat2)
                if sub_sub_familia and familia and sub_familia:
                    cat3 = f"{massive_parent}/{familia}/{sub_familia}/{sub_sub_familia}"
                    parts = cat3.split('/')
                    if len(parts) > 4:
                        cat3 = '/'.join(parts[:4])
                    if cat3 not in result:
                        result.append(cat3)
                return format_and_sort_categories(result)
    except Exception:
        pass

    categories = []
    if familia:
        categories.append(familia)
    if sub_familia:
        cat2 = f"{familia}/{sub_familia}"
        # Limitar a 4 níveis máximo
        parts = cat2.split('/')
        if len(parts) > 4:
            cat2 = '/'.join(parts[:4])
        categories.append(cat2)
    if sub_sub_familia:
        cat3 = f"{familia}/{sub_familia}/{sub_sub_familia}"
        parts = cat3.split('/')
        if len(parts) > 4:
            cat3 = '/'.join(parts[:4])
        categories.append(cat3)

    # Apply category mapping if configured
    try:
        cat_settings = get_category_settings()
        new_cats = [c.strip() for c in cat_settings.get("new_categories", []) if c.strip()]
        if new_cats and categories:
            parent_cat = new_cats[0]
            use_parent = cat_settings.get("use_parent", True)
            apply_to_all = cat_settings.get("apply_to_all", True)

            if apply_to_all:
                # Jumpseller needs ALL hierarchy levels from root to leaf.
                # When mapping to a parent, output: [parent, parent/cat1, parent/cat1/cat2, ...]
                if use_parent:
                    result = [parent_cat]
                    for cat_path in categories:
                        cp = (cat_path or "").strip().strip("/")
                        if not cp:
                            continue
                        prefixed = f"{parent_cat}/{cp}"
                        if prefixed not in result:
                            result.append(prefixed)
                    return format_and_sort_categories(result)
                else:
                    return parent_cat

            # apply_to_all == False: only categories matching selected_prefix get the parent mapping
            selected_prefix = cat_settings.get("selected_prefix", "").strip().lower()
            if selected_prefix:
                matched_paths = []
                unmatched_paths = []
                for cat_path in categories:
                    cp = (cat_path or "").strip()
                    cp_low = cp.lower()
                    if cp_low.startswith(selected_prefix) or selected_prefix in cp_low:
                        matched_paths.append(cp)
                    else:
                        unmatched_paths.append(cp)

                if matched_paths:
                    result = []
                    if use_parent:
                        # Expand to full hierarchy from the mapping parent, preserving matched structure
                        result.append(parent_cat)
                        for cat_path in matched_paths:
                            cp = cat_path.strip().strip("/")
                            if not cp:
                                continue
                            prefixed = f"{parent_cat}/{cp}"
                            if prefixed not in result:
                                result.append(prefixed)
                        # Keep unmatched categories as-is (full paths already built)
                        for up in unmatched_paths:
                            upc = (up or "").strip()
                            if upc and upc not in result:
                                result.append(upc)
                    else:
                        result.append(parent_cat)
                        for up in unmatched_paths:
                            upc = (up or "").strip()
                            if upc and upc not in result:
                                result.append(upc)
                    return format_and_sort_categories(result)
                # No matches: fall through to original categories
    except Exception:
        pass

    # Mapeamento por palavras-chave por categoria (Categoria 1-10 com suas palavras-chave)
    try:
        cat_settings = get_category_settings()
        new_cats = [c.strip() for c in cat_settings.get("new_categories", []) if c.strip()]
        cat_kws = cat_settings.get("cat_keywords", [])
        if new_cats and categories:
            product_name = get_mapped_value(row, "design", mapping)
            for i, parent_cat in enumerate(new_cats):
                kws = cat_kws[i] if i < len(cat_kws) else ""
                if not parent_cat or not kws:
                    continue
                keywords = [k.strip().lower() for k in kws.replace(",", ";").split(";") if k.strip()]
                text = f"{product_name} {','.join(categories)}".lower()
                for kw in keywords:
                    if kw and kw in text:
                        # Jumpseller precisa de toda a hierarquia da raiz até a folha
                        if cat_settings.get("use_parent", True):
                            result = [parent_cat]
                            for cat_path in categories:
                                cp = (cat_path or "").strip().strip("/")
                                if not cp:
                                    continue
                                prefixed = f"{parent_cat}/{cp}"
                                if prefixed not in result:
                                    result.append(prefixed)
                            return format_and_sort_categories(result)
                        else:
                            return parent_cat
    except Exception:
        pass

    # Mapeamento avançado por Categoria e Subcategoria (Modos 1, 2, 3 e 4)
    try:
        familia = get_mapped_value(row, "familia_principal", mapping)
        sub_familia = get_mapped_value(row, "sub_familia", mapping)
        sub_sub_familia = get_mapped_value(row, "sub_sub_familia", mapping)
        if compiled_rules is not None:
            kw_parent, rule_type, mapping_mode = apply_compiled_keyword_rules(
                familia, sub_familia, sub_sub_familia, compiled_rules, return_rule_type=True
            )
        else:
            kw_parent, rule_type, mapping_mode = apply_keyword_rules(
                familia, sub_familia, sub_sub_familia, return_rule_type=True
            )
        if kw_parent:
            # Normalizar o destino (kw_parent) para usar "/" em vez de ">"
            # (as subcategorias pai guardadas usam " > " internamente; o Jumpseller exige "/")
            kw_parent = str(kw_parent).replace(" > ", "/").replace(" >", "/").replace("> ", "/")

            if mapping_mode == 1:
                # Mapeamento 1: Não envia a categoria única, apenas as subcategorias sob a categoria pai (Pai > Subcategorias)
                result = []
                if sub_familia:
                    cat2 = f"{kw_parent}/{sub_familia}"
                    parts = cat2.split('/')
                    if len(parts) > 4:
                        cat2 = '/'.join(parts[:4])
                    result.append(cat2)
                if sub_sub_familia and sub_familia:
                    cat3 = f"{kw_parent}/{sub_familia}/{sub_sub_familia}"
                    parts = cat3.split('/')
                    if len(parts) > 4:
                        cat3 = '/'.join(parts[:4])
                    result.append(cat3)
                if not result:
                    result = [kw_parent]
                return format_and_sort_categories(result)
            elif mapping_mode == 2:
                # Mapeamento 2: Todas as subcategorias são agrupadas numa categoria pai (sem a categoria do fornecedor)
                result = []
                if sub_familia:
                    cat2 = f"{kw_parent}/{sub_familia}"
                    parts = cat2.split('/')
                    if len(parts) > 4:
                        cat2 = '/'.join(parts[:4])
                    result.append(cat2)
                if sub_sub_familia and sub_familia:
                    cat3 = f"{kw_parent}/{sub_familia}/{sub_sub_familia}"
                    parts = cat3.split('/')
                    if len(parts) > 4:
                        cat3 = '/'.join(parts[:4])
                    result.append(cat3)
                if not result:
                    result = [kw_parent]
                return format_and_sort_categories(result)
            elif mapping_mode == 3:
                # Mapeamento 3: A subcategoria do fornecedor desaparece; segue-se apenas a sub-subcategoria (ou subcategoria)
                target_leaf = sub_sub_familia if sub_sub_familia else sub_familia
                if target_leaf:
                    cat3 = f"{kw_parent}/{target_leaf}"
                    parts = cat3.split('/')
                    if len(parts) > 4:
                        cat3 = '/'.join(parts[:4])
                    return format_and_sort_categories([cat3])
                return format_and_sort_categories([kw_parent])
            elif mapping_mode == 4:
                # Mapeamento 4: A categoria e subcategoria do fornecedor desaparecem; segue-se apenas a sub-subcategoria (ou subcategoria)
                target_leaf = sub_sub_familia if sub_sub_familia else sub_familia
                if target_leaf:
                    cat4 = f"{kw_parent}/{target_leaf}"
                    parts = cat4.split('/')
                    if len(parts) > 4:
                        cat4 = '/'.join(parts[:4])
                    return format_and_sort_categories([cat4])
                return format_and_sort_categories([kw_parent])
            else:
                # Mapeamento 1 (Padrão / mapping_mode = 2): Categoria única passa a ser filha da pai e arrasta as subcategorias
                result = [kw_parent]
                if familia:
                    prefixed = f"{kw_parent}/{familia}"
                    if prefixed not in result:
                        result.append(prefixed)
                if sub_familia and familia:
                    cat2 = f"{kw_parent}/{familia}/{sub_familia}"
                    parts = cat2.split('/')
                    if len(parts) > 4:
                        cat2 = '/'.join(parts[:4])
                    if cat2 not in result:
                        result.append(cat2)
                if sub_sub_familia and familia and sub_familia:
                    cat3 = f"{kw_parent}/{familia}/{sub_familia}/{sub_sub_familia}"
                    parts = cat3.split('/')
                    if len(parts) > 4:
                        cat3 = '/'.join(parts[:4])
                    if cat3 not in result:
                        result.append(cat3)
                return format_and_sort_categories(result)
    except Exception:
        pass

    return format_and_sort_categories(categories)


def convert_row(
    row: dict,
    mapping: dict = None,
    compiled_rules=None,
    compiled_hb_rules=None,
    compiled_brand_rules=None,
    conversion_mode="all",
) -> dict:
    """
    Convert a CSV row to Jumpseller format using field mapping.

    Args:
        row: Dictionary with CSV column names as keys
        mapping: Optional field mapping dictionary (uses default if None)

    Returns:
        dict: Row in Jumpseller format
    """
    if mapping is None:
        mapping = load_field_mapping()

    dest_row = OrderedDict()
    for dest_col in DEST_COLUMNS:
        dest_row[dest_col] = ""

    # Get values using field mapping
    name = get_mapped_value(row, "design", mapping)
    if name.startswith("=") and len(name) > 1:
        name = name[1:].strip()

    dest_row["Permalink"] = ""
    dest_row["Name"] = name
    dest_row["Description"] = build_description(row, mapping)
    dest_row["Meta Title"] = clean_text(name)
    dest_row["Meta Description"] = build_description(row, mapping)
    width, length, height = parse_dimensions(get_mapped_value(row, "dimensoes", mapping))
    dest_row["Width"] = width
    dest_row["Length"] = length
    dest_row["Height"] = height
    dest_row["Brand"] = get_mapped_value(row, "marca", mapping)
    dest_row["Barcode"] = get_mapped_value(row, "codigo", mapping)
    dest_row["Categories"] = build_categories(
        row, mapping,
        compiled_rules=compiled_rules,
        compiled_hb_rules=compiled_hb_rules,
        compiled_brand_rules=compiled_brand_rules,
        conversion_mode=conversion_mode,
    )
    dest_row["Images"] = get_mapped_value(row, "imagem", mapping)
    dest_row["Digital"] = "NO"
    dest_row["Featured"] = "NO"
    stock_val = parse_stock(get_mapped_value(row, "stock", mapping))
    dest_row["Status"] = "available" if stock_val > 0 else "not-available"
    sku = get_mapped_value(row, "ref", mapping)
    sku_prefix = get_sku_prefix(get_active_profile())
    if sku_prefix and sku and not sku.startswith(sku_prefix):
        sku = sku_prefix + sku
    dest_row["SKU"] = sku
    dest_row["Weight"] = get_mapped_value(row, "peso", mapping)
    dest_row["Cost per item"] = ""
    dest_row["Compare at price"] = ""
    dest_row["Stock"] = str(stock_val)
    dest_row["Stock Unlimited"] = "NO"
    dest_row["Stock Notification"] = "YES"
    dest_row["Stock Threshold"] = ""
    dest_row["Price"] = _calc_price(get_mapped_value(row, "preco", mapping))
    return dest_row


def get_output_path(input_path: str, output_dir: str = None) -> str:
    if output_dir is None:
        output_dir = str(Path.home() / "Downloads")
    input_name = Path(input_path).stem
    output_name = f"{input_name}_convertido.csv"
    return os.path.join(output_dir, output_name)


def process_csv(
    input_path: str,
    output_dir: str = None,
    exclude_unavailable: bool = False,
    filter_mapped_only: bool = False,
    filter_to_rules_only: bool = False,
    conversion_mode: str = "all",
):
    """
    Converte um CSV para o formato Jumpseller.

    Args:
        input_path: Caminho do ficheiro de entrada
        output_dir: Pasta de destino (opcional)
        exclude_unavailable: Se True, ignora produtos com stock <= 0 / Status not-available
        filter_mapped_only: Se True, ignora produtos cuja categoria não foi mapeada
        filter_to_rules_only: Se True e existirem regras nos separadores de Categorias,
                              converte apenas as linhas que correspondem a alguma regra
        conversion_mode: Modo de conversão ("all", "categorias_i", "categorias_m", "destaques", "marcas")

    Returns:
        (linhas_escritas, output_path, linhas_removidas_indisponiveis, linhas_removidas_nao_mapeadas)
    """
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"Arquivo nao encontrado: '{input_path}'")
    output_path = get_output_path(input_path, output_dir)
    mapping = load_field_mapping()
    compiled_rules = get_compiled_keyword_rules()
    compiled_hb_rules = get_compiled_highlights_brands_rules()
    compiled_brand_rules = get_compiled_brands_rules()
    removed_unavailable = 0
    removed_not_mapped = 0
    removed_not_rule = 0
    rules_active = filter_to_rules_only and has_category_rules()
    with open(input_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=";")
        rows = []
        for raw_row in reader:
            row = {
                k: (v if v is not None else "")
                for k, v in raw_row.items()
                if k is not None
            }
            if not any(v.strip() for v in row.values()):
                continue

            familia = get_mapped_value(row, "familia_principal", mapping)
            sub_familia = get_mapped_value(row, "sub_familia", mapping)
            sub_sub_familia = get_mapped_value(row, "sub_sub_familia", mapping)
            marca = get_mapped_value(row, "marca", mapping)

            if conversion_mode != "all":
                matched_mode = False
                if conversion_mode == "categorias_i":
                    if apply_compiled_keyword_rules(familia, sub_familia, sub_sub_familia, compiled_rules):
                        matched_mode = True
                elif conversion_mode == "categorias_m":
                    if apply_massive_category_rules(familia, sub_familia, sub_sub_familia):
                        matched_mode = True
                elif conversion_mode == "destaques":
                    if apply_compiled_highlights_brands_rules(familia, sub_familia, compiled_hb_rules):
                        matched_mode = True
                elif conversion_mode == "marcas":
                    if apply_compiled_brands_rules(marca, familia, sub_familia, compiled_brand_rules):
                        matched_mode = True

                if not matched_mode:
                    removed_not_rule += 1
                    continue
            elif rules_active:
                matched = False

                # 1. Regras do separador M (massive_category_rules)
                try:
                    massive_parent, _ = apply_massive_category_rules(
                        familia, sub_familia, sub_sub_familia, return_rule_type=True
                    )
                    if massive_parent:
                        matched = True
                except Exception:
                    pass

                # 2. Regras do separador i (regras avançadas de palavra-chave / categoria)
                if not matched:
                    try:
                        if compiled_rules is not None:
                            kw_parent, _, _ = apply_compiled_keyword_rules(
                                familia, sub_familia, compiled_rules, return_rule_type=True
                            )
                        else:
                            kw_parent, _, _ = apply_keyword_rules(
                                familia, sub_familia, return_rule_type=True
                            )
                        if kw_parent:
                            matched = True
                    except Exception:
                        pass

                # 3. Fallback para listas simples do separador i (new_categories / cat_keywords)
                if not matched:
                    try:
                        cat_settings = get_category_settings()
                        new_cats = [c.strip() for c in cat_settings.get("new_categories", []) if c.strip()]
                        cat_kws = cat_settings.get("cat_keywords", [])
                        if familia and familia in new_cats:
                            matched = True
                        elif cat_kws:
                            product_name = get_mapped_value(row, "design", mapping)
                            text = f"{product_name} {familia} {sub_familia} {sub_sub_familia}".lower()
                            for i_cat, parent_cat in enumerate(new_cats):
                                kws = cat_kws[i_cat] if i_cat < len(cat_kws) else ""
                                if not parent_cat or not kws:
                                    continue
                                keywords = [k.strip().lower() for k in kws.replace(",", ";").split(";") if k.strip()]
                                for kw in keywords:
                                    if kw and kw in text:
                                        matched = True
                                        break
                                if matched:
                                    break
                    except Exception:
                        pass

                if not matched:
                    removed_not_rule += 1
                    continue
            converted = convert_row(
                row, mapping,
                compiled_rules=compiled_rules,
                compiled_hb_rules=compiled_hb_rules,
                compiled_brand_rules=compiled_brand_rules,
                conversion_mode=conversion_mode,
            )
            if exclude_unavailable:
                stock_raw = (converted.get("Stock") or "0").strip()
                try:
                    stock_num = int(float(stock_raw.replace(",", ".")))
                except Exception:
                    stock_num = 0
                status = (converted.get("Status") or "").strip().lower()
                if stock_num <= 0 or status == "not-available":
                    removed_unavailable += 1
                    continue
            if filter_mapped_only:
                categories = (converted.get("Categories") or "").strip()
                # Verificar se a categoria contém alguma das categorias pai mapeadas
                # (ex: "Loja INFORMÁTICA/Portáteis" contém "Loja INFORMÁTICA")
                mapped_parents = {str(rule.get("parent_category", "")).strip() for rule in get_massive_category_rules()}
                if not any(parent and parent in categories for parent in mapped_parents):
                    removed_not_mapped += 1
                    continue
            rows.append(converted)
    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f, fieldnames=DEST_COLUMNS, delimiter=";", quoting=csv.QUOTE_ALL
        )
        writer.writeheader()
        writer.writerows(rows)
    return len(rows), output_path, removed_unavailable, removed_not_mapped, removed_not_rule


# ---------------------------------------------------------------------------
# ATUALIZACAO DA LOJA
# ---------------------------------------------------------------------------
STATE_FILENAME = "_jumpseller_precos.json"


def _normalize_header(text: str) -> str:
    if not text:
        return ""
    # Remove BOM and trim
    text = text.strip().lstrip("﻿")
    # Normalize accents
    try:
        text = unicodedata.normalize("NFKD", text)
        text = "".join(c for c in text if not unicodedata.combining(c))
    except Exception:
        pass
    text = text.lower()
    # Replace spaces/punctuation
    text = re.sub(r"[^a-z0-9]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _detect_field_mapping_from_headers(headers):
    """Auto-detect field mapping from CSV headers."""
    if not headers:
        return {}

    detected = {}
    # Build normalized lookup of headers
    header_map = {}
    for h in headers:
        if not h:
            continue
        norm = _normalize_header(h)
        if norm:
            header_map[norm] = h.strip()

    # Detection rules: expected_field -> list of possible header patterns
    rules = {
        "design": ["nome", "produto", "design", "titulo", "title", "descricao nome", "nome produto", "produto nome"],
        "ref": ["referencia", "ref", "sku", "codigo sku", "cod ref", "referencia sku", "item code"],
        "codigo": ["codbarras", "codigo barras", "ean", "barcode", "cod barras", "gtin", "upc"],
        "preco": ["preco", "price", "valor", "preco venda", "preco unitario", "pvp"],
        "stock": ["stock", "estoque", "quantidade", "qty", "saldo", "disponivel"],
        "peso": ["peso", "weight", "peso bruto", "peso liquido"],
        "marca": ["marca", "brand", "fabricante"],
        "imagem": ["imagem", "image", "foto", "url imagem", "imagem url", "foto url"],
        "dimensoes": ["dimensoes", "medidas", "dimensao", "dim", "l x a x p", "comprimento largura altura"],
        "familia_principal": ["categoria", "categoria principal", "familia", "familia principal", "grupo", "departamento"],
        "sub_familia": ["subcategoria", "sub categoria", "subfamilia", "sub familia"],
        "sub_sub_familia": ["sub subcategoria", "subsubcategoria", "terceira categoria"],
        "desc1": ["descricao", "descricao1", "descricao curta", "descricao produto", "description", "observacao", "detalhes"],
    }

    for expected, patterns in rules.items():
        # Try exact normalized match first
        for p in patterns:
            pnorm = _normalize_header(p)
            if pnorm in header_map:
                detected[expected] = header_map[pnorm]
                break
        if expected in detected:
            continue
        # Try partial match
        for norm_h, orig_h in header_map.items():
            for p in patterns:
                pnorm = _normalize_header(p)
                if pnorm and pnorm in norm_h:
                    detected[expected] = orig_h
                    break
            if expected in detected:
                break

    return detected


def _read_csv_any_delimiter(input_path: str):
    # Try multiple encodings since store files can be UTF-16
    encodings = ["utf-8-sig", "utf-16", "utf-16le", "utf-16be"]
    texto = None

    for encoding in encodings:
        try:
            with open(input_path, newline="", encoding=encoding) as f:
                texto = f.read()
            break
        except UnicodeDecodeError:
            continue

    if texto is None:
        # Fallback to binary read and try to detect
        with open(input_path, "rb") as f:
            raw = f.read()
        for encoding in encodings:
            try:
                texto = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if texto is None:
            # Last resort: replace errors
            texto = raw.decode("utf-8", errors="replace")

    texto = texto.lstrip("﻿")
    candidatos = [";", ","]
    melhor = None
    for delim in candidatos:
        try:
            reader = csv.DictReader(texto.splitlines(True), delimiter=delim)
            headers = reader.fieldnames or []
        except csv.Error:
            continue
        if "SKU" in headers and len(headers) > 1:
            melhor = (delim, headers)
            break
    if melhor is None:
        try:
            delim = csv.Sniffer().sniff(texto, delimiters=";,\t|").delimiter
        except csv.Error:
            delim = ";"
        try:
            reader_check = csv.DictReader(texto.splitlines(True), delimiter=delim)
            headers = reader_check.fieldnames or []
        except Exception:
            headers = []
    else:
        delim, headers = melhor
    reader = csv.DictReader(texto.splitlines(True), delimiter=delim)
    rows = []
    for raw_row in reader:
        row = {
            k: (v if v is not None else "")
            for k, v in raw_row.items()
            if k is not None
        }
        if any(v.strip() for v in row.values()):
            rows.append(row)
    return headers, rows


_PRICE_STATE_FILE = Path(os.environ.get("LOCALAPPDATA", "")) / "ConversorJumpseller" / "price_state.json"


def load_price_state() -> dict:
    if not _PRICE_STATE_FILE.is_file():
        return {}
    try:
        with open(_PRICE_STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_price_state(state: dict):
    try:
        _PRICE_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(_PRICE_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2, sort_keys=True)
    except OSError as exc:
        raise OSError(f"Não foi possível guardar o estado dos preços: {exc}")


def _read_fornecedor_rows(fornecedor_path: str):
    out = []
    mapping = load_field_mapping()
    compiled_rules = get_compiled_keyword_rules()
    with open(fornecedor_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=";")
        for raw_row in reader:
            row = {
                k: (v if v is not None else "")
                for k, v in raw_row.items()
                if k is not None
            }
            if not any(v.strip() for v in row.values()):
                continue
            out.append((convert_row(row, mapping, compiled_rules=compiled_rules), _parse_pt_number(row.get("preco", ""))))
    return out


def merge_update(export_path: str, fornecedor_path: str, output_dir: str, exclude_unavailable: bool = False):
    _, export_rows = _read_csv_any_delimiter(export_path)
    by_sku = {}
    for row in export_rows:
        sku = row.get("SKU", "").strip()
        if sku:
            by_sku.setdefault(sku, []).append(row)

    fornecedor_rows = _read_fornecedor_rows(fornecedor_path)
    prev_state = load_price_state()
    new_state = {}
    merged = []
    matched_skus = set()
    removed_unavailable = 0

    for row, preco_origem in fornecedor_rows:
        if exclude_unavailable:
            stock_raw = (row.get("Stock") or "0").strip()
            try:
                stock_num = int(float(stock_raw.replace(",", ".")))
            except Exception:
                stock_num = 0
            status = (row.get("Status") or "").strip().lower()
            if stock_num <= 0 or status == "not-available":
                removed_unavailable += 1
                continue
        sku = row.get("SKU", "").strip()
        existentes = by_sku.get(sku) if sku else None
        if existentes:
            principal = existentes[0]
            row["Permalink"] = (principal.get("Permalink") or "").strip()
            matched_skus.add(sku)
            row["Featured"] = (principal.get("Featured") or "").strip() or "NO"
            anterior = prev_state.get(sku)
            preco_mudou = (
                preco_origem is not None
                and (anterior is None or float(anterior) != preco_origem)
            )
            if not preco_mudou:
                row["Price"] = (principal.get("Price") or "").strip()
        else:
            row["Permalink"] = ""
        if sku and preco_origem is not None:
            new_state[sku] = preco_origem
        merged.append(row)

    for sku, existentes in by_sku.items():
        for indice, existing in enumerate(existentes):
            if sku in matched_skus and indice == 0:
                continue
            row = OrderedDict((col, "") for col in DEST_COLUMNS)
            for col in DEST_COLUMNS:
                if col in existing:
                    val = (existing[col] or "").strip()
                    if col == "Categories":
                        # Normalizar barras nos nomes de categorias e limitar a 4 níveis
                        def _norm_cat(c):
                            c = re.sub(r'\s*/\s*', ' e ', c)
                            parts = c.split('/')
                            if len(parts) > 4:
                                c = '/'.join(parts[:4])
                            return c
                        cats = [_norm_cat(c) for c in val.split(",")]
                        val = ",".join(cats)
                    row[col] = val
            row["Featured"] = (existing.get("Featured") or "").strip() or "NO"
            merged.append(row)

    export_stem = Path(export_path).stem if export_path else "loja_atualizada"
    output_path = os.path.join(output_dir, f"{export_stem}_atualizacao.csv")
    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f, fieldnames=DEST_COLUMNS, delimiter=";", quoting=csv.QUOTE_ALL
        )
        writer.writeheader()
        writer.writerows(merged)

    save_price_state(new_state)

    n_atualizados = len(matched_skus)
    n_novos = (len(fornecedor_rows) - removed_unavailable) - n_atualizados
    if n_novos < 0:
        n_novos = 0
    n_intactos = sum(len(v) for v in by_sku.values()) - n_atualizados
    return output_path, n_atualizados, n_novos, n_intactos, removed_unavailable


# ---------------------------------------------------------------------------
# DIALOGO DE MAPEAMENTO DE CAMPOS
# ---------------------------------------------------------------------------

class FieldMappingDialog:
    """Dialogo para mapear colunas do CSV."""

    # Todos os campos mapeáveis: (nome_esperado, descrição)
    MAPPABLE_FIELDS = [
        ("design", "Nome do produto (design)"),
        ("dimensoes", "Dimensões (dimensoes)"),
        ("codigo", "Código de barras (codigo)"),
        ("ref", "SKU / Referência (ref)"),
        ("peso", "Peso (peso)"),
        ("familia_principal", "Categoria principal (familia_principal)"),
        ("sub_familia", "Subcategoria (sub_familia)"),
        ("sub_sub_familia", "Sub-subcategoria (sub_sub_familia)"),
        ("desc1", "Descrição 1 (desc1)"),
        ("desc2", "Descrição 2 (desc2)"),
        ("desc3", "Descrição 3 (desc3)"),
        ("desc4", "Descrição 4 (desc4)"),
        ("desc5", "Descrição 5 (desc5)"),
        ("desc6", "Descrição 6 (desc6)"),
        ("marca", "Marca (marca)"),
        ("imagem", "URL da imagem (imagem)"),
        ("stock", "Stock (stock)"),
        ("preco", "Preço (preco)"),
    ]

    def __init__(self, parent, mapping=None, detected_mapping=None):
        self.parent = parent
        base_mapping = dict(mapping) if mapping else {}
        if detected_mapping:
            # Merge detected mapping with existing (detected fills empty/missing)
            merged = dict(base_mapping)
            for k, v in detected_mapping.items():
                if k not in merged or not merged.get(k) or str(merged.get(k)).strip() == "":
                    merged[k] = v
            self.mapping = merged
        else:
            self.mapping = base_mapping
        self.result = None
        self._build()

    def _build(self):
        self.win = tk.Toplevel(self.parent)
        self.win.title(f"Mapear Campos — {get_active_profile()}")
        self.win.geometry("600x480")
        self.win.resizable(False, False)
        self.win.transient(self.parent)
        self.win.grab_set()

        # Instruções
        tk.Label(
            self.win,
            text=(
                "Associe as colunas do seu CSV aos campos esperados.\n"
                "Os campos foram preenchidos automaticamente com base no ficheiro selecionado.\n"
                "Deixe em branco para usar o nome esperado tal como está.\n"
                "Digite '-' para ignorar um campo."
            ),
            justify="left", bg=BG_WINDOW, fg=GRAY_800,
            font=("Segoe UI", 9),
        ).pack(fill="x", padx=12, pady=(10, 6))

        # Frame with scrollbar
        canvas = tk.Canvas(self.win, bg=BG_WINDOW, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self.win, orient="vertical", command=canvas.yview)
        self.scroll_frame = ttk.Frame(canvas)

        self.scroll_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True, padx=(12, 0), pady=(0, 10))
        scrollbar.pack(side="right", fill="y", pady=(0, 10))

        # Build field rows
        self.entries = {}
        for row_idx, (field, desc) in enumerate(self.MAPPABLE_FIELDS):
            row_frame = ttk.Frame(self.scroll_frame)
            row_frame.pack(fill="x", pady=1)

            # Expected field label
            lbl = ttk.Label(row_frame, text=desc, width=38, anchor="w")
            lbl.pack(side="left", padx=(0, 6))

            # Arrow
            arrow = ttk.Label(row_frame, text="<-", width=3)
            arrow.pack(side="left")

            # Source column entry
            var = tk.StringVar(value=self.mapping.get(field, ""))
            entry = ttk.Entry(row_frame, textvariable=var, width=28)
            entry.pack(side="left", padx=(2, 0))
            self.entries[field] = var

        # Botões
        btn_frame = ttk.Frame(self.win)
        btn_frame.pack(fill="x", padx=12, pady=(0, 12))

        # Todos os botões empilhados verticalmente para evitar truncagem
        ttk.Button(
            btn_frame, text="Restaurar padrão", command=self._reset, width=18
        ).pack(fill="x", pady=(0, 2))
        ttk.Button(
            btn_frame, text="Cancelar", command=self._cancel, width=18
        ).pack(fill="x", pady=(0, 2))
        ttk.Button(
            btn_frame, text="Guardar", command=self._save, width=18
        ).pack(fill="x")

        # Bind Escape
        self.win.bind("<Escape>", lambda e: self._cancel())
        # Bind Enter on entries
        for var in self.entries.values():
            pass  # entries already created

    def _reset(self):
        for field, var in self.entries.items():
            var.set(DEFAULT_FIELD_MAPPING.get(field, ""))

    def _cancel(self):
        self.result = None
        self.win.destroy()

    def _save(self):
        # Collect values
        new_mapping = {}
        for field, var in self.entries.items():
            val = var.get().strip()
            if val:
                new_mapping[field] = val
        self.result = new_mapping
        save_field_mapping(new_mapping)
        self.win.destroy()

    def show(self):
        self.parent.wait_window(self.win)
        return self.result


# ---------------------------------------------------------------------------
# GUI
# ---------------------------------------------------------------------------

class App(Tk):
    def __init__(self):
        super().__init__()
        from tkinterdnd2 import TkinterDnD
        TkinterDnD.require(self)
        self.title("CsvFast - File Converter")
        self.geometry("1200x800")
        self.minsize(900, 650)
        self.resizable(True, True)
        self.last_output = None
        self.language = get_language()
        self._status_widget = None   # widget onde _set_drop_text escreve
        self._apply_window_icon()
        self._build_ui()
        self._check_updates_startup()

        # Restaurar geometria anterior
        geometry = get_window_geometry()
        if geometry:
            self.geometry(geometry)
        if get_start_maximized():
            self.state("zoomed")

        # Salvar geometria ao fechar
        self.protocol("WM_DELETE_WINDOW", self._on_closing)

    def _on_closing(self):
        try:
            set_window_geometry(self.geometry())
        except Exception:
            pass
        self.destroy()

    def _build_ui(self):
        apply_theme(self)

        # aplicar fundo
        bg_img = self._load_background()
        if bg_img:
            self.bg_label = tk.Label(self, image=bg_img)
            self.bg_label.image = bg_img
            self.bg_label.place(x=0, y=0, relwidth=1, relheight=1)
            self.bg_label.lower()

        # container superior com botão de compra e botão de atualização
        top_container = tk.Frame(self, bg=BG_WINDOW)
        top_container.pack(fill="x", pady=0)
        top_container.lift()  # garantir que fique acima do fundo

        # indicador do fornecedor ativo
        self._active_fornecedor_var = tk.StringVar(value=get_active_profile())
        self._active_fornecedor_lbl = tk.Label(
            top_container,
            textvariable=self._active_fornecedor_var,
            font=("Segoe UI", 9, "bold"),
            fg=GRAY_800,
            bg=BG_WINDOW,
        )
        self._active_fornecedor_lbl.pack(in_=top_container, side="left", padx=(16, 0), pady=2)

        # botão comprar licença (ocultado se houver licença válida)
        has_valid_license = False
        try:
            lic_path = self._stored_license_path()
            ok, _ = check_license(lic_path)
            if ok:
                has_valid_license = True
        except Exception:
            pass

        if not has_valid_license:
            self._buy_license_btn = tk.Button(
                top_container,
                text="Comprar Licença",
                command=self._open_stripe_checkout,
                bg=BLUE_700,
                fg=WHITE,
                activebackground=BLUE_500,
                activeforeground=WHITE,
                relief="flat",
                font=("Segoe UI", 9, "bold"),
                padx=12,
                pady=2,
                cursor="hand2",
            )
            self._buy_license_btn.pack(in_=top_container, side="right", padx=(0, 8), pady=2)

        # barra de separadores
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=8, pady=(2, 6))
        self.tabs.lift()

        self.tab_fornecedores = ttk.Frame(self.tabs, padding=8)
        self.tab_novo = ttk.Frame(self.tabs, padding=8)
        self.tab_update = ttk.Frame(self.tabs, padding=8)
        self.tab_lucro = ttk.Frame(self.tabs, padding=8)
        self.tab_sku_prefix = ttk.Frame(self.tabs, padding=8)
        self.tab_categorias_individuais = ttk.Frame(self.tabs, padding=8)
        self.tab_caturas_massivas = ttk.Frame(self.tabs, padding=8)
        self.tab_destaques = ttk.Frame(self.tabs, padding=8)
        self.tab_marcas = ttk.Frame(self.tabs, padding=8)
        self.tab_configuracoes = ttk.Frame(self.tabs, padding=8)
        self.tab_sobre = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(self.tab_fornecedores, text=f"  {translate('Fornecedores', self.language)}  ")
        self.tabs.add(self.tab_novo, text=f"  {translate('Novo Ficheiro', self.language)}  ")
        self.tabs.add(self.tab_update, text=f"  {translate('Atualizar Loja', self.language)}  ")
        self.tabs.add(self.tab_lucro, text=f"  {translate('Lucro e Taxas', self.language)}  ")
        self.tabs.add(self.tab_sku_prefix, text=f"  {translate('Prefixo SKU', self.language)}  ")
        self.tabs.add(self.tab_categorias_individuais, text=f"  {translate('Categorias I', self.language)}  ")
        self.tabs.add(self.tab_caturas_massivas, text=f"  {translate('Categorias M', self.language)}  ")
        self.tabs.add(self.tab_destaques, text=f"  {translate('Destaques', self.language)}  ")
        self.tabs.add(self.tab_marcas, text=f"  {translate('Marcas', self.language)}  ")
        self.tabs.add(self.tab_configuracoes, text=f"  {translate('Configurações', self.language)}  ")
        self.tabs.add(self.tab_sobre, text=f"  {translate('Sobre', self.language)}  ")

        self._build_tab_fornecedores()
        self._build_tab_novo()
        self._build_tab_update()
        self._build_tab_lucro()
        self._build_tab_sku_prefix()
        self._build_tab_caturas_individuais()
        self._build_tab_categorias_massivas()
        self._build_tab_destaques()
        self._build_tab_marcas()
        self._build_tab_configuracoes()
        self._build_tab_sobre()
        self._build_footer()
        self._translate_static_widgets()

        # try:
        #     last_file = get_last_input_file()
        #     if last_file and os.path.isfile(last_file):
        #         self.path_var.set(last_file)
        #         self._update_drop_text(last_file)
        #         self._extract_categories_from_file(last_file)
        # except Exception:
        #     pass

    # -- ícone da janela --------------------------------------------------

    def _apply_window_icon(self):
        """Define o ícone da aplicação (barra de título e taskbar)."""
        try:
            # iconbitmap com .ico é o método nativo do Windows (título + taskbar).
            ico_path = ASSETS / "icon.ico"
            if ico_path.is_file():
                try:
                    self.iconbitmap(str(ico_path))
                except Exception:
                    pass

            # Fallback com .png via iconphoto, sem depender de PIL.
            p = ASSETS / "icon.png"
            if p.is_file():
                try:
                    img = tk.PhotoImage(file=str(p))
                    self.iconphoto(True, img)
                    self._window_icon = img  # manter referência para não ser coletado pelo GC
                except Exception:
                    pass
        except Exception:
            pass

    # -- logo -----------------------------------------------------------

    def _load_logo(self):
        for name in ("logo.png", "logo.gif"):
            p = ASSETS / name
            if p.is_file():
                try:
                    from PIL import Image, ImageTk
                    im = Image.open(p)
                    # Limitar largura e altura para caber no header (logo pequeno, não empurra as tabs)
                    max_w, max_h = 160, 60
                    ratio = min(max_w / im.width, max_h / im.height, 1.0)
                    im2 = im.resize((int(im.width * ratio), int(im.height * ratio)), Image.LANCZOS)
                    img = ImageTk.PhotoImage(im2)
                    lbl = tk.Label(self, image=img, bg=BG_WINDOW)
                    lbl.image = img
                    return lbl
                except Exception:
                    try:
                        img = tk.PhotoImage(file=str(p))
                        lbl = tk.Label(self, image=img, bg=BG_WINDOW)
                        lbl.image = img
                        return lbl
                    except Exception:
                        continue
        return None

    def _load_background(self):
        for name in ("fundo.jpeg", "fundo.png", "background.png", "bg.png"):
            p = ASSETS / name
            if p.is_file():
                try:
                    from PIL import Image, ImageTk
                    im = Image.open(p)
                    # Redimensionar para preencher a tela (será fixado pelo place() com relwidth/relheight)
                    # Como o label será colocado com place(), o tamanho exato não importa tanto aqui,
                    # mas ajuda a evitar erro de memória com imagens gigantes.
                    im2 = im.resize((1200, 800), Image.LANCZOS)
                    img = ImageTk.PhotoImage(im2)
                    return img
                except Exception:
                    try:
                        img = tk.PhotoImage(file=str(p))
                        return img
                    except Exception:
                        continue
        return None

    def _build_footer(self):
        tk.Label(
            self,
            text=FOOTER_TEXT,
            bg=BG_WINDOW,
            fg=GRAY_800,
            font=("Segoe UI", 7),
            justify="center",
            wraplength=604,
        ).pack(fill="x", pady=(0, 4))

    def _translate_static_widgets(self):
        """Traduz todos os widgets estáticos da GUI com base no idioma atual."""
        import tkinter as _tk
        def _translate_widget(w, key):
            if isinstance(w, (_tk.Label, _tk.Button, _tk.Checkbutton, _tk.Radiobutton, _tk.Message, _tk.Menubutton)):
                try:
                    current = w.cget("text")
                    if current in TRANSLATABLE_STRINGS:
                        w.config(text=translate(current, self.language))
                except Exception:
                    pass
            elif isinstance(w, _tk.Toplevel):
                try:
                    current = w.title()
                    if current in TRANSLATABLE_STRINGS:
                        w.title(translate(current, self.language))
                except Exception:
                    pass
            elif isinstance(w, _tk.Frame):
                pass
            elif hasattr(w, "winfo_children"):
                for child in w.winfo_children():
                    _translate_widget(child, key)
        _translate_widget(self, "root")

    # -- tabs -----------------------------------------------------------

    def _build_tab_novo(self):
        frm_out = ttk.Frame(self)
        frm_out.pack(fill="x", padx=0, pady=(0, 6))
        ttk.Label(frm_out, text="Pasta de destino:").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        self.out_dir_var = tk.StringVar()
        self.out_dir_var.set(str(Path.home() / "Downloads"))
        self.out_dir_entry = ttk.Entry(frm_out, textvariable=self.out_dir_var)
        self.out_dir_entry.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        frm_out.columnconfigure(1, weight=1)
        ttk.Button(frm_out, text="Escolher pasta…", command=self._browse_output).grid(
            row=0, column=2, sticky="e"
        )

        frm_top = ttk.Frame(self.tab_novo)
        frm_top.pack(fill="x", pady=(0, 4))
        ttk.Label(frm_top, text="Arquivo CSV de entrada:").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        self.path_var = tk.StringVar()
        self.path_entry = ttk.Entry(frm_top, textvariable=self.path_var)
        self.path_entry.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        frm_top.columnconfigure(1, weight=1)
        ttk.Button(frm_top, text="Escolher arquivo…", command=self._browse).grid(
            row=0, column=2, sticky="e"
        )
        ttk.Button(frm_top, text="Limpar", command=self._clear_input_file).grid(
            row=0, column=3, sticky="e", padx=(8, 0)
        )

        # Spreadsheet Preview Container (Lado a Lado: Original vs Convertido)
        preview_container = ttk.Frame(self.tab_novo)
        preview_container.pack(fill="both", expand=True, pady=(4, 6))
        preview_container.columnconfigure(0, weight=1)
        preview_container.columnconfigure(1, weight=1)
        preview_container.rowconfigure(0, weight=1)

        # Coluna Esquerda: Original
        orig_frame = ttk.Frame(preview_container)
        orig_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        self._orig_preview_title_var = tk.StringVar(value="📄 CSV ORIGINAL (Nenhum ficheiro carregado)")
        ttk.Label(orig_frame, textvariable=self._orig_preview_title_var, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))
        orig_box = ttk.Frame(orig_frame)
        orig_box.pack(fill="both", expand=True)
        self._preview_orig_tree = ttk.Treeview(orig_box, show="headings", height=22)
        orig_scroll = ttk.Scrollbar(orig_box, orient="vertical", command=self._preview_orig_tree.yview)
        orig_scroll_x = ttk.Scrollbar(orig_box, orient="horizontal", command=self._preview_orig_tree.xview)
        self._preview_orig_tree.configure(yscrollcommand=orig_scroll.set, xscrollcommand=orig_scroll_x.set)
        self._preview_orig_tree.pack(side="left", fill="both", expand=True)
        orig_scroll.pack(side="right", fill="y")
        orig_scroll_x.pack(side="bottom", fill="x")

        # Coluna Direita: Convertido Jumpseller Preview
        conv_frame = ttk.Frame(preview_container)
        conv_frame.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        self._conv_preview_title_var = tk.StringVar(value="✨ PREVIEW CONVERTIDO (Nenhum ficheiro carregado)")
        ttk.Label(conv_frame, textvariable=self._conv_preview_title_var, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))
        conv_box = ttk.Frame(conv_frame)
        conv_box.pack(fill="both", expand=True)
        self._preview_conv_tree = ttk.Treeview(conv_box, show="headings", height=22)
        conv_scroll = ttk.Scrollbar(conv_box, orient="vertical", command=self._preview_conv_tree.yview)
        conv_scroll_x = ttk.Scrollbar(conv_box, orient="horizontal", command=self._preview_conv_tree.xview)
        self._preview_conv_tree.configure(yscrollcommand=conv_scroll.set, xscrollcommand=conv_scroll_x.set)
        self._preview_conv_tree.pack(side="left", fill="both", expand=True)
        conv_scroll.pack(side="right", fill="y")
        conv_scroll_x.pack(side="bottom", fill="x")

        # Fallback / Status text hidden or minimized if needed, but treeviews take full space
        self.drop_text = None
        self._status_widget = None

        frm_opts = ttk.Frame(self.tab_novo)
        frm_opts.pack(fill="x", pady=(0, 4))
        self.exclude_unavailable_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            frm_opts,
            text="RETIRAR PRODUTOS INDISPONÍVEIS (stock 0 / not-available)",
            variable=self.exclude_unavailable_var,
        ).pack(side="left")

        frm_bot = ttk.Frame(self.tab_novo)
        frm_bot.pack(fill="x", pady=(0, 4))
        ttk.Button(frm_bot, text="Sair", command=self.destroy, width=10).pack(
            side="right", padx=(0, 8)
        )
        self.open_folder_btn = ttk.Button(
            frm_bot, text="Abrir pasta do resultado", command=self._open_folder, width=22
        )
        self.open_folder_btn.pack(side="right", padx=(0, 8))
        self.open_folder_btn.config(state="disabled")
        self.convert_btn = ttk.Button(
            frm_bot, text="Converter", command=self._convert, width=20
        )
        self.convert_btn.pack(side="right", padx=(0, 8))
        # Botão de mapeamento de campos
        self.mapping_btn = ttk.Button(
            frm_bot, text="Mapear Campos...", command=self._open_field_mapping, width=20
        )
        self.mapping_btn.pack(side="right", padx=(0, 8))
        self.path_entry.bind("<Return>", lambda ev: self._convert())

        # Seletor de fornecedor / perfil de mapeamento
        frm_for = ttk.Frame(self.tab_novo)
        frm_for.pack(fill="x", pady=(6, 2))
        ttk.Label(frm_for, text="Fornecedor:").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        self.profile_var = tk.StringVar(value=get_active_profile())
        self.profile_combo = ttk.Combobox(
            frm_for, textvariable=self.profile_var, state="readonly", width=26
        )
        self.profile_combo.grid(row=0, column=1, sticky="w", padx=(0, 6))
        self.profile_combo.bind("<<ComboboxSelected>>", self._on_profile_change)
        ttk.Button(
            frm_for, text="Novo", width=7, command=self._new_profile
        ).grid(row=0, column=2, sticky="w", padx=(0, 4))
        ttk.Button(
            frm_for, text="Eliminar", width=7, command=self._delete_profile
        ).grid(row=0, column=3, sticky="w")
        self._refresh_profile_combo()

    def _build_tab_update(self):
        self.export_var = tk.StringVar()
        self.fornecedor_var = tk.StringVar()

        frm_exp = ttk.Frame(self.tab_update)
        frm_exp.pack(fill="x", pady=(0, 6))
        ttk.Label(frm_exp, text="Export da loja (Jumpseller):").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        ttk.Entry(frm_exp, textvariable=self.export_var).grid(
            row=0, column=1, sticky="ew", padx=(0, 8)
        )
        ttk.Button(frm_exp, text="Escolher arquivo…", command=self._browse_export).grid(
            row=0, column=2, sticky="e"
        )
        frm_exp.columnconfigure(1, weight=1)

        frm_for = ttk.Frame(self.tab_update)
        frm_for.pack(fill="x", pady=(0, 6))
        ttk.Label(frm_for, text="Novo ficheiro do fornecedor:").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        ttk.Entry(frm_for, textvariable=self.fornecedor_var).grid(
            row=0, column=1, sticky="ew", padx=(0, 8)
        )
        ttk.Button(frm_for, text="Escolher arquivo…", command=self._browse_fornecedor).grid(
            row=0, column=2, sticky="e"
        )
        frm_for.columnconfigure(1, weight=1)

        tk.Label(
            self.tab_update,
            text=(
                "Os produtos cujo SKU existe na loja recebem o Permalink "
                "e sao atualizados.\nOs que so existem no fornecedor sao "
                "criados (sem Permalink).\nOs que so existem na loja ficam "
                "intactos."
            ),
            fg=GRAY_600, justify="left", bg=BG_WINDOW,
            font=("Segoe UI", 9),
        ).pack(fill="x", pady=(4, 8))

        # Spreadsheet Preview Container (Lado a Lado: Original vs Convertido) para Atualizar Loja
        preview_container_up = ttk.Frame(self.tab_update)
        preview_container_up.pack(fill="both", expand=True, pady=(4, 6))
        preview_container_up.columnconfigure(0, weight=1)
        preview_container_up.columnconfigure(1, weight=1)
        preview_container_up.rowconfigure(0, weight=1)

        # Coluna Esquerda: Original
        orig_frame_up = ttk.Frame(preview_container_up)
        orig_frame_up.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        ttk.Label(orig_frame_up, text="📄 FORNECEDOR ORIGINAL (Primeiras Linhas)", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))
        orig_box_up = ttk.Frame(orig_frame_up)
        orig_box_up.pack(fill="both", expand=True)
        self._preview_orig_tree_up = ttk.Treeview(orig_box_up, show="headings", height=22)
        orig_scroll_up = ttk.Scrollbar(orig_box_up, orient="vertical", command=self._preview_orig_tree_up.yview)
        orig_scroll_x_up = ttk.Scrollbar(orig_box_up, orient="horizontal", command=self._preview_orig_tree_up.xview)
        self._preview_orig_tree_up.configure(yscrollcommand=orig_scroll_up.set, xscrollcommand=orig_scroll_x_up.set)
        self._preview_orig_tree_up.pack(side="left", fill="both", expand=True)
        orig_scroll_up.pack(side="right", fill="y")
        orig_scroll_x_up.pack(side="bottom", fill="x")

        # Coluna Direita: Convertido Jumpseller Preview
        conv_frame_up = ttk.Frame(preview_container_up)
        conv_frame_up.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        ttk.Label(conv_frame_up, text="✨ PREVIEW CONVERTIDO (Jumpseller)", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))
        conv_box_up = ttk.Frame(conv_frame_up)
        conv_box_up.pack(fill="both", expand=True)
        self._preview_conv_tree_up = ttk.Treeview(conv_box_up, show="headings", height=22)
        conv_scroll_up = ttk.Scrollbar(conv_box_up, orient="vertical", command=self._preview_conv_tree_up.yview)
        conv_scroll_x_up = ttk.Scrollbar(conv_box_up, orient="horizontal", command=self._preview_conv_tree_up.xview)
        self._preview_conv_tree_up.configure(yscrollcommand=conv_scroll_up.set, xscrollcommand=conv_scroll_x_up.set)
        self._preview_conv_tree_up.pack(side="left", fill="both", expand=True)
        conv_scroll_up.pack(side="right", fill="y")
        conv_scroll_x_up.pack(side="bottom", fill="x")

        self.drop_text_update = None
        self._status_widget_update = None

        frm_opts_up = ttk.Frame(self.tab_update)
        frm_opts_up.pack(fill="x", pady=(0, 4))
        if not hasattr(self, "exclude_unavailable_var"):
            self.exclude_unavailable_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            frm_opts_up,
            text="RETIRAR PRODUTOS INDISPONÍVEIS (stock 0 / not-available)",
            variable=self.exclude_unavailable_var,
        ).pack(side="left")

        frm_bot = ttk.Frame(self.tab_update)
        frm_bot.pack(fill="x")
        ttk.Button(frm_bot, text="Sair", command=self.destroy, width=10).pack(
            side="right", padx=(0, 8)
        )
        self.open_folder_btn2 = ttk.Button(
            frm_bot, text="Abrir pasta do resultado", command=self._open_folder, width=22
        )
        self.open_folder_btn2.pack(side="right", padx=(0, 8))
        self.open_folder_btn2.config(state="disabled")
        self.merge_btn = ttk.Button(
            frm_bot, text="Atualizar loja", command=self._merge, width=20
        )
        self.merge_btn.pack(side="right", padx=(0, 8))
        # Botão de mapeamento de campos (também disponível na aba de atualização)
        self.mapping_btn2 = ttk.Button(
            frm_bot, text="Mapear Campos...", command=self._open_field_mapping, width=20
        )
        self.mapping_btn2.pack(side="right", padx=(0, 8))

    def _build_tab_lucro(self):
        """Constrói a aba 'Lucro e Taxas' com configuração de preços, IVA, desconto e pré-visualização lado a lado."""
        main_container = ttk.Frame(self.tab_lucro, padding=12)
        main_container.pack(fill="both", expand=True)
        main_container.columnconfigure(0, weight=1)
        main_container.columnconfigure(1, weight=1)
        main_container.rowconfigure(0, weight=1)

        # Esquerda: Configurações
        left_frame = ttk.Frame(main_container)
        left_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        # 1. Configuração de preços e IVA (por perfil)
        ttk.Label(
            left_frame,
            text=translate("1. Configuração de preços e IVA (por perfil).", self.language),
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        sec1_frame = ttk.Frame(left_frame)
        sec1_frame.pack(fill="x", pady=(0, 4))

        ttk.Label(sec1_frame, text=translate("Lucro estimado %:", self.language)).pack(side="left", padx=(0, 4))
        self._price_profit_var = tk.StringVar(value="")
        ttk.Entry(sec1_frame, textvariable=self._price_profit_var, width=8).pack(side="left", padx=(0, 12))

        ttk.Label(sec1_frame, text=translate("IVA %:", self.language)).pack(side="left", padx=(0, 4))
        self._price_iva_var = tk.StringVar(value="")
        ttk.Entry(sec1_frame, textvariable=self._price_iva_var, width=8).pack(side="left", padx=(0, 12))

        ttk.Button(
            sec1_frame,
            text=translate("Guardar", self.language),
            command=self._save_price_rates,
            width=12,
        ).pack(side="left")

        sec1_b_frame = ttk.Frame(left_frame)
        sec1_b_frame.pack(fill="x", pady=(0, 4))
        ttk.Label(sec1_b_frame, text=translate("Desconto %:", self.language)).pack(side="left", padx=(0, 4))
        self._price_discount_var = tk.StringVar(value="")
        ttk.Entry(sec1_b_frame, textvariable=self._price_discount_var, width=8).pack(side="left", padx=(0, 12))

        sec1_c_frame = ttk.Frame(left_frame)
        sec1_c_frame.pack(fill="x", pady=(0, 12))
        ttk.Label(sec1_c_frame, text=translate("Lucro obtido %:", self.language)).pack(side="left", padx=(0, 4))
        self._price_obtained_var = tk.StringVar(value="")
        obtained_entry = ttk.Entry(sec1_c_frame, textvariable=self._price_obtained_var, width=8, state="readonly")
        obtained_entry.pack(side="left", padx=(0, 12))

        # Trace para calcular lucro obtido automaticamente
        self._price_profit_var.trace_add("write", self._update_obtained_profit)
        self._price_discount_var.trace_add("write", self._update_obtained_profit)

        # 2. Selecionar o regime de IVA
        ttk.Label(
            left_frame,
            text=translate("2. Selecionar o regime de IVA", self.language),
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", pady=(8, 6))

        reg1_frame = ttk.Frame(left_frame)
        reg1_frame.pack(fill="x", pady=(0, 4))
        ttk.Label(reg1_frame, text=translate("a) Empresa com IVA:", self.language), width=22).pack(side="left", padx=(0, 4))
        self._regime1_active_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(reg1_frame, text=translate("Ativo", self.language), variable=self._regime1_active_var, command=self._toggle_regime1).pack(side="left", padx=(0, 8))
        ttk.Button(reg1_frame, text=translate("Guardar", self.language), command=self._save_regime1_ui, width=10).pack(side="left")

        reg2_frame = ttk.Frame(left_frame)
        reg2_frame.pack(fill="x", pady=(0, 12))
        ttk.Label(reg2_frame, text=translate("b) Isenta de IVA:", self.language), width=22).pack(side="left", padx=(0, 4))
        self._regime2_active_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(reg2_frame, text=translate("Ativo", self.language), variable=self._regime2_active_var, command=self._toggle_regime2).pack(side="left", padx=(0, 8))
        ttk.Button(reg2_frame, text=translate("Guardar", self.language), command=self._save_regime2_ui, width=10).pack(side="left")

        # 3. Selecionar a sequência de aplicação
        ttk.Label(
            left_frame,
            text=translate("3. Selecionar a sequência de aplicação:", self.language),
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", pady=(8, 6))

        seq1_frame = ttk.Frame(left_frame)
        seq1_frame.pack(fill="x", pady=(0, 4))
        ttk.Label(seq1_frame, text=translate("a) Preço » Lucro obtido » IVA", self.language), width=28).pack(side="left", padx=(0, 4))
        self._seq1_active_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(seq1_frame, text=translate("Ativo", self.language), variable=self._seq1_active_var, command=self._toggle_seq1).pack(side="left", padx=(0, 8))
        ttk.Button(seq1_frame, text=translate("Guardar", self.language), command=self._save_seq1_ui, width=10).pack(side="left")

        seq2_frame = ttk.Frame(left_frame)
        seq2_frame.pack(fill="x", pady=(0, 12))
        ttk.Label(seq2_frame, text=translate("b) Preço » IVA » Lucro obtido", self.language), width=28).pack(side="left", padx=(0, 4))
        self._seq2_active_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(seq2_frame, text=translate("Ativo", self.language), variable=self._seq2_active_var, command=self._toggle_seq2).pack(side="left", padx=(0, 8))
        ttk.Button(seq2_frame, text=translate("Guardar", self.language), command=self._save_seq2_ui, width=10).pack(side="left")

        # Textos informativos
        info_text = (
            "As configurações são guardadas por perfil e aplicadas apenas quando definidas.\n"
            "Valores vazios ou zero não são aplicados.\n"
            "Apenas um regime de Iva pode estar ativo.\n"
            "A linha 1 aplica primeiro o lucro e depois o Iva ao preço do fornecedor.\n"
            "A linha 2 aplica primeiro o Iva e depois o lucro ao preço do fornecedor."
        )
        ttk.Label(
            left_frame,
            text=translate(info_text, self.language),
            font=("Segoe UI", 8),
            foreground=GRAY_600,
            justify="left",
        ).pack(anchor="w", pady=(4, 0))

        # Direita: Preview de preços
        right_frame = ttk.Labelframe(
            main_container,
            text=translate("Verificação da aplicação das regras - Preço + Lucro Obtido + Iva ou Preço + Iva + Lucro Obtido", self.language),
            padding=6,
        )
        right_frame.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        right_frame.columnconfigure(0, weight=1)
        right_frame.rowconfigure(0, weight=1)

        self._lucro_preview_tree = ttk.Treeview(right_frame, show="headings", height=18)
        l_scroll_y = ttk.Scrollbar(right_frame, orient="vertical", command=self._lucro_preview_tree.yview)
        l_scroll_x = ttk.Scrollbar(right_frame, orient="horizontal", command=self._lucro_preview_tree.xview)
        self._lucro_preview_tree.configure(yscrollcommand=l_scroll_y.set, xscrollcommand=l_scroll_x.set)

        self._lucro_preview_tree.grid(row=0, column=0, sticky="nsew")
        l_scroll_y.grid(row=0, column=1, sticky="ns")
        l_scroll_x.grid(row=1, column=0, sticky="ew")

        self._refresh_lucro_tab()
        self._refresh_lucro_preview()

    def _update_obtained_profit(self, *args):
        try:
            p_str = self._price_profit_var.get().strip().replace(",", ".")
            d_str = self._price_discount_var.get().strip().replace(",", ".")
            p = float(p_str) if p_str else 0.0
            d = float(d_str) if d_str else 0.0
            obtained = max(0.0, p - d)
            self._price_obtained_var.set(f"{obtained:.2f}" if obtained > 0 else "0.00")
        except Exception:
            self._price_obtained_var.set("0.00")

    def _toggle_regime1(self):
        if self._regime1_active_var.get():
            self._regime2_active_var.set(False)

    def _toggle_regime2(self):
        if self._regime2_active_var.get():
            self._regime1_active_var.set(False)

    def _toggle_seq1(self):
        if self._seq1_active_var.get():
            self._seq2_active_var.set(False)

    def _toggle_seq2(self):
        if self._seq2_active_var.get():
            self._seq1_active_var.set(False)

    def _save_price_rates(self):
        try:
            profit_str = self._price_profit_var.get().strip().replace(",", ".")
            discount_str = self._price_discount_var.get().strip().replace(",", ".")
            iva_str = self._price_iva_var.get().strip().replace(",", ".")

            profit_pct = float(profit_str) if profit_str else 0.0
            discount_pct = float(discount_str) if discount_str else 0.0
            iva_pct = float(iva_str) if iva_str else 0.0

            formula = "Lucro, IVA, Portes" if self._seq1_active_var.get() else "IVA, Portes, Lucro"

            from core.field_mapping import get_active_profile, set_price_settings
            set_price_settings(
                profit_percentage=profit_pct,
                discount_percentage=discount_pct,
                iva_percentage=iva_pct,
                price_formula=formula,
                profile_name=get_active_profile(),
            )
            # Propagar atualização em tempo real para todos os previews do programa
            self._refresh_lucro_preview()
            if hasattr(self, "_cat_preview_tree"):
                self._refresh_cat_preview()
            filepath = getattr(self, "_last_loaded_filepath", None)
            if not filepath or not os.path.isfile(filepath):
                if hasattr(self, "path_var") and self.path_var.get() and os.path.isfile(self.path_var.get().strip()):
                    filepath = self.path_var.get().strip()
                elif hasattr(self, "fornecedor_var") and self.fornecedor_var.get() and os.path.isfile(self.fornecedor_var.get().strip()):
                    filepath = self.fornecedor_var.get().strip()
            if filepath and os.path.isfile(filepath):
                self._extract_categories_from_file(filepath)

            messagebox.showinfo(translate("Guardado", self.language), translate("Configurações de preço guardadas.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _save_regime1_ui(self):
        self._regime1_active_var.set(True)
        self._regime2_active_var.set(False)
        self._save_price_rates()

    def _save_regime2_ui(self):
        self._regime2_active_var.set(True)
        self._regime1_active_var.set(False)
        self._save_price_rates()

    def _save_seq1_ui(self):
        self._seq1_active_var.set(True)
        self._seq2_active_var.set(False)
        self._save_price_rates()

    def _save_seq2_ui(self):
        self._seq2_active_var.set(True)
        self._seq1_active_var.set(False)
        self._save_price_rates()

    def _refresh_lucro_tab(self):
        try:
            from core.field_mapping import get_active_profile, get_price_settings
            settings = get_price_settings(get_active_profile())
            if hasattr(self, "_price_profit_var"):
                self._price_profit_var.set(str(settings.get("profit_percentage", "")))
            if hasattr(self, "_price_discount_var"):
                self._price_discount_var.set(str(settings.get("discount_percentage", "")))
            if hasattr(self, "_price_iva_var"):
                self._price_iva_var.set(str(settings.get("iva_percentage", "")))
            formula = settings.get("price_formula", "Lucro, IVA, Portes")
            if hasattr(self, "_seq1_active_var"):
                self._seq1_active_var.set(formula == "Lucro, IVA, Portes")
            if hasattr(self, "_seq2_active_var"):
                self._seq2_active_var.set(formula == "IVA, Portes, Lucro")
            self._update_obtained_profit()
        except Exception:
            pass

    def _refresh_lucro_preview(self):
        """Atualiza o preview de preços na aba Lucro e Taxas."""
        if not hasattr(self, "_lucro_preview_tree"):
            return
        for item in self._lucro_preview_tree.get_children():
            self._lucro_preview_tree.delete(item)

        filepath = getattr(self, "_last_loaded_filepath", None)
        if not filepath or not os.path.isfile(filepath):
            if hasattr(self, "path_var") and self.path_var.get() and os.path.isfile(self.path_var.get().strip()):
                filepath = self.path_var.get().strip()
            elif hasattr(self, "fornecedor_var") and self.fornecedor_var.get() and os.path.isfile(self.fornecedor_var.get().strip()):
                filepath = self.fornecedor_var.get().strip()

        rows = []
        if filepath and os.path.isfile(filepath):
            try:
                _, rows = _read_csv_any_delimiter(filepath)
            except Exception:
                pass

        if not rows:
            ex_dir = Path(__file__).parent.parent / "csv_examples"
            if ex_dir.exists():
                csvs = list(ex_dir.glob("*.csv"))
                if csvs:
                    try:
                        _, rows = _read_csv_any_delimiter(str(csvs[0]))
                    except Exception:
                        pass

        if rows:
            mapping = load_field_mapping()
            cols = ["Name", "Cost per item", "Price"]
            self._lucro_preview_tree["columns"] = cols
            self._lucro_preview_tree["show"] = "headings"
            for col in cols:
                self._lucro_preview_tree.heading(col, text=translate(col, self.language))
                self._lucro_preview_tree.column(col, width=150, anchor="w")

            for row in rows[:30]:
                try:
                    conv = convert_row(row, mapping)
                    vals = [str(conv.get(c, "")) for c in cols]
                    self._lucro_preview_tree.insert("", "end", values=vals)
                except Exception:
                    pass

    def _build_tab_fornecedores(self):
        """Constrói a aba 'Fornecedores' para gerir e listar perfis."""
        frm = ttk.Frame(self.tab_fornecedores, padding=12)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Gestão de Fornecedores (Perfis)", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(0, 8))
        ttk.Label(
            frm,
            text=(
                "Aqui pode criar novos fornecedores, remover fornecedores antigos ou selecionar qual o fornecedor "
                "ativo no momento. O fornecedor ativo é propagado automaticamente para todas as abas do programa "
                "(Novo Ficheiro, Atualizar Loja, Lucro e Taxas, Prefixo SKU, Categorias e Destaques e Marcas)."
            ),
            font=("Segoe UI", 9),
            foreground=GRAY_600,
            justify="left",
            wraplength=700,
        ).pack(anchor="w", pady=(0, 12))

        # Adicionar novo fornecedor
        add_row = ttk.Frame(frm)
        add_row.pack(fill="x", pady=(0, 12))
        ttk.Label(add_row, text="Novo Fornecedor:").pack(side="left", padx=(0, 6))
        self._new_forn_var = tk.StringVar()
        ttk.Entry(add_row, textvariable=self._new_forn_var, width=28).pack(side="left", padx=(0, 8))
        ttk.Button(add_row, text="Adicionar Fornecedor", command=self._tab_add_profile, width=18).pack(side="left")

        ttk.Label(frm, text="Fornecedores existentes (duplo clique ou botão para definir como ativo):", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))

        list_frame = ttk.Frame(frm)
        list_frame.pack(fill="both", expand=True, pady=(0, 10))

        self._forn_listbox = tk.Listbox(list_frame, height=10, relief="sunken", bg=GRAY_100, font=("Segoe UI", 10), selectmode="single")
        forn_scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self._forn_listbox.yview)
        self._forn_listbox.configure(yscrollcommand=forn_scroll.set)
        self._forn_listbox.pack(side="left", fill="both", expand=True)
        forn_scroll.pack(side="right", fill="y")
        self._forn_listbox.bind("<Double-Button-1>", lambda e: self._tab_set_active_selected_profile())
        self._refresh_forn_list()

        btn_row = ttk.Frame(frm)
        btn_row.pack(fill="x")
        ttk.Button(btn_row, text="Definir como Ativo", command=self._tab_set_active_selected_profile, width=18).pack(side="left", padx=(0, 8))
        ttk.Button(btn_row, text="Eliminar Fornecedor", command=self._tab_delete_selected_profile, width=18).pack(side="left")

    def _set_active_profile_global(self, name: str):
        """Propaga a alteração do fornecedor ativo para todos os componentes do programa."""
        name = name.strip()
        if not name:
            return
        try:
            set_active_profile(name)
            self._active_fornecedor_var.set(name)

            # Atualizar seletor na aba Novo Ficheiro
            if hasattr(self, "profile_var"):
                self.profile_var.set(name)

            # Atualizar seletor na aba Categorias
            if hasattr(self, "_cat_fornecedor_var"):
                self._cat_fornecedor_var.set(name)
                self._refresh_cat_pai_combo()
                if hasattr(self, "_refresh_adv_rules_list"):
                    self._refresh_adv_rules_list()

            # Atualizar seletor na aba Destaques e Marcas
            if hasattr(self, "_hb_fornecedor_var"):
                self._hb_fornecedor_var.set(name)
                self._refresh_hb_pai_combo()
                if hasattr(self, "_refresh_hb_adv_rules_list"):
                    self._refresh_hb_adv_rules_list()

            # Atualizar seletor na aba Prefixo SKU e carregar o respetivo prefixo
            if hasattr(self, "_sku_fornecedor_var"):
                self._sku_fornecedor_var.set(name)
                if hasattr(self, "_sku_prefix_var"):
                    self._sku_prefix_var.set(get_sku_prefix(name))

            # Atualizar lista na aba Fornecedores
            if hasattr(self, "_forn_listbox"):
                self._refresh_forn_list()

            # Atualizar configurações de preço para o novo perfil
            try:
                price_settings = get_price_settings(name)
                if hasattr(self, '_price_profit_var'):
                    self._price_profit_var.set(str(price_settings.get("profit_percentage", 40.0)))
                if hasattr(self, '_price_iva_var'):
                    self._price_iva_var.set(str(price_settings.get("iva_percentage", 0.0)))
                if hasattr(self, '_price_shipping_var'):
                    self._price_shipping_var.set(str(price_settings.get("shipping_cost", 0.0)))
                if hasattr(self, '_price_formula_var'):
                    self._price_formula_var.set(price_settings.get("price_formula", "margin"))
            except Exception:
                pass
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro ao propagar fornecedor:', self.language)} {e}", parent=self)

    def _refresh_forn_list(self):
        """Atualiza a lista de fornecedores na aba Fornecedores."""
        try:
            if hasattr(self, "_forn_listbox"):
                self._forn_listbox.delete(0, tk.END)
                profiles = list_profiles()
                active = get_active_profile()
                for p in profiles:
                    display_text = f"{p} (Ativo)" if p == active else p
                    self._forn_listbox.insert(tk.END, display_text)
        except Exception:
            pass

    def _tab_add_profile(self):
        name = self._new_forn_var.get().strip()
        if not name:
            messagebox.showwarning(translate("Atenção", self.language), translate("Insira o nome do novo fornecedor.", self.language), parent=self)
            return
        try:
            if save_profile(name, {}):
                self._new_forn_var.set("")
                self._set_active_profile_global(name)
                self._refresh_profile_combo()
                self._refresh_cat_fornecedor_combo()
                self._refresh_hb_fornecedor_combo()
                self._refresh_sku_fornecedor_combo()
                messagebox.showinfo(translate("Sucesso", self.language), f"{translate('Fornecedor', self.language)} '{name}' {translate('criado e selecionado com sucesso.', self.language)}", parent=self)
            else:
                messagebox.showerror(translate("Erro", self.language), translate("Não foi possível criar o fornecedor.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro ao criar fornecedor:', self.language)} {e}", parent=self)

    def _tab_set_active_selected_profile(self):
        sel = self._forn_listbox.curselection()
        if not sel:
            messagebox.showwarning(translate("Atenção", self.language), translate("Selecione um fornecedor na lista.", self.language), parent=self)
            return
        profiles = list_profiles()
        idx = sel[0]
        if idx < len(profiles):
            name = profiles[idx]
            self._set_active_profile_global(name)
            self._refresh_profile_combo()
            self._refresh_cat_fornecedor_combo()
            self._refresh_hb_fornecedor_combo()
            self._refresh_sku_fornecedor_combo()
            messagebox.showinfo(translate("Ativo", self.language), f"{translate('Fornecedor', self.language)} '{name}' {translate('definido como ativo.', self.language)}", parent=self)

    def _tab_delete_selected_profile(self):
        sel = self._forn_listbox.curselection()
        if not sel:
            messagebox.showwarning(translate("Atenção", self.language), translate("Selecione um fornecedor na lista para eliminar.", self.language), parent=self)
            return
        profiles = list_profiles()
        idx = sel[0]
        if idx < len(profiles):
            name = profiles[idx]
            if len(profiles) <= 1:
                messagebox.showwarning(translate("Atenção", self.language), translate("Não pode eliminar o último fornecedor restante.", self.language), parent=self)
                return
            if messagebox.askyesno(translate("Eliminar", self.language), f"{translate('Tem certeza que deseja eliminar o fornecedor', self.language)} '{name}'?", parent=self):
                if delete_profile(name):
                    new_active = get_active_profile()
                    self._set_active_profile_global(new_active)
                    self._refresh_profile_combo()
                    self._refresh_cat_fornecedor_combo()
                    self._refresh_hb_fornecedor_combo()
                    self._refresh_sku_fornecedor_combo()
                    messagebox.showinfo(translate("Eliminado", self.language), f"{translate('Fornecedor', self.language)} '{name}' {translate('eliminado com sucesso.', self.language)}", parent=self)
                else:
                    messagebox.showerror(translate("Erro", self.language), translate("Não foi possível eliminar o fornecedor.", self.language), parent=self)

    def _build_dynamic_list(self, parent, label, values, add_command, remove_command):
        """Constrói uma lista dinâmica com campo de entrada, botão Adicionar e botão Remover."""
        frame = ttk.LabelFrame(parent, text=label, padding=6)
        frame.pack(fill="both", expand=True)

        entry_var = tk.StringVar()

        entry_row = ttk.Frame(frame)
        entry_row.pack(fill="x", pady=(0, 4))
        entry = ttk.Entry(entry_row, textvariable=entry_var)
        entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(entry_row, text=translate("Adicionar", self.language), command=add_command, width=10).pack(side="left")

        list_frame = ttk.Frame(frame)
        list_frame.pack(fill="both", expand=True)
        listbox = tk.Listbox(
            list_frame, height=6, relief="sunken", bg=GRAY_100,
            font=("Consolas", 9), selectmode="single", exportselection=False,
        )
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=listbox.yview)
        listbox.configure(yscrollcommand=scroll.set)
        listbox.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        for value in values:
            if value.strip():
                listbox.insert(tk.END, value)

        btn_row = ttk.Frame(frame)
        btn_row.pack(fill="x", pady=(4, 0))
        ttk.Button(btn_row, text=translate("Remover", self.language), command=lambda: remove_command(listbox), width=10).pack(side="left")

        frame._entry_var = entry_var
        frame._listbox = listbox
        return frame

    def _get_listbox_values(self, frame):
        """Devolve os valores de uma lista dinâmica."""
        if not hasattr(frame, "_listbox"):
            return []
        listbox = frame._listbox
        return [listbox.get(i).strip() for i in range(listbox.size()) if listbox.get(i).strip()]

    def _add_cat_new_item(self):
        """Adiciona um item à lista dinâmica de categorias pai."""
        if not hasattr(self, "_cat_new_listbox"):
            return
        value = self._cat_new_listbox._entry_var.get().strip()
        if not value:
            return
        self._cat_new_listbox._listbox.insert(tk.END, value)
        self._cat_new_listbox._entry_var.set("")
        self._save_category_settings()
        self._refresh_cat_pai_combo()
        self._refresh_subcat_parent_combo()
        self._refresh_cat_adv_combos()
        self._refresh_massive_parent_combo()

    def _remove_cat_new_item(self, listbox):
        """Remove o item selecionado da lista dinâmica de categorias pai."""
        selection = listbox.curselection()
        if selection:
            listbox.delete(selection[0])
            self._save_category_settings()

    def _add_massive_parent_item(self):
        """Adiciona um item à lista dinâmica de categorias pai massivas."""
        if not hasattr(self, "_massive_parent_listbox"):
            return
        value = self._massive_parent_listbox._entry_var.get().strip()
        if not value:
            return
        self._massive_parent_listbox._listbox.insert(tk.END, value)
        self._massive_parent_listbox._entry_var.set("")
        self._save_massive_parents()

    def _remove_massive_parent_item(self, listbox):
        """Remove o item selecionado da lista dinâmica de categorias pai massivas."""
        selection = listbox.curselection()
        if selection:
            listbox.delete(selection[0])
            self._save_massive_parents()

    def _refresh_subcat_parent_combo(self):
        settings = get_category_settings()
        parents = [c.strip() for c in settings.get("new_categories", []) if c.strip()]
        if hasattr(self, "_subcat_parent_combo"):
            self._subcat_parent_combo["values"] = parents
            if parents and not self._subcat_parent_var.get():
                self._subcat_parent_var.set(parents[0])

    def _refresh_subcat_listbox(self):
        if not hasattr(self, "_subcat_listbox"):
            return
        self._subcat_listbox.delete(0, tk.END)
        subcats = get_sub_categories()
        for sc in subcats:
            if isinstance(sc, dict):
                p = sc.get("parent", "").strip()
                s = sc.get("subcat", "").strip()
                if p and s:
                    self._subcat_listbox.insert(tk.END, f"{p} > {s}")
            elif isinstance(sc, str) and sc.strip():
                self._subcat_listbox.insert(tk.END, sc.strip())
        self._refresh_subcat_parent_combo()
        self._refresh_cat_pai_combo()

    def _add_subcat_item(self):
        parent = self._subcat_parent_var.get().strip()
        subcat = self._subcat_entry_var.get().strip()
        if not parent or not subcat:
            messagebox.showwarning(translate("Atenção", self.language), translate("Selecione a Categoria Pai e insira a Subcategoria pai.", self.language), parent=self)
            return
        subcats = get_sub_categories()
        entry = {"parent": parent, "subcat": subcat}
        if entry not in subcats and f"{parent} > {subcat}" not in subcats:
            subcats.append(entry)
            set_sub_categories(subcats)
            self._subcat_entry_var.set("")
            self._refresh_subcat_listbox()
            self._save_category_settings()

    def _add_subcat_parent_item(self):
        self._add_cat_new_item()
        self._refresh_subcat_parent_combo()

    def _remove_subcat_item(self):
        if not hasattr(self, "_subcat_listbox"):
            return
        sel = self._subcat_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        subcats = get_sub_categories()
        if 0 <= idx < len(subcats):
            subcats.pop(idx)
            set_sub_categories(subcats)
            self._refresh_subcat_listbox()
            self._save_category_settings()

    def _build_tab_caturas_individuais(self):
        """Constrói a aba 'CATEGORIAS i' (individuais) com mapeamento de categorias e subcategorias pai."""
        frm = ttk.Frame(self.tab_categorias_individuais, padding=6)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Mapeamento", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 6))

        # Top container with two columns (Left: Criar as Categorias Pai, Right: Criar Categorias Pai com Subcategoria)
        top_container = ttk.Frame(frm)
        top_container.pack(fill="x", pady=(0, 6))
        top_container.columnconfigure(0, weight=1)
        top_container.columnconfigure(1, weight=1)

        # Coluna Esquerda: Criar as Categorias Pai
        left_panel = ttk.Frame(top_container)
        left_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 4))

        tk.Label(left_panel, text="Criar as Categorias Pai", font=("Segoe UI", 10, "bold"), fg=GRAY_800, bg=BG_WINDOW).pack(anchor="w", pady=(0, 2))

        header_row = ttk.Frame(left_panel)
        header_row.pack(fill="x", pady=(0, 4))
        ttk.Label(header_row, text="Crie categorias pai para agrupar as categorias do fornecedor", font=("Segoe UI", 9), foreground=GRAY_600).pack(side="left")
        ttk.Label(header_row, text="  Fornecedor:", font=("Segoe UI", 9)).pack(side="left", padx=(10, 4))
        self._cat_fornecedor_var = tk.StringVar(value=get_active_profile())
        self._cat_fornecedor_combo = ttk.Combobox(header_row, textvariable=self._cat_fornecedor_var, state="readonly", width=18)
        self._cat_fornecedor_combo.pack(side="left")
        self._cat_fornecedor_combo.bind("<<ComboboxSelected>>", self._on_cat_fornecedor_change)
        self._refresh_cat_fornecedor_combo()

        self._cat_new_listbox = self._build_dynamic_list(
            parent=left_panel,
            label="Categoria Pai",
            values=get_category_settings().get("new_categories", []),
            add_command=self._add_cat_new_item,
            remove_command=self._remove_cat_new_item,
        )
        self._cat_new_entry_var = self._cat_new_listbox._entry_var

        # Coluna Direita: Criar Categorias Pai com Subcategoria
        right_panel = ttk.Frame(top_container)
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(4, 0))

        tk.Label(right_panel, text="Criar Categorias Pai com Subcategoria", font=("Segoe UI", 10, "bold"), fg=GRAY_800, bg=BG_WINDOW).pack(anchor="w", pady=(0, 2))
        ttk.Label(right_panel, text="Crie subcategorias para a categoria pai que está visível", font=("Segoe UI", 9), foreground=GRAY_600).pack(anchor="w", pady=(0, 4))

        subcat_inputs = ttk.Frame(right_panel)
        subcat_inputs.pack(fill="x", pady=(0, 4))

        subcat_row1 = ttk.Frame(subcat_inputs)
        subcat_row1.pack(fill="x", pady=2)
        ttk.Label(subcat_row1, text="Categoria Pai:", width=14).pack(side="left", padx=(0, 4))
        self._subcat_parent_var = tk.StringVar()
        self._subcat_parent_combo = ttk.Combobox(subcat_row1, textvariable=self._subcat_parent_var, state="readonly", width=22)
        self._subcat_parent_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(subcat_row1, text="Adicionar", command=self._add_subcat_parent_item, width=10).pack(side="left")

        subcat_row2 = ttk.Frame(subcat_inputs)
        subcat_row2.pack(fill="x", pady=2)
        ttk.Label(subcat_row2, text="Subcategoria pai:", width=14).pack(side="left", padx=(0, 4))
        self._subcat_entry_var = tk.StringVar()
        self._subcat_entry = ttk.Entry(subcat_row2, textvariable=self._subcat_entry_var, width=24)
        self._subcat_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(subcat_row2, text="Adicionar", command=self._add_subcat_item, width=10).pack(side="left")

        subcat_list_frame = ttk.Frame(right_panel)
        subcat_list_frame.pack(fill="both", expand=True, pady=(2, 4))
        self._subcat_listbox = tk.Listbox(
            subcat_list_frame, height=5, relief="sunken", bg=GRAY_100,
            font=("Consolas", 9), selectmode="single", exportselection=False,
        )
        subcat_scroll = ttk.Scrollbar(subcat_list_frame, orient="vertical", command=self._subcat_listbox.yview)
        self._subcat_listbox.configure(yscrollcommand=subcat_scroll.set)
        self._subcat_listbox.pack(side="left", fill="both", expand=True)
        subcat_scroll.pack(side="right", fill="y")
        self._refresh_subcat_listbox()

        subcat_btn_row = ttk.Frame(right_panel)
        subcat_btn_row.pack(fill="x", pady=(2, 0))
        ttk.Button(subcat_btn_row, text="Remover", command=self._remove_subcat_item, width=10).pack(side="left")

        # Botão Guardar e Aviso a vermelho
        save_warn_row = ttk.Frame(frm)
        save_warn_row.pack(fill="x", pady=(6, 4))
        ttk.Button(save_warn_row, text="Guardar todas as configurações de categorias", command=self._save_category_settings, width=42).pack(side="left", padx=(0, 16))
        tk.Label(
            save_warn_row,
            text="ATENÇÃO: Ao criar categoria pai com subcategoria só aceita até ao 4º nível.",
            font=("Segoe UI", 9, "bold"),
            fg="#D32F2F",
            bg=BG_WINDOW,
        ).pack(side="left", fill="x")

        # Manter hierarquia original está sempre activo
        self._cat_use_parent_var = tk.BooleanVar(value=True)

        # ---- Quatro Mapeamentos (Alinhados na Horizontal: Mapeamento 1, Mapeamento 2, Mapeamento 3, Mapeamento 4) ----
        ttk.Separator(frm, orient="horizontal").pack(fill="x", pady=(10, 6))

        map_container = ttk.Frame(frm)
        map_container.pack(fill="x", pady=(0, 6))
        map_container.columnconfigure(0, weight=1)
        map_container.columnconfigure(1, weight=1)
        map_container.columnconfigure(2, weight=1)
        map_container.columnconfigure(3, weight=1)

        # Mapeamento 1
        m1_frame = ttk.Labelframe(map_container, padding=6)
        m1_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 3))
        tk.Label(m1_frame, text=translate("Mapeamento 1: Uma categoria única vai para a categoria pai.", self.language), font=("Segoe UI", 9, "bold"), fg=GRAY_800, bg=BG_WINDOW).pack(anchor="w", pady=(0, 2))

        ttk.Label(
            m1_frame,
            text=translate("Junta a categoria e todas as subcategorias e sub-subcategorias.", self.language),
            font=("Segoe UI", 8),
            foreground=GRAY_600
        ).pack(anchor="w", pady=(0, 4))

        m1_controls = ttk.Frame(m1_frame)
        m1_controls.pack(fill="x", pady=2)
        ttk.Label(m1_controls, text="Cat.:").pack(side="left", padx=(0, 2))
        self._adv_cat_m1_var = tk.StringVar()
        self._adv_cat_m1_combo = ttk.Combobox(m1_controls, textvariable=self._adv_cat_m1_var, width=28)
        self._adv_cat_m1_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self._adv_cat_combo = self._adv_cat_m1_combo

        ttk.Label(m1_controls, text="Pai:").pack(side="left", padx=(2, 2))
        self._cat_pai_m1_var = tk.StringVar()
        self._cat_pai_m1_combo = ttk.Combobox(m1_controls, textvariable=self._cat_pai_m1_var, state="readonly", width=18)
        self._cat_pai_m1_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self._cat_pai_combo = self._cat_pai_m1_combo

        ttk.Button(m1_frame, text=translate("Adicionar", self.language), command=self._add_map1_rule, width=12).pack(anchor="e", pady=(4, 0))

        # Mapeamento 2
        m2_frame = ttk.Labelframe(map_container, padding=6)
        m2_frame.grid(row=0, column=1, sticky="nsew", padx=(3, 3))
        tk.Label(m2_frame, text=translate("Mapeamento 2: Todas as subcategorias são agrupadas numa categoria pai.", self.language), font=("Segoe UI", 9, "bold"), fg=GRAY_800, bg=BG_WINDOW).pack(anchor="w", pady=(0, 2))

        ttk.Label(
            m2_frame,
            text=translate("Junta todas as subcategorias diretamente numa categoria pai sem a categoria.", self.language),
            font=("Segoe UI", 8),
            foreground=GRAY_600
        ).pack(anchor="w", pady=(0, 4))

        m2_controls = ttk.Frame(m2_frame)
        m2_controls.pack(fill="x", pady=2)
        ttk.Label(m2_controls, text="Cat.:").pack(side="left", padx=(0, 2))
        self._adv_cat_m2_var = tk.StringVar()
        self._adv_cat_m2_combo = ttk.Combobox(m2_controls, textvariable=self._adv_cat_m2_var, width=28)
        self._adv_cat_m2_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))

        ttk.Label(m2_controls, text="Pai:").pack(side="left", padx=(2, 2))
        self._cat_pai_m2_var = tk.StringVar()
        self._cat_pai_m2_combo = ttk.Combobox(m2_controls, textvariable=self._cat_pai_m2_var, state="readonly", width=18)
        self._cat_pai_m2_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))

        ttk.Button(m2_frame, text=translate("Adicionar", self.language), command=self._add_map2_rule, width=12).pack(anchor="e", pady=(4, 0))

        # Mapeamento 3
        m3_frame = ttk.Labelframe(map_container, padding=6)
        m3_frame.grid(row=0, column=2, sticky="nsew", padx=(3, 3))
        tk.Label(m3_frame, text=translate("Mapeamento 3: Uma subcategoria única vai para a categoria pai.", self.language), font=("Segoe UI", 9, "bold"), fg=GRAY_800, bg=BG_WINDOW).pack(anchor="w", pady=(0, 2))

        ttk.Label(
            m3_frame,
            text=translate("Uma só linha da subcategoria escolhida vai para a categoria pai.", self.language),
            font=("Segoe UI", 8),
            foreground=GRAY_600
        ).pack(anchor="w", pady=(0, 4))

        m3_controls = ttk.Frame(m3_frame)
        m3_controls.pack(fill="x", pady=2)
        ttk.Label(m3_controls, text="subcat.:").pack(side="left", padx=(0, 2))
        self._adv_subcat_m3_var = tk.StringVar()
        self._adv_subcat_m3_combo = ttk.Combobox(m3_controls, textvariable=self._adv_subcat_m3_var, width=28)
        self._adv_subcat_m3_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))

        ttk.Label(m3_controls, text="Pai:").pack(side="left", padx=(2, 2))
        self._cat_pai_m3_var = tk.StringVar()
        self._cat_pai_m3_combo = ttk.Combobox(m3_controls, textvariable=self._cat_pai_m3_var, state="readonly", width=18)
        self._cat_pai_m3_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))

        ttk.Button(m3_frame, text=translate("Adicionar", self.language), command=self._add_map3_rule, width=12).pack(anchor="e", pady=(4, 0))

        # Mapeamento 4
        m4_frame = ttk.Labelframe(map_container, padding=6)
        m4_frame.grid(row=0, column=3, sticky="nsew", padx=(3, 0))
        tk.Label(m4_frame, text=translate("Mapeamento 4: Uma sub-subcategoria única vai para a subcategoria pai.", self.language), font=("Segoe UI", 9, "bold"), fg=GRAY_800, bg=BG_WINDOW).pack(anchor="w", pady=(0, 2))

        ttk.Label(
            m4_frame,
            text=translate("Todas as subcategorias da subcategoria são agrupadas na subcategoria pai.", self.language),
            font=("Segoe UI", 8),
            foreground=GRAY_600
        ).pack(anchor="w", pady=(0, 4))

        m4_controls = ttk.Frame(m4_frame)
        m4_controls.pack(fill="x", pady=2)
        ttk.Label(m4_controls, text="subcat.:").pack(side="left", padx=(0, 2))
        self._adv_subcat_m4_var = tk.StringVar()
        self._adv_subcat_m4_combo = ttk.Combobox(m4_controls, textvariable=self._adv_subcat_m4_var, width=28)
        self._adv_subcat_m4_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))

        ttk.Label(m4_controls, text="Pai:").pack(side="left", padx=(2, 2))
        self._cat_pai_m4_var = tk.StringVar()
        self._cat_pai_m4_combo = ttk.Combobox(m4_controls, textvariable=self._cat_pai_m4_var, state="readonly", width=18)
        self._cat_pai_m4_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))

        ttk.Button(m4_frame, text=translate("Adicionar", self.language), command=self._add_map4_rule, width=12).pack(anchor="e", pady=(4, 0))

        self._refresh_cat_pai_combo()

        # ---- Controlo de Regras e Pré-visualização ----
        ctrl_row = ttk.Frame(frm)
        ctrl_row.pack(fill="x", pady=(6, 4))
        ttk.Label(ctrl_row, text=translate("Selecione uma regra para a remover ou apague tudo.", self.language), font=("Segoe UI", 9), foreground=GRAY_600).pack(side="left")

        btn_r_frame = ttk.Frame(ctrl_row)
        btn_r_frame.pack(side="right")
        ttk.Button(btn_r_frame, text=translate("Remover Regra", self.language), command=self._remove_advanced_keyword_rule, width=14).pack(side="left", padx=(0, 4))
        ttk.Button(btn_r_frame, text=translate("Apagar Tudo", self.language), command=self._remove_all_advanced_keyword_rules, width=14).pack(side="left")

        # Container lado a lado: Lista de Regras + Preview
        rules_preview_container = ttk.Frame(frm)
        rules_preview_container.pack(fill="both", expand=True, pady=(2, 4))
        rules_preview_container.columnconfigure(0, weight=2)
        rules_preview_container.columnconfigure(1, weight=2)
        rules_preview_container.rowconfigure(0, weight=1)

        # Esquerda: Lista de Regras
        list_frame = ttk.Labelframe(rules_preview_container, text=translate("Regras configuradas", self.language), padding=4)
        list_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        list_frame.rowconfigure(0, weight=1)
        list_frame.columnconfigure(0, weight=1)

        adv_scroll = ttk.Scrollbar(list_frame, orient="vertical")
        adv_scroll_x = ttk.Scrollbar(list_frame, orient="horizontal")

        self._adv_rules_listbox = tk.Listbox(
            list_frame,
            height=10,
            relief="sunken",
            bg=GRAY_100,
            font=("Consolas", 9),
            selectmode="single",
            yscrollcommand=adv_scroll.set,
            xscrollcommand=adv_scroll_x.set
        )
        adv_scroll.config(command=self._adv_rules_listbox.yview)
        adv_scroll_x.config(command=self._adv_rules_listbox.xview)

        self._adv_rules_listbox.grid(row=0, column=0, sticky="nsew")
        adv_scroll.grid(row=0, column=1, sticky="ns")
        adv_scroll_x.grid(row=1, column=0, sticky="ew")

        self._adv_rules_listbox.bind("<Double-Button-1>", lambda e: self._remove_advanced_keyword_rule())
        self._refresh_adv_rules_list()

        # Direita: Pré-visualização com regras aplicadas
        preview_frame = ttk.Labelframe(rules_preview_container, text=translate("Pré-visualização do ficheiro convertido: NÃO É JÁ O FICHEIRO CONVERTIDO", self.language), padding=4)
        preview_frame.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        preview_frame.columnconfigure(0, weight=1)
        preview_frame.rowconfigure(0, weight=1)

        self._cat_preview_tree = ttk.Treeview(preview_frame, show="headings", height=8)
        c_scroll_y = ttk.Scrollbar(preview_frame, orient="vertical", command=self._cat_preview_tree.yview)
        c_scroll_x = ttk.Scrollbar(preview_frame, orient="horizontal", command=self._cat_preview_tree.xview)
        self._cat_preview_tree.configure(yscrollcommand=c_scroll_y.set, xscrollcommand=c_scroll_x.set)

        self._cat_preview_tree.grid(row=0, column=0, sticky="nsew")
        c_scroll_y.grid(row=0, column=1, sticky="ns")
        c_scroll_x.grid(row=1, column=0, sticky="ew")

        conv_cols = ["Name", "Categories"]
        self._cat_preview_tree["columns"] = conv_cols
        for col in conv_cols:
            self._cat_preview_tree.heading(col, text=col)
            width = 220 if col == "Name" else 300
            self._cat_preview_tree.column(col, width=width, anchor="w")

        self._refresh_cat_preview()

        # Listagem em duas colunas: Categorias Únicas e Categorias e Subcategorias
        lists_container = ttk.Frame(frm)
        lists_container.pack(fill="both", expand=True, pady=(2, 0))
        lists_container.columnconfigure(0, weight=1)
        lists_container.columnconfigure(1, weight=1)
        lists_container.rowconfigure(0, weight=1)

        # Coluna 1: Categorias Únicas
        col1_frame = ttk.Frame(lists_container)
        col1_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        self._cat_unique_title_var = tk.StringVar(value=translate("CATEGORIAS ÚNICAS SEM MAPEAMENTO", self.language) + " (0)")
        ttk.Label(col1_frame, textvariable=self._cat_unique_title_var, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))

        c1_box = ttk.Frame(col1_frame)
        c1_box.pack(fill="both", expand=True)
        self._cat_unique_text = tk.Text(c1_box, height=5, relief="sunken", bg=GRAY_100, font=("Consolas", 8), wrap="none")
        c1_scroll = ttk.Scrollbar(c1_box, orient="vertical", command=self._cat_unique_text.yview)
        self._cat_unique_text.configure(yscrollcommand=c1_scroll.set)
        self._cat_unique_text.pack(side="left", fill="both", expand=True)
        c1_scroll.pack(side="right", fill="y")
        self._cat_unique_text.config(state="disabled")

        # Coluna 2: Categorias e Subcategorias
        col2_frame = ttk.Frame(lists_container)
        col2_frame.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        self._cat_subcat_title_var = tk.StringVar(value="CATEGORIAS ÚNICAS COM SUBCATEGORIAS (0)")
        ttk.Label(col2_frame, textvariable=self._cat_subcat_title_var, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))

        c2_box = ttk.Frame(col2_frame)
        c2_box.pack(fill="both", expand=True)
        self._cat_subcat_text = tk.Text(c2_box, height=12, relief="sunken", bg=GRAY_100, font=("Consolas", 8), wrap="none")
        c2_scroll = ttk.Scrollbar(c2_box, orient="vertical", command=self._cat_subcat_text.yview)
        self._cat_subcat_text.configure(yscrollcommand=c2_scroll.set)
        self._cat_subcat_text.pack(side="left", fill="both", expand=True)
        c2_scroll.pack(side="right", fill="y")
        self._cat_subcat_text.config(state="disabled")

        search_row = ttk.Frame(frm)
        search_row.pack(fill="x", pady=(6, 4))
        ttk.Label(search_row, text="🔍 Pesquisar:").pack(side="left", padx=(0, 4))
        self._cat_search_var = tk.StringVar()
        self._cat_search_var.trace_add("write", lambda *args: self._filter_categories())
        ttk.Entry(search_row, textvariable=self._cat_search_var, width=28).pack(side="left", padx=(0, 8))
        ttk.Button(search_row, text="🔄 Recarregar", command=self._reload_categories, width=14).pack(side="left")

    def _build_tab_categorias_massivas(self):
        """Constrói a aba 'CATEGORIAS M' para agrupamento massivo (idêntico à versão v0.4.3)."""
        frm = ttk.Frame(self.tab_caturas_massivas, padding=12)
        frm.pack(fill="both", expand=True)

        ttk.Label(
            frm,
            text=translate("Adicionar Lista de Categorias Únicas", self.language),
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        instructions = (
            "1. Na IA ou no ChatGPT cole a lista de categorias únicas e identifique as que deseja agrupar em cada categoria pai.\n"
            "2. Insira as listas obtidas na vertical ou separadas por vírgulas, selecione a categoria pai e clique ADICIONAR LISTA."
        )
        ttk.Label(
            frm,
            text=translate(instructions, self.language),
            font=("Segoe UI", 9), foreground=GRAY_600, justify="left",
        ).pack(anchor="w", pady=(0, 8))

        ttk.Label(frm, text=translate("LISTA:", self.language), font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))

        # Caixa de texto para a lista
        text_frame = ttk.Frame(frm)
        text_frame.pack(fill="both", expand=True, pady=(0, 8))
        self._massive_input_text = tk.Text(text_frame, height=6, wrap="word", font=("Consolas", 9), relief="sunken", bg=GRAY_100)
        scroll_text = ttk.Scrollbar(text_frame, orient="vertical", command=self._massive_input_text.yview)
        self._massive_input_text.configure(yscrollcommand=scroll_text.set)
        self._massive_input_text.pack(side="left", fill="both", expand=True)
        scroll_text.pack(side="right", fill="y")

        # Categoria Pai e Botão Adicionar Lista
        parent_row = ttk.Frame(frm)
        parent_row.pack(fill="x", pady=(0, 10))

        ttk.Label(parent_row, text=translate("Categoria Pai:", self.language), font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 8))
        self._massive_parent_var = tk.StringVar()
        self._massive_cat_pai_var = self._massive_parent_var
        self._massive_parent_combo = ttk.Combobox(
            parent_row, textvariable=self._massive_parent_var, state="readonly", width=40
        )
        self._massive_cat_pai_combo = self._massive_parent_combo
        self._massive_parent_combo.pack(side="left", padx=(0, 16))

        ttk.Button(
            parent_row, text=translate("ADICIONAR LISTA", self.language),
            command=self._add_massive_list_rules, width=18
        ).pack(side="left")

        # Botões de ação
        btn_row = ttk.Frame(frm)
        btn_row.pack(fill="x", pady=(0, 12))

        ttk.Button(
            btn_row, text=translate("Apagar Selecionados", self.language),
            command=self._remove_massive_selected, width=18
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            btn_row, text=translate("Apagar Tudo", self.language),
            command=self._remove_massive_all, width=16
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            btn_row, text=translate("MAPA DE CATEGORIAS", self.language),
            command=self._open_category_map_dialog, width=20
        ).pack(side="left")

        # Ficheiro Convertido
        ttk.Label(frm, text=translate("Ficheiro Convertido", self.language), font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 4))
        ttk.Label(
            frm,
            text=translate("Por cada lista adicionada vai construindo o seu ficheiro csv, finalmente pode fazer o download no separador NOVO FICHEIRO ou em ATUALIZAR LOJA.", self.language),
            font=("Segoe UI", 9), foreground=GRAY_600,
        ).pack(anchor="w", pady=(0, 6))

        conv_frame = ttk.Frame(frm)
        conv_frame.pack(fill="x", pady=(0, 10))
        self._massive_output_preview = tk.Text(conv_frame, height=3, wrap="word", font=("Consolas", 8), relief="sunken", bg=GRAY_100)
        self._massive_output_preview.pack(fill="x", expand=True)
        self._massive_output_preview.insert("1.0", translate("Por cada lista adicionada vai construindo o seu ficheiro csv...", self.language))
        self._massive_output_preview.config(state="disabled")

        # Regras configuradas
        ttk.Label(
            frm,
            text=translate("Regras configuradas (as mais recentes têm prioridade):", self.language),
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(2, 2))

        rules_frame = ttk.Frame(frm)
        rules_frame.pack(fill="both", expand=True, pady=(0, 4))
        self._massive_rules_listbox = tk.Listbox(
            rules_frame, height=5, relief="sunken", bg=GRAY_100,
            font=("Consolas", 8), selectmode="single",
        )
        rules_scroll = ttk.Scrollbar(rules_frame, orient="vertical", command=self._massive_rules_listbox.yview)
        self._massive_rules_listbox.configure(yscrollcommand=rules_scroll.set)
        self._massive_rules_listbox.pack(side="left", fill="both", expand=True)
        rules_scroll.pack(side="right", fill="y")
        self._massive_rules_listbox.bind("<Double-Button-1>", lambda e: self._remove_massive_selected())

        # Atualizar combobox e lista de regras
        self._refresh_massive_parent_combo()
        self._refresh_massive_rules_list()

        # -----------------------------------------------------------
        # Três colunas: Categorias Únicas | + Subcategorias | + Sub-subcategorias
        # -----------------------------------------------------------
        ttk.Separator(frm, orient="horizontal").pack(fill="x", pady=(10, 6))

        lists_container = ttk.Frame(frm)
        lists_container.pack(fill="both", expand=True)
        lists_container.columnconfigure(0, weight=1)
        lists_container.columnconfigure(1, weight=1)
        lists_container.columnconfigure(2, weight=1)
        lists_container.rowconfigure(0, weight=1)

        # Coluna 1: Categorias Únicas
        col1 = ttk.Frame(lists_container)
        col1.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        self._massive_col1_title_var = tk.StringVar(value=translate("CATEGORIAS ÚNICAS (0)", self.language))
        ttk.Label(col1, textvariable=self._massive_col1_title_var, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))

        c1_box = ttk.Frame(col1)
        c1_box.pack(fill="both", expand=True)
        self._massive_col1_text = tk.Text(c1_box, height=8, relief="sunken", bg=GRAY_100, font=("Consolas", 8), wrap="none")
        c1_scroll = ttk.Scrollbar(c1_box, orient="vertical", command=self._massive_col1_text.yview)
        self._massive_col1_text.configure(yscrollcommand=c1_scroll.set)
        self._massive_col1_text.pack(side="left", fill="both", expand=True)
        c1_scroll.pack(side="right", fill="y")

        # Coluna 2: Categorias Únicas + Subcategorias
        col2 = ttk.Frame(lists_container)
        col2.grid(row=0, column=1, sticky="nsew", padx=4)
        self._massive_col2_title_var = tk.StringVar(value=translate("CATEGORIAS ÚNICAS + SUBCATEGORIAS (0)", self.language))
        ttk.Label(col2, textvariable=self._massive_col2_title_var, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))

        c2_box = ttk.Frame(col2)
        c2_box.pack(fill="both", expand=True)
        self._massive_col2_text = tk.Text(c2_box, height=8, relief="sunken", bg=GRAY_100, font=("Consolas", 8), wrap="none")
        c2_scroll = ttk.Scrollbar(c2_box, orient="vertical", command=self._massive_col2_text.yview)
        self._massive_col2_text.configure(yscrollcommand=c2_scroll.set)
        self._massive_col2_text.pack(side="left", fill="both", expand=True)
        c2_scroll.pack(side="right", fill="y")

        # Coluna 3: Categorias Únicas + Subcategorias + Sub-subcategorias
        col3 = ttk.Frame(lists_container)
        col3.grid(row=0, column=2, sticky="nsew", padx=(4, 0))
        self._massive_col3_title_var = tk.StringVar(value=translate("CATEGORIAS ÚNICAS + SUBCATEGORIAS + SUB-SUBCATEGORIAS (0)", self.language))
        ttk.Label(col3, textvariable=self._massive_col3_title_var, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))

        c3_box = ttk.Frame(col3)
        c3_box.pack(fill="both", expand=True)
        self._massive_col3_text = tk.Text(c3_box, height=8, relief="sunken", bg=GRAY_100, font=("Consolas", 8), wrap="none")
        c3_scroll = ttk.Scrollbar(c3_box, orient="vertical", command=self._massive_col3_text.yview)
        self._massive_col3_text.configure(yscrollcommand=c3_scroll.set)
        self._massive_col3_text.pack(side="left", fill="both", expand=True)
        c3_scroll.pack(side="right", fill="y")

        # Pesquisa das três colunas de categorias
        massive_search_row = ttk.Frame(frm)
        massive_search_row.pack(fill="x", pady=(8, 4))
        ttk.Label(massive_search_row, text="🔍 Pesquisar:").pack(side="left", padx=(0, 4))
        self._massive_search_var = tk.StringVar()
        self._massive_search_var.trace_add("write", lambda *args: self._filter_massive_categories())
        ttk.Entry(massive_search_row, textvariable=self._massive_search_var, width=28).pack(side="left", padx=(0, 8))

        # Estado interno
        self._massive_rule_ids = {}
        self._massive_rule_list_indices = []
        self._massive_selected_rule_id = None
        self._massive_unique_categories = []
        self._massive_unique_with_subcats = []
        self._massive_unique_with_subsubcats = []
        self._massive_subsubcat_categories = []

        # Popular dropdowns
        self._refresh_massive_cat_pai_combo()
        self._refresh_massive_area_combo()
        self._refresh_massive_rules_list()

        # Carregar as três colunas de categorias
        self._load_massive_category_columns()


    def _add_massive_list_rules(self):
        """Processa a lista de categorias coladas e cria regras em lote."""
        # Obter o texto da lista
        list_text = self._massive_input_text.get("1.0", tk.END).strip()
        parent_category = self._massive_parent_combo.get().strip()

        if not list_text:
            messagebox.showwarning(
                translate("Atenção", self.language),
                translate("Insira a lista de categorias.", self.language),
                parent=self
            )
            return

        if not parent_category:
            messagebox.showwarning(
                translate("Atenção", self.language),
                translate("Insira a categoria pai.", self.language),
                parent=self
            )
            return

        # Parsear a lista (separada por vírgula, ponto e vírgula ou nova linha)
        import re
        categories = re.split(r'[,\n;]', list_text)
        categories = [cat.strip() for cat in categories if cat.strip()]

        if not categories:
            messagebox.showwarning(
                translate("Atenção", self.language),
                translate("Nenhuma categoria válida encontrada na lista.", self.language),
                parent=self
            )
            return

        # Criar uma regra para cada categoria
        formulas = []
        # Buscar todas as subcategorias existentes no CSV carregado
        all_subcats = getattr(self, "_subcat_categories", [])

        for category in categories:
            # Encontrar subcategorias que começam com a categoria dada
            relevant_subcats = [sc for sc in all_subcats if sc.startswith(category)]

            # As categorias de origem para a regra incluem a categoria principal e as suas subcategorias
            sources = [category] + relevant_subcats

            # Criar a regra com todas as origens
            rule_description = f"{parent_category} - {category}"

            # Chamar a função para adicionar a regra
            if save_massive_category_rule(rule_description, sources, parent_category):
                # Gerar as fórmulas de visualização para a categoria pai e todas as subcategorias
                formulas.append(f"{parent_category}/{category}")
                for sc in relevant_subcats:
                    # Formatar como Pai/Subcategoria
                    formula = f"{parent_category}/{sc.replace(' > ', '/')}"
                    formulas.append(formula)

        # Atualizar a visualização
        self._update_result_preview(formulas)

        # Atualizar a lista de regras
        self._refresh_massive_rules_list()
        self._refresh_massive_description_combo()

        # Limpar os campos
        self._massive_input_text.delete("1.0", tk.END)

        # Mostrar mensagem de sucesso
        messagebox.showinfo(
            translate("Sucesso", self.language),
            translate(f"Foram criadas {len(formulas)} regras para a categoria pai '{parent_category}'.", self.language),
            parent=self
        )

    def _update_result_preview(self, formulas):
        """Atualiza a área de visualização com as fórmulas geradas."""
        self._massive_result_preview.config(state="normal")
        self._massive_result_preview.delete("1.0", tk.END)

        if formulas:
            # Adicionar a categoria pai sozinha
            parent = formulas[0].split("/")[0]
            self._massive_result_preview.insert(tk.END, f"{parent}\n")

            # Adicionar as fórmulas
            for formula in formulas:
                self._massive_result_preview.insert(tk.END, f"{formula}\n")

        self._massive_result_preview.config(state="disabled")

    def _remove_massive_selected(self):
        """Remove a regra selecionada na lista de regras massivas."""
        selection = self._massive_rules_listbox.curselection()
        if not selection:
            messagebox.showwarning(
                translate("Atenção", self.language),
                translate("Selecione uma regra na lista para remover.", self.language),
                parent=self,
            )
            return
        rule_index = self._massive_rule_list_indices[selection[0]]
        rules = get_massive_category_rules()
        rule = rules[rule_index] if rule_index < len(rules) else None
        if rule:
            description = str(rule.get("description", "")).strip() or str(rule.get("category_group", "")).strip()
            parent = str(rule.get("parent_category", "")).strip()
            msg = f"Remover a regra:\n'{description} -> {parent}'?"
            if messagebox.askyesno(translate("Remover Regra", self.language), msg, parent=self):
                if remove_massive_category_rule(rule_index):
                    self._refresh_massive_rules_list()
                    self._refresh_massive_description_combo()

    def _remove_massive_all(self):
        """Remove todas as regras massivas configuradas."""
        rules = get_massive_category_rules()
        if not rules:
            messagebox.showinfo(
                translate("Informação", self.language),
                translate("Não há regras massivas configuradas.", self.language),
                parent=self,
            )
            return
        if messagebox.askyesno(
            translate("Apagar Tudo", self.language),
            translate("Tem a certeza que deseja apagar TODAS as regras massivas?", self.language),
            parent=self,
        ):
            for i in range(len(rules) - 1, -1, -1):
                remove_massive_category_rule(i)
            self._refresh_massive_rules_list()
            self._refresh_massive_description_combo()
            self._massive_result_preview.config(state="normal")
            self._massive_result_preview.delete("1.0", tk.END)
            self._massive_result_preview.config(state="disabled")

    def _load_massive_category_columns(self):
        """Carrega as três colunas de categorias para o agrupamento em lote."""
        self._load_unique_categories_list()
        self._load_unique_with_subcats_list()
        self._load_unique_with_subsubcats_list()

    def _load_unique_categories_list(self):
        """Carrega a lista de categorias únicas na coluna 1."""
        text = self._massive_col1_text
        text.config(state="normal")
        text.delete("1.0", tk.END)
        cats = self._massive_unique_categories or []
        text.insert("1.0", "\n".join(cats) if cats else "(nenhuma categoria)")
        text.config(state="disabled")
        self._massive_col1_title_var.set(f"CATEGORIAS ÚNICAS ({len(cats)})")

    def _load_unique_with_subcats_list(self):
        """Carrega categorias únicas + subcategorias na coluna 2."""
        text = self._massive_col2_text
        text.config(state="normal")
        text.delete("1.0", tk.END)
        cats = self._massive_unique_with_subcats or []
        text.insert("1.0", "\n".join(cats) if cats else "(nenhuma subcategoria)")
        text.config(state="disabled")
        self._massive_col2_title_var.set(f"CATEGORIAS ÚNICAS + SUBCATEGORIAS ({len(cats)})")

    def _load_unique_with_subsubcats_list(self):
        """Carrega categorias únicas + subcategorias + sub-subcategorias na coluna 3."""
        text = self._massive_col3_text
        text.config(state="normal")
        text.delete("1.0", tk.END)
        cats = self._massive_unique_with_subsubcats or []
        text.insert("1.0", "\n".join(cats) if cats else "(nenhuma sub-subcategoria)")
        text.config(state="disabled")
        self._massive_col3_title_var.set(f"CATEGORIAS ÚNICAS + SUBCATEGORIAS + SUB-SUBCATEGORIAS ({len(cats)})")

    def _refresh_massive_cat_pai_combo(self):
        """Atualiza o dropdown de categorias pai com as categorias da aba I."""
        settings = get_category_settings()
        values = [v.strip() for v in settings.get("new_categories", []) if v.strip()]
        if hasattr(self, "_massive_parent_combo"):
            self._massive_parent_combo["values"] = values
        if hasattr(self, "_massive_cat_pai_combo"):
            self._massive_cat_pai_combo["values"] = values
        if hasattr(self, "_massive_parent_var"):
            self._massive_parent_var.set("")
        if hasattr(self, "_massive_cat_pai_var"):
            self._massive_cat_pai_var.set("")

    def _refresh_massive_area_combo(self):
        """Preenche o dropdown de Área com as categorias pai disponíveis."""
        if not hasattr(self, "_massive_area_combo") or not hasattr(self, "_massive_area_var"):
            return
        settings = get_category_settings()
        values = [v.strip() for v in settings.get("new_categories", []) if v.strip()]
        self._massive_area_combo["values"] = values
        self._massive_area_var.set("")

    def _refresh_massive_rules_list(self):
        """Preenche a lista de regras configuradas."""
        if not hasattr(self, "_massive_rules_listbox"):
            return
        self._massive_rules_listbox.delete(0, tk.END)
        self._massive_rule_list_indices = []
        rules = get_massive_category_rules()
        for rule_index, rule in enumerate(rules):
            description = str(rule.get("description", "")).strip() or str(rule.get("category_group", "")).strip()
            parent = str(rule.get("parent_category", "")).strip()
            sources = rule.get("source_categories", [])
            if not isinstance(sources, list):
                sources = [str(rule.get("category_group", "")).strip()]
            source_text = ", ".join(sources)
            self._massive_rules_listbox.insert(
                tk.END,
                f"[P{rule.get('priority', 0)}] {description} | {source_text} -> {parent}",
            )
            self._massive_rule_list_indices.append(rule_index)
        if not rules:
            self._massive_rules_listbox.insert(tk.END, "(Nenhuma regra massiva configurada)")

    def _on_massive_rule_list_selected(self, _event=None):
        """Seleciona uma regra da lista para edição/remoção."""
        selection = self._massive_rules_listbox.curselection()
        if not selection or selection[0] >= len(self._massive_rule_list_indices):
            return
        rules = get_massive_category_rules()
        rule_index = self._massive_rule_list_indices[selection[0]]
        rule = rules[rule_index] if rule_index < len(rules) else None
        if rule:
            self._massive_selected_rule_id = rule.get("rule_id")
            parent = str(rule.get("parent_category", "")).strip()
            self._massive_cat_pai_var.set(parent)

    def _add_massive_rule_from_ui(self):
        """Adiciona uma regra massiva a partir da UI de mapeamento."""
        cat_pai = self._massive_cat_pai_var.get().strip()
        area = self._massive_area_var.get().strip()
        coluna = self._massive_coluna_var.get().strip()
        mapping_mode = int(self._massive_mapping_mode_var.get()) if hasattr(self, "_massive_mapping_mode_var") else 2

        if not cat_pai or not area:
            messagebox.showwarning(
                translate("Atenção", self.language),
                translate("Selecione a Categoria Pai e a Área.", self.language),
                parent=self,
            )
            return

        # A "área" é o conjunto de categorias a agrupar sob cat_pai
        description = f"{cat_pai} - {area} [Modo {mapping_mode}]"
        sources = [area]
        if save_massive_category_rule(description, sources, cat_pai, mapping_mode=mapping_mode):
            self._refresh_massive_rules_list()
            self._massive_cat_pai_var.set("")
            self._massive_area_var.set("")
            self._massive_selected_rule_id = None
            messagebox.showinfo(
                translate("Sucesso", self.language),
                translate("Regra de mapeamento adicionada.", self.language),
                parent=self,
            )
        else:
            messagebox.showerror(
                translate("Erro", self.language),
                translate("Não foi possível guardar a regra.", self.language),
                parent=self,
            )

    def _open_category_map_dialog(self):
        """Abre uma janela exterior com o Mapa de Categorias consolidado."""
        dialog = tk.Toplevel(self)
        dialog.title(translate("Mapa de Categorias", self.language))
        dialog.geometry("600x500")
        dialog.transient(self)
        dialog.grab_set()

        frm = ttk.Frame(dialog, padding=12)
        frm.pack(fill="both", expand=True)

        ttk.Label(
            frm,
            text=translate("Mapa Consolidado de Categorias (Categorias Pai e Agrupamentos)", self.language),
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        ttk.Label(
            frm,
            text=translate("Mostra as categorias pai e as categorias/áreas associadas, sem subcategorias profundas.", self.language),
            font=("Segoe UI", 9), foreground=GRAY_600,
        ).pack(anchor="w", pady=(0, 8))

        text_box = tk.Text(frm, wrap="word", font=("Consolas", 9), bg=GRAY_100, relief="sunken")
        scroll = ttk.Scrollbar(frm, orient="vertical", command=text_box.yview)
        text_box.configure(yscrollcommand=scroll.set)
        text_box.pack(side="left", fill="both", expand=True, pady=(0, 8))
        scroll.pack(side="right", fill="y", pady=(0, 8))

        # Compilar o mapa a partir das regras massivas
        rules = get_massive_category_rules()
        map_data = {}
        for rule in rules:
            parent = str(rule.get("parent_category", "")).strip()
            sources = rule.get("source_categories", [])
            mode = rule.get("mapping_mode", 2)
            if not parent:
                continue
            map_data.setdefault(parent, []).append((sources, mode))

        content = ""
        if not map_data:
            content = translate("Nenhuma regra de mapeamento configurada.", self.language)
        else:
            for parent, items in sorted(map_data.items()):
                content += f"📁 Categoria Pai: {parent}\n"
                for sources, mode in items:
                    mode_label = f"Mapeamento {mode}"
                    for src in sources:
                        content += f"    └── {src}  ({mode_label})\n"
                content += "\n"

        text_box.insert("1.0", content)
        text_box.config(state="disabled")

        ttk.Button(
            frm, text=translate("Fechar", self.language), command=dialog.destroy
        ).pack(anchor="e")

    def _apply_grouping_suggestions(self, suggestions_aprovadas: dict) -> int:
        """Grava regras massivas a partir das sugestões aprovadas na UI.

        `suggestions_aprovadas` = {categoria_pai: [categorias de origem]}.
        Devolve o número de regras gravadas com sucesso.
        Áreas sem categorias válidas são ignoradas.

        Quando a fonte das sugestões é a coluna 2 ou 3, as origens têm a forma
        ``"A > B"`` (família > subcategoria) ou ``"A > B > C"``. Gravar apenas
        esses caminhos deixava de fora os produtos da mesma área cujo caminho
        não coincide (ex.: ``"Informatica > Monitores"`` não casava com a origem
        ``"Informatica > Computadores"``). Para cobrir a área inteira, cada
        origem em caminho acrescenta também a sua **família** (o primeiro
        nível), sem duplicados.
        """
        gravadas = 0
        for pai, categorias in (suggestions_aprovadas or {}).items():
            pai = str(pai or "").strip()
            if not pai:
                continue
            fontes = []
            for categoria in (categorias or []):
                fonte = str(categoria or "").strip()
                if not fonte:
                    continue
                if fonte not in fontes:
                    fontes.append(fonte)
                familia = fonte.split(">")[0].strip()
                if familia and familia != fonte and familia not in fontes:
                    fontes.append(familia)
            if not fontes:
                continue
            # Mesmo padrao de descricao de _add_massive_rule_from_ui
            # (f"{cat_pai} - {area}"); a chave das sugestoes e o proprio pai,
            # por isso a area coincide com o pai.
            descricao = f"{pai} - {pai}"
            if save_massive_category_rule(descricao, fontes, pai):
                gravadas += 1

        # Refrescar a lista de regras visivel na aba.
        if hasattr(self, "_refresh_massive_rules_list"):
            self._refresh_massive_rules_list()
        return gravadas

    def _save_massive_config(self):
        """Guarda todas as configurações de categorias da aba M."""
        set_category_settings(
            new_categories=self._massive_cat_pai_combo["values"],
            apply_to_all=False,
            selected_prefix="",
            use_parent=True,
        )
        self._refresh_massive_cat_pai_combo()
        self._refresh_massive_area_combo()
        self._refresh_cat_pai_combo()
        messagebox.showinfo(
            translate("Sucesso", self.language),
            translate("Configurações guardadas.", self.language),
            parent=self,
        )

    def _create_category_text_panel(self, parent, title_var, column):
        panel = ttk.Frame(parent)
        panel.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 4, 4 if column == 0 else 0))
        ttk.Label(panel, textvariable=title_var, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))
        box = ttk.Frame(panel)
        box.pack(fill="both", expand=True)
        text = tk.Text(box, height=5, relief="sunken", bg=GRAY_100, font=("Consolas", 8), wrap="none")
        scroll = ttk.Scrollbar(box, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        text.config(state="disabled")
        return text

    def _add_massive_rule_from_dynamic(self):
        """Adiciona uma nova regra massiva a partir da lista dinâmica."""
        if not hasattr(self, "_massive_rules_dyn_list"):
            return
        value = self._massive_rules_dyn_list._entry_var.get().strip()
        if not value:
            return
        if save_massive_category_rule(value, [], ""):
            self._massive_rules_dyn_list._listbox.insert(tk.END, value)
            self._massive_rules_dyn_list._entry_var.set("")
            self._refresh_massive_rules_list()
            self._refresh_massive_description_combo()
        else:
            messagebox.showerror(
                translate("Erro", self.language),
                translate("Não foi possível guardar a regra.", self.language),
                parent=self,
            )

    def _remove_massive_rule_from_dynamic(self, listbox):
        """Remove a regra selecionada da lista dinâmica."""
        selection = listbox.curselection()
        if not selection:
            return
        value = listbox.get(selection[0]).strip()
        if not value:
            return
        rules = get_massive_category_rules()
        for i, rule in enumerate(rules):
            description = str(rule.get("description", "")).strip() or str(rule.get("category_group", "")).strip()
            if description == value:
                if remove_massive_category_rule(i):
                    listbox.delete(selection[0])
                    self._refresh_massive_rules_list()
                    self._refresh_massive_description_combo()
                break

    def _save_massive_parents(self):
        values = self._get_listbox_values(self._massive_parent_listbox)
        set_category_settings(
            new_categories=values,
            apply_to_all=False,
            selected_prefix="",
            use_parent=True,
        )
        self._refresh_massive_parent_combo()
        self._refresh_cat_pai_combo()

    def _refresh_massive_parent_combo(self):
        settings = get_category_settings()
        values = [value.strip() for value in settings.get("new_categories", []) if value.strip()]
        if hasattr(self, "_massive_parent_combo"):
            self._massive_parent_combo["values"] = values
        if hasattr(self, "_massive_parent_var"):
            self._massive_parent_var.set("")

    def _refresh_massive_description_combo(self):
        if not hasattr(self, "_massive_description_combo"):
            return
        rules = get_massive_category_rules()
        descriptions = []
        for rule in rules:
            description = str(rule.get("description", "")).strip()
            if not description:
                description = str(rule.get("category_group", "")).strip()
            if description and description not in descriptions:
                descriptions.append(description)
        self._massive_description_combo["values"] = descriptions
        self._massive_rule_ids = {
            str(rule.get("description", "")).strip() or str(rule.get("category_group", "")).strip(): rule.get("rule_id")
            for rule in rules
            if str(rule.get("description", "")).strip() or str(rule.get("category_group", "")).strip()
        }

    def _refresh_massive_source_list(self):
        if not hasattr(self, "_massive_source_listbox"):
            return
        values = list(getattr(self, "_unique_categories", []))
        self._massive_source_listbox.delete(0, tk.END)
        for value in values:
            self._massive_source_listbox.insert(tk.END, value)
        self._massive_source_list_values = values

    def _refresh_massive_group_combo(self):
        """Compatibilidade com chamadas antigas; atualiza a lista de origens."""
        self._refresh_massive_source_list()

    def _update_massive_instruction(self):
        """Atualiza a instrução guiada conforme o estado da seleção."""
        if not hasattr(self, "_massive_instruction_var"):
            return
        if self._massive_selected_rule_id:
            msg = translate("Editando regra selecionada. Altere os campos e clique em 'Adicionar Regra' para guardar as alterações.", self.language)
        else:
            msg = translate("Preencha o nome, selecione as categorias de origem e a Categoria Pai, depois clique em 'Adicionar Regra'.", self.language)
        self._massive_instruction_var.set(msg)

    def _on_massive_description_selected(self, _event=None):
        description = self._massive_description_var.get().strip()
        rule = next(
            (
                item for item in get_massive_category_rules()
                if (str(item.get("description", "")).strip() or str(item.get("category_group", "")).strip()) == description
            ),
            None,
        )
        self._massive_selected_rule_id = rule.get("rule_id") if rule else None
        if rule:
            self._massive_parent_var.set(str(rule.get("parent_category", "")).strip())
            sources = rule.get("source_categories")
            if not isinstance(sources, list):
                legacy = str(rule.get("category_group", "")).strip()
                sources = [legacy] if legacy else []
            source_values = getattr(self, "_massive_source_list_values", [])
            self._massive_source_listbox.selection_clear(0, tk.END)
            normalized_sources = {str(source).strip().casefold() for source in sources}
            for index, value in enumerate(source_values):
                if str(value).strip().casefold() in normalized_sources:
                    self._massive_source_listbox.selection_set(index)
            self._update_massive_instruction()
            self._update_massive_preview()
        else:
            self._massive_parent_var.set("")
            self._massive_source_listbox.selection_clear(0, tk.END)
            self._update_massive_instruction()
            self._update_massive_preview()

    def _on_massive_rule_list_selected(self, _event=None):
        selection = self._massive_rules_listbox.curselection()
        if not selection or selection[0] >= len(self._massive_rule_list_indices):
            return
        rules = get_massive_category_rules()
        rule_index = self._massive_rule_list_indices[selection[0]]
        rule = rules[rule_index] if rule_index < len(rules) else None
        if not rule:
            return
        description = str(rule.get("description", "")).strip() or str(rule.get("category_group", "")).strip()
        if description in self._massive_description_combo["values"]:
            self._massive_description_var.set(description)
            self._on_massive_description_selected()

    def _add_massive_rule(self):
        description = self._massive_description_var.get().strip()
        parent = self._massive_parent_var.get().strip()
        selection = self._massive_source_listbox.curselection()
        source_values = getattr(self, "_massive_source_list_values", [])
        sources = [source_values[index] for index in selection if index < len(source_values)]
        if not description or not sources or not parent:
            messagebox.showwarning(
                "Atenção",
                "Escolha a regra, uma ou mais categorias de origem e a Categoria Pai.",
                parent=self,
            )
            return
        rules = get_massive_category_rules()
        rule_id = self._massive_selected_rule_id
        # Verificar se é uma nova regra ou atualização de uma existente pelo ID ou descrição
        is_update = False
        if rule_id:
            is_update = True
        else:
            # Também é update se a descrição já existir
            for rule in rules:
                if str(rule.get("description", "")).strip() == description or \
                   str(rule.get("category_group", "")).strip() == description:
                    is_update = True
                    break

        if not is_update and len(rules) >= 10:
            messagebox.showwarning(translate("Limite atingido", self.language), translate("Só pode criar até 10 regras massivas.", self.language), parent=self)
            return
        if save_massive_category_rule(description, sources, parent, rule_id=rule_id):
            self._massive_selected_rule_id = None
            self._massive_description_var.set("")
            self._massive_parent_var.set("")
            self._massive_source_listbox.selection_clear(0, tk.END)
            self._refresh_massive_description_combo()
            self._refresh_massive_rules_list()
            messagebox.showinfo(translate("Guardado", self.language), translate("Regra de mapeamento massivo guardada.", self.language), parent=self)
            self._massive_selected_rule_id = None
            self._update_massive_instruction()
        else:
            messagebox.showerror(translate("Erro", self.language), translate("Não foi possível guardar a regra.", self.language), parent=self)

    def _refresh_massive_rules_list(self):
        if not hasattr(self, "_massive_rules_listbox"):
            return
        self._massive_rules_listbox.delete(0, tk.END)
        self._massive_rule_list_indices = []
        rules = get_massive_category_rules()
        for rule_index, rule in enumerate(rules):
            description = str(rule.get("description", "")).strip() or str(rule.get("category_group", "")).strip()
            sources = rule.get("source_categories")
            if not isinstance(sources, list):
                sources = [str(rule.get("category_group", "")).strip()]
            source_text = ", ".join(source for source in sources if source)
            self._massive_rules_listbox.insert(
                tk.END,
                f"[P{rule.get('priority', 0)}] {description} | {source_text} -> {rule.get('parent_category', '')}",
            )
            self._massive_rule_list_indices.append(rule_index)
        if not rules:
            self._massive_rules_listbox.insert(tk.END, "(Nenhuma regra massiva configurada)")

    def _remove_massive_rule(self):
        selection = self._massive_rules_listbox.curselection()
        if not selection or selection[0] >= len(self._massive_rule_list_indices):
            messagebox.showwarning(translate("Atenção", self.language), translate("Selecione uma regra para remover.", self.language), parent=self)
            return
        rules = get_massive_category_rules()
        rule_index = self._massive_rule_list_indices[selection[0]]
        rule = rules[rule_index] if rule_index < len(rules) else None
        if rule is None:
            messagebox.showwarning(translate("Atenção", self.language), translate("A regra selecionada já não existe.", self.language), parent=self)
            self._refresh_massive_rules_list()
            return
        description = str(rule.get("description", "")).strip() or str(rule.get("category_group", "")).strip()
        if messagebox.askyesno(translate("Remover Regra", self.language), f"{translate('Remover a regra', self.language)} '{description}'?", parent=self):
            if remove_massive_category_rule(rule_index):
                self._massive_selected_rule_id = None
                self._refresh_massive_description_combo()
                self._refresh_massive_rules_list()
                self._update_massive_instruction()

    def _filter_massive_categories(self):
        try:
            query = getattr(self, "_massive_search_var", None)
            q = query.get().strip().lower() if query else ""

            unique_all = getattr(self, "_unique_categories", [])
            subcat_all = getattr(self, "_subcat_categories", [])
            subsubcat_all = getattr(self, "_massive_subsubcat_categories", [])

            filtered_unique = [item for item in unique_all if not q or q in item.lower()]
            filtered_subcat = [item for item in subcat_all if not q or q in item.lower()]
            filtered_subcat = [item for item in filtered_subcat if ">" in item]
            filtered_subsubcat = [
                item for item in subsubcat_all if not q or q in item.lower()
            ]
            filtered_subsubcat = [item for item in filtered_subsubcat if ">" in item]

            if hasattr(self, "_massive_col1_title_var"):
                self._massive_col1_title_var.set(
                    f"CATEGORIAS ÚNICAS ({len(filtered_unique)} de {len(unique_all)})"
                    if q else f"CATEGORIAS ÚNICAS ({len(unique_all)})"
                )
            if hasattr(self, "_massive_col2_title_var"):
                self._massive_col2_title_var.set(
                    f"CATEGORIAS ÚNICAS + SUBCATEGORIAS ({len(filtered_subcat)} de {len(subcat_all)})"
                    if q else f"CATEGORIAS ÚNICAS + SUBCATEGORIAS ({len(subcat_all)})"
                )
            if hasattr(self, "_massive_col3_title_var"):
                self._massive_col3_title_var.set(
                    f"CATEGORIAS ÚNICAS + SUBCATEGORIAS + SUB-SUBCATEGORIAS ({len(filtered_subsubcat)} de {len(subsubcat_all)})"
                    if q else f"CATEGORIAS ÚNICAS + SUBCATEGORIAS + SUB-SUBCATEGORIAS ({len(subsubcat_all)})"
                )

            for widget, values, empty in (
                (getattr(self, "_massive_col1_text", None), filtered_unique, "(nenhuma categoria)"),
                (getattr(self, "_massive_col2_text", None), filtered_subcat, "(nenhuma subcategoria)"),
                (getattr(self, "_massive_col3_text", None), filtered_subsubcat, "(nenhuma sub-subcategoria)"),
            ):
                if widget is None:
                    continue
                widget.config(state="normal")
                widget.delete("1.0", "end")
                widget.insert("1.0", "\n".join(values) if values else empty)
                widget.config(state="disabled")
        except Exception:
            # Não engolir: era este ``except`` que escondia o bug original do
            # preenchimento das colunas. Os guards hasattr/getattr acima
            # continuam a proteger contra widgets ainda não criados.
            print("Erro ao filtrar as categorias da aba CATEGORIAS M:", file=sys.stderr)
            traceback.print_exc()

    def _filter_massive_origens_search(self):
        """Mantido para compatibilidade: o filtro de pesquisa vive no diálogo modal."""
        self._update_selected_source_count()

    def _update_massive_preview(self):
        """Mostra ao utilizador como a regra será aplicada no resultado."""
        if not hasattr(self, "_massive_preview_var"):
            return
        parent = self._massive_parent_var.get().strip()
        sources = self._get_selected_sources_from_indices()
        if not sources or not parent:
            self._massive_preview_var.set("")
            return
        fontes = ", ".join(sources)
        self._massive_preview_var.set(
            translate("Resultado: quando encontradas as categorias '{fontes}', os produtos serão movidos para '{pai}'.".format(fontes=fontes, pai=parent), self.language)
        )

    def _get_selected_sources_from_indices(self):
        """Retorna as categorias de origem selecionadas (Listbox ou dialog)."""
        if not hasattr(self, "_massive_source_listbox"):
            return []
        source_values = getattr(self, "_massive_source_list_values", [])
        selection = self._massive_source_listbox.curselection()
        if selection:
            return [source_values[index] for index in selection if index < len(source_values)]
        # Fallback para seleção via dialog (guarda em _massive_selected_source_indices)
        selected = set(getattr(self, "_massive_selected_source_indices", set()))
        return [v for i, v in enumerate(source_values) if i in selected]

    def _on_massive_source_listbox_selected(self):
        """Sincroniza a seleção do listbox com o estado do diálogo modal."""
        if hasattr(self, "_massive_source_listbox") and hasattr(self, "_massive_source_list_values"):
            # Usar curselection() para obter os índices selecionados (retorna uma tupla)
            selected_indices = self._massive_source_listbox.curselection()
            if selected_indices:
                self._massive_selected_source_indices = set(selected_indices)
        self._update_selected_source_count()

    def _sync_source_listbox_selection(self):
        """Sincroniza a seleção do listbox principal com o estado global."""
        if hasattr(self, "_massive_source_listbox") and hasattr(self, "_massive_source_list_values"):
            selected_indices = getattr(self, "_massive_selected_source_indices", set())
            self._massive_source_listbox.selection_clear(0, tk.END)
            for index in selected_indices:
                if index < self._massive_source_listbox.size():
                    self._massive_source_listbox.selection_set(index)

    def _update_selected_source_count(self):
        sources = self._get_selected_sources_from_indices()
        n = len(sources)
        self._massive_selected_origem_count_var.set(f"({n} selecionada(s))" if n > 0 else "")
        self._update_massive_preview()

    def _open_massive_origem_selector_dialog(self):
        """Abre um dialog modal com checkboxes para selecionar categorias de origem de forma clara."""
        dialog = tk.Toplevel(self)
        dialog.title(translate("Selecionar Categorias de Origem", self.language))
        dialog.transient(self)
        dialog.grab_set()
        dialog.geometry("450x520")
        dialog.minsize(400, 400)

        # Usar grid para garantir que os botões fiquem sempre visíveis na parte inferior
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(0, weight=0)  # busca
        dialog.rowconfigure(1, weight=1)  # área de scroll expande
        dialog.rowconfigure(2, weight=0)  # botões fixos

        search_var = tk.StringVar()
        ttk.Label(dialog, text=translate("Pesquisar:", self.language)).grid(
            row=0, column=0, sticky="w", padx=10, pady=(10, 0)
        )
        search_entry = ttk.Entry(dialog, textvariable=search_var)
        search_entry.grid(row=0, column=0, sticky="ew", padx=10, pady=(0, 5))

        # Área de scroll com canvas
        canvas_frame = ttk.Frame(dialog)
        canvas_frame.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        canvas_frame.columnconfigure(0, weight=1)
        canvas_frame.rowconfigure(0, weight=1)

        canvas = tk.Canvas(canvas_frame, bg="white", highlightthickness=0)
        scrollbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=canvas.yview)
        scroll_frame = ttk.Frame(canvas)

        scroll_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

        selected_state = {i: True for i in getattr(self, "_massive_selected_source_indices", set())}
        check_vars = {}

        def refresh_list():
            for widget in scroll_frame.winfo_children():
                widget.destroy()
            query = search_var.get().strip().lower()
            source_values = getattr(self, "_massive_source_list_values", [])
            check_vars.clear()
            for index, value in enumerate(source_values):
                if query and query not in str(value).lower():
                    continue
                var = tk.BooleanVar(value=index in selected_state)
                check_vars[index] = var
                cb = ttk.Checkbutton(
                    scroll_frame,
                    text=str(value),
                    variable=var,
                    command=lambda i=index, v=var: _on_check(i, v),
                )
                cb.pack(anchor="w", padx=15, pady=2)

        def _on_check(index, var):
            if var.get():
                selected_state[index] = True
            else:
                selected_state.pop(index, None)
            # Atualiza o estado global
            self._massive_selected_source_indices = set(selected_state.keys())
            # Atualiza o listbox principal para refletir a seleção
            self._update_selected_source_count()

        search_var.trace_add("write", lambda *args: refresh_list())

        # Barra de botões fixa na parte inferior (sempre visível)
        btn_frame = ttk.Frame(dialog)
        btn_frame.grid(row=2, column=0, sticky="ew", padx=10, pady=10)

        def _guardar_selecao():
            # Atualiza o estado global com as seleções do dialog
            self._massive_selected_source_indices = set(selected_state.keys())
            # Atualiza o listbox principal para refletir a seleção
            self._update_selected_source_count()
            # Atualiza a visualização do listbox principal
            self._sync_source_listbox_selection()
            dialog.destroy()

        ttk.Button(
            btn_frame,
            text=translate("Cancelar", self.language),
            command=dialog.destroy,
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            btn_frame,
            text=translate("Guardar seleção", self.language),
            command=_guardar_selecao,
        ).pack(side="right")

        refresh_list()
        dialog.wait_window()

    def _grouping_source_column(self):
        """Devolve (lista de categorias, rotulo da coluna) conforme o dropdown Coluna.

        As palavras-chave de produtos casam sobretudo nas subcategorias, por isso
        a fonte e a coluna atualmente selecionada na aba CATEGORIAS M.
        """
        coluna = ""
        if hasattr(self, "_massive_coluna_var"):
            coluna = str(self._massive_coluna_var.get() or "").strip()

        if "Sub-sub" in coluna:
            return (
                list(getattr(self, "_massive_unique_with_subsubcats", []) or []),
                translate("Categorias únicas + Subcategorias + Sub-subcategorias", self.language),
            )
        if "Sub" in coluna:
            return (
                list(getattr(self, "_massive_unique_with_subcats", []) or []),
                translate("Categorias únicas + Subcategorias", self.language),
            )
        return (
            list(getattr(self, "_unique_categories", []) or []),
            translate("Categorias únicas", self.language),
        )

    def _open_grouping_suggestions_dialog(self):
        """Abre um dialog modal com as sugestoes de agrupamento por area.

        A selecao em cada listbox e a aprovacao: as categorias selecionadas
        entram na regra do respetivo pai; as restantes ficam de fora.
        A fonte das sugestoes e a coluna selecionada no dropdown Coluna da aba
        CATEGORIAS M (mantida no rodapes do dialogo).
        """
        if not hasattr(self, "language"):
            return

        unique_categories, fonte_rotulo = self._grouping_source_column()
        unique_categories = [c for c in unique_categories if str(c).strip()]
        if not unique_categories:
            messagebox.showinfo(
                translate("Informação", self.language),
                translate("Carregue um ficheiro CSV primeiro para analisar sugestões.", self.language),
                parent=self,
            )
            return

        try:
            sugestoes = suggest_groupings(unique_categories)
        except Exception:
            # Uma falha real do motor não pode ficar indistinguível de "nada
            # casou": regista a exceção e avisa com um erro próprio.
            print("Erro ao gerar sugestões de agrupamento:", file=sys.stderr)
            traceback.print_exc()
            messagebox.showerror(
                translate("Erro", self.language),
                translate(
                    "Ocorreu um erro ao gerar as sugestões de agrupamento. Consulte o registo para mais detalhes.",
                    self.language,
                ),
                parent=self,
            )
            return

        if not sugestoes:
            messagebox.showinfo(
                translate("Informação", self.language),
                translate(
                    "Não foram encontradas sugestões para as categorias carregadas.",
                    self.language,
                ),
                parent=self,
            )
            return

        dialog = tk.Toplevel(self)
        dialog.title(translate("Sugestões de Agrupamento", self.language))
        dialog.transient(self)
        dialog.grab_set()
        dialog.geometry("520x560")
        dialog.minsize(420, 400)

        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(0, weight=0)  # aviso
        dialog.rowconfigure(1, weight=1)  # área rolável expande
        dialog.rowconfigure(2, weight=0)  # botões fixos
        dialog.rowconfigure(3, weight=0)  # rodapé com a fonte

        ttk.Label(
            dialog,
            text=translate(
                "Sugestões aproximadas — nada vem selecionado; selecione as categorias a aprovar.",
                self.language,
            ),
            font=("Segoe UI", 9), foreground=GRAY_600, wraplength=480, justify="left",
        ).grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 4))

        # Área rolável com uma secção por área sugerida
        canvas_frame = ttk.Frame(dialog)
        canvas_frame.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 8))
        canvas_frame.columnconfigure(0, weight=1)
        canvas_frame.rowconfigure(0, weight=1)

        canvas = tk.Canvas(canvas_frame, bg=WHITE, highlightthickness=0)
        scrollbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=canvas.yview)
        scroll_frame = ttk.Frame(canvas)
        scroll_frame.columnconfigure(0, weight=1)

        scroll_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

        # {pai: (listbox, [categorias])}
        areas = {}
        for pai, categorias in sugestoes.items():
            categorias = [str(c).strip() for c in categorias if str(c).strip()]
            if not str(pai).strip() or not categorias:
                continue
            area_frame = ttk.LabelFrame(
                scroll_frame, text=str(pai), padding=(8, 4)
            )
            area_frame.pack(fill="x", pady=(0, 8))
            area_frame.columnconfigure(0, weight=1)

            listbox = tk.Listbox(
                area_frame, height=min(8, max(2, len(categorias))),
                selectmode="extended", relief="sunken", bg=GRAY_100,
                font=("Segoe UI", 9), exportselection=False,
            )
            for categoria in categorias:
                listbox.insert(tk.END, categoria)
            # Nada vem selecionado: a aprovação tem de ser explícita, uma vez
            # que aprovar grava regras que reescrevem categorias no CSV final.
            listbox.pack(fill="x")
            listbox.bind(
                "<<ListboxSelect>>",
                lambda _e: _atualizar_contagem(),
            )
            areas[pai] = (listbox, categorias)

        # Contador de seleções, atualizado a cada mudança de seleção
        contagem_var = tk.StringVar()
        ttk.Label(
            dialog,
            textvariable=contagem_var,
            font=("Segoe UI", 9, "bold"), foreground=GRAY_800,
        ).grid(row=3, column=0, sticky="e", padx=10, pady=(0, 4))

        def _atualizar_contagem():
            total = sum(len(lb.curselection()) for lb, _ in areas.values())
            contagem_var.set(
                f"{translate('Selecionadas:', self.language)} {total}"
            )

        _atualizar_contagem()

        # Barra de botões fixa na parte inferior (sempre visível)
        btn_frame = ttk.Frame(dialog)
        btn_frame.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 6))

        def _aprovar():
            aprovadas = {}
            for pai, (listbox, categorias) in areas.items():
                selecionadas = [
                    categorias[i]
                    for i in listbox.curselection()
                    if 0 <= i < len(categorias)
                ]
                if selecionadas:
                    aprovadas[pai] = selecionadas

            if not aprovadas:
                messagebox.showwarning(
                    translate("Atenção", self.language),
                    translate(
                        "Selecione pelo menos uma categoria para aprovar.",
                        self.language,
                    ),
                    parent=dialog,
                )
                return

            if not hasattr(self, "_apply_grouping_suggestions"):
                messagebox.showerror(
                    translate("Erro", self.language),
                    translate(
                        "A gravação de sugestões ainda não está disponível. Atualize a aplicação.",
                        self.language,
                    ),
                    parent=dialog,
                )
                return

            erro_gravacao = None
            try:
                gravadas = self._apply_grouping_suggestions(aprovadas)
            except Exception:
                gravadas = 0
                erro_gravacao = True

            dialog.destroy()

            if erro_gravacao:
                messagebox.showerror(
                    translate("Erro", self.language),
                    translate(
                        "Não foi possível gravar as regras de agrupamento.",
                        self.language,
                    ),
                    parent=self,
                )
            elif gravadas > 0:
                messagebox.showinfo(
                    translate("Sucesso", self.language),
                    f"{translate('Regras gravadas:', self.language)} {gravadas}",
                    parent=self,
                )
            else:
                messagebox.showwarning(
                    translate("Atenção", self.language),
                    translate(
                        "Não foi possível gravar nenhuma regra de agrupamento.",
                        self.language,
                    ),
                    parent=self,
                )

        ttk.Button(
            btn_frame, text=translate("Fechar", self.language), command=dialog.destroy
        ).pack(side="left")
        ttk.Button(
            btn_frame, text=translate("Aprovar Selecionadas", self.language),
            command=_aprovar,
        ).pack(side="right")

        dialog.wait_window()

    def _extract_categories_from_file(self, filepath):
        def worker():
            try:
                if not filepath or not os.path.isfile(filepath):
                    return
                self._last_loaded_filepath = filepath
                headers, rows = _read_csv_any_delimiter(filepath)
                if not headers:
                    return
                mapping = load_field_mapping()
                compiled_rules = get_compiled_keyword_rules()

                # Preencher Treeview de Preview Lado a Lado na main thread
                def update_trees():
                    if hasattr(self, "_preview_orig_tree") and hasattr(self, "_preview_conv_tree"):
                        orig_cols = headers[:6]
                        self._preview_orig_tree["columns"] = orig_cols
                        self._preview_orig_tree["show"] = "headings"
                        for col in orig_cols:
                            self._preview_orig_tree.heading(col, text=col)
                            self._preview_orig_tree.column(col, width=120, anchor="w")

                        for item in self._preview_orig_tree.get_children():
                            self._preview_orig_tree.delete(item)
                        for item in self._preview_conv_tree.get_children():
                            self._preview_conv_tree.delete(item)

                        conv_cols = ["Name", "Categories", "Brand", "Price", "Stock", "SKU"]
                        self._preview_conv_tree["columns"] = conv_cols
                        self._preview_conv_tree["show"] = "headings"
                        for col in conv_cols:
                            self._preview_conv_tree.heading(col, text=col)
                            self._preview_conv_tree.column(col, width=120, anchor="w")

                        for row in rows[:50]:
                            orig_values = [str(row.get(c, "")) for c in orig_cols]
                            self._preview_orig_tree.insert("", "end", values=orig_values)
                            try:
                                conv = convert_row(
                                    row, mapping,
                                    compiled_rules=compiled_rules,
                                )
                                conv_values = [str(conv.get(c, "")) for c in conv_cols]
                                self._preview_conv_tree.insert("", "end", values=conv_values)
                            except Exception:
                                pass

                        total_rows = len(rows)
                        preview_count = min(total_rows, 50)
                        if hasattr(self, "_orig_preview_title_var"):
                            self._orig_preview_title_var.set(f"📄 CSV ORIGINAL — Total lidos: {total_rows} | No preview: {preview_count}")
                        if hasattr(self, "_conv_preview_title_var"):
                            self._conv_preview_title_var.set(f"✨ PREVIEW CONVERTIDO — Total lidos: {total_rows} | No preview: {preview_count}")

                self.after(0, update_trees)

                unique_cats_set = set()
                subcat_cats_set = set()
                subsubcat_cats_set = set()
                unique_brands_set = set()
                brand_subcat_set = set()
                for row in rows:
                    try:
                        familia = str(get_mapped_value(row, "familia_principal", mapping)).strip()
                        sub_familia = str(get_mapped_value(row, "sub_familia", mapping)).strip()
                        sub_sub_familia = str(get_mapped_value(row, "sub_sub_familia", mapping)).strip()

                        if familia:
                            unique_cats_set.add(familia)
                        if sub_familia and familia:
                            subcat_cats_set.add(f"{familia} > {sub_familia}")
                        if sub_sub_familia and familia and sub_familia:
                            subsubcat_cats_set.add(f"{familia} > {sub_familia} > {sub_sub_familia}")

                        marca = str(get_mapped_value(row, "marca", mapping)).strip()
                        if not marca:
                            for k in ["marca", "Brand", "Marca", "fabricante", "Fabricante"]:
                                if k in row and str(row[k]).strip():
                                    marca = str(row[k]).strip()
                                    break
                        if marca:
                            unique_brands_set.add(marca)
                            if familia:
                                brand_subcat_set.add(f"{marca} > {familia}")
                                if sub_familia:
                                    brand_subcat_set.add(f"{marca} > {familia} > {sub_familia}")
                    except Exception:
                        continue

                def update_categories():
                    self._unique_categories = sorted(list(unique_cats_set)) if unique_cats_set else []
                    self._subcat_categories = sorted(list(subcat_cats_set)) if subcat_cats_set else []
                    self._all_categories = self._subcat_categories
                    self._unique_brands = sorted(list(unique_brands_set)) if unique_brands_set else []
                    self._brand_subcat_categories = sorted(list(brand_subcat_set)) if brand_subcat_set else []

                    # Alimentar as listas internas da aba CATEGORIAS M
                    self._massive_unique_categories = list(self._unique_categories)
                    self._massive_unique_with_subcats = list(self._subcat_categories)
                    self._massive_unique_with_subsubcats = sorted(
                        list(subsubcat_cats_set)
                    ) if subsubcat_cats_set else []
                    self._massive_subsubcat_categories = self._massive_unique_with_subsubcats

                    self._filter_categories()
                    self._hb_filter_categories()
                    self._brand_filter_categories()
                    self._refresh_hb_adv_combos()
                    self._refresh_brand_adv_combos()
                    self._refresh_cat_adv_combos()
                    self._refresh_massive_group_combo()
                    self._filter_massive_categories()

                self.after(0, update_categories)
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _categorias_nao_mapeadas(self) -> list:
        """Devolve as categorias únicas que ainda não têm regra de mapeamento.

        Uma categoria está mapeada quando as regras compiladas a aplicam a ela
        ou a qualquer subcategoria dela — a mesma função que a conversão usa
        (`apply_compiled_keyword_rules`), para que uma categoria que a
        conversão já mapeia nunca fique listada como pendente. Testar também
        as subcategorias é necessário porque as regras legadas por palavras-chave
        só comparam a subcategoria, e as regras com subcategoria não casam com a
        família sozinha.
        """
        try:
            categorias = list(getattr(self, "_unique_categories", []) or [])
            compiladas = get_compiled_keyword_rules()
            subcats = getattr(self, "_subcat_categories", []) or []

            def mapeada(categoria: str) -> bool:
                if apply_compiled_keyword_rules(str(categoria), "", compiladas):
                    return True
                prefixo = str(categoria).strip().lower() + " > "
                for sub in subcats:
                    if str(sub).strip().lower().startswith(prefixo):
                        partes = str(sub).split(" > ")
                        if len(partes) >= 2 and apply_compiled_keyword_rules(
                            str(categoria), partes[1], compiladas
                        ):
                            return True
                return False

            return [c for c in categorias if not mapeada(c)]
        except Exception:
            return list(getattr(self, "_unique_categories", []) or [])

    def _filter_categories(self):
        try:
            query = getattr(self, "_cat_search_var", None)
            q = query.get().strip().lower() if query else ""

            unique_all = getattr(self, "_unique_categories", [])
            subcat_all = getattr(self, "_subcat_categories", [])
            nao_mapeadas = self._categorias_nao_mapeadas()

            filtered_unique = [c for c in nao_mapeadas if not q or q in c.lower()]
            filtered_subcat = [c for c in subcat_all if not q or q in c.lower()]
            # Filtrar: manter apenas subcateogrias (que contêm '>')
            filtered_subcat = [c for c in filtered_subcat if ">" in c]

            titulo_unique = translate("CATEGORIAS ÚNICAS SEM MAPEAMENTO", self.language)
            if hasattr(self, '_cat_unique_title_var'):
                if q:
                    self._cat_unique_title_var.set(
                        f"{titulo_unique} ({len(filtered_unique)} de {len(nao_mapeadas)} de {len(unique_all)})"
                    )
                else:
                    self._cat_unique_title_var.set(
                        f"{titulo_unique} ({len(nao_mapeadas)} de {len(unique_all)})"
                    )
            if hasattr(self, '_cat_subcat_title_var'):
                self._cat_subcat_title_var.set(f"CATEGORIAS ÚNICAS COM SUBCATEGORIAS ({len(filtered_subcat)} de {len(subcat_all)})" if q else f"CATEGORIAS ÚNICAS COM SUBCATEGORIAS ({len(subcat_all)})")

            if hasattr(self, '_cat_unique_text'):
                if not nao_mapeadas:
                    conteudo_unique = translate("(todas as categorias mapeadas)", self.language)
                else:
                    conteudo_unique = "\n".join(filtered_unique) if filtered_unique else translate("(nenhuma categoria)", self.language)
                self._cat_unique_text.config(state="normal")
                self._cat_unique_text.delete("1.0", "end")
                self._cat_unique_text.insert("1.0", conteudo_unique)
                self._cat_unique_text.config(state="disabled")

            if hasattr(self, '_cat_subcat_text'):
                self._cat_subcat_text.config(state="normal")
                self._cat_subcat_text.delete("1.0", "end")
                self._cat_subcat_text.insert("1.0", "\n".join(filtered_subcat) if filtered_subcat else translate("(nenhuma categoria)", self.language))
                self._cat_subcat_text.config(state="disabled")
        except Exception:
            pass

    def _hb_filter_categories(self):
        try:
            query = getattr(self, "_hb_search_var", None)
            q = query.get().strip().lower() if query else ""

            unique_all = getattr(self, "_unique_categories", [])
            subcat_all = getattr(self, "_subcat_categories", [])

            filtered_unique = [c for c in unique_all if not q or q in c.lower()]
            filtered_subcat = [c for c in subcat_all if not q or q in c.lower()]
            # Filtrar: manter apenas subcateogrias (que contêm '>')
            filtered_subcat = [c for c in filtered_subcat if ">" in c]

            if hasattr(self, '_hb_unique_title_var'):
                self._hb_unique_title_var.set(f"CATEGORIAS ÚNICAS ({len(filtered_unique)} de {len(unique_all)})" if q else f"CATEGORIAS ÚNICAS ({len(unique_all)})")
            if hasattr(self, '_hb_subcat_title_var'):
                self._hb_subcat_title_var.set(f"CATEGORIAS ÚNICAS COM SUBCATEGORIAS ({len(filtered_subcat)} de {len(subcat_all)})" if q else f"CATEGORIAS ÚNICAS COM SUBCATEGORIAS ({len(subcat_all)})")

            if hasattr(self, '_hb_unique_text'):
                self._hb_unique_text.config(state="normal")
                self._hb_unique_text.delete("1.0", "end")
                self._hb_unique_text.insert("1.0", "\n".join(filtered_unique) if filtered_unique else "(nenhuma categoria)")
                self._hb_unique_text.config(state="disabled")

            if hasattr(self, '_hb_subcat_text'):
                self._hb_subcat_text.config(state="normal")
                self._hb_subcat_text.delete("1.0", "end")
                self._hb_subcat_text.insert("1.0", "\n".join(filtered_subcat) if filtered_subcat else "(nenhuma categoria)")
                self._hb_subcat_text.config(state="disabled")
        except Exception:
            pass

    def _brand_filter_categories(self):
        try:
            query = getattr(self, "_brand_search_var", None)
            q = query.get().strip().lower() if query else ""

            brands_all = getattr(self, "_unique_brands", [])
            brand_subcat_all = getattr(self, "_brand_subcat_categories", [])

            filtered_brands = [c for c in brands_all if not q or q in c.lower()]
            filtered_brand_subcat = [c for c in brand_subcat_all if not q or q in c.lower()]

            if hasattr(self, '_brand_unique_title_var'):
                self._brand_unique_title_var.set(f"MARCAS ÚNICAS ({len(filtered_brands)} de {len(brands_all)})" if q else f"MARCAS ÚNICAS ({len(brands_all)})")
            if hasattr(self, '_brand_subcat_title_var'):
                self._brand_subcat_title_var.set(f"MARCAS CATEGORIAS E SUBCATEGORIAS ({len(filtered_brand_subcat)} de {len(brand_subcat_all)})" if q else f"MARCAS CATEGORIAS E SUBCATEGORIAS ({len(brand_subcat_all)})")

            if hasattr(self, '_brand_unique_text'):
                self._brand_unique_text.config(state="normal")
                self._brand_unique_text.delete("1.0", "end")
                self._brand_unique_text.insert("1.0", "\n".join(filtered_brands) if filtered_brands else "(nenhuma marca)")
                self._brand_unique_text.config(state="disabled")

            if hasattr(self, '_brand_subcat_text'):
                self._brand_subcat_text.config(state="normal")
                self._brand_subcat_text.delete("1.0", "end")
                self._brand_subcat_text.insert("1.0", "\n".join(filtered_brand_subcat) if filtered_brand_subcat else "(nenhuma marca/categoria)")
                self._brand_subcat_text.config(state="disabled")
        except Exception:
            pass

    def _reload_categories(self):
        try:
            path = getattr(self, "path_var", None)
            filepath = path.get().strip() if path else getattr(self, "_last_loaded_filepath", "")
            if not filepath:
                # Tentar detetar do campo fornecedor_var
                forn = getattr(self, "fornecedor_var", None)
                if forn:
                    filepath = forn.get().strip()
            if filepath and os.path.isfile(filepath):
                self._extract_categories_from_file(filepath)
                messagebox.showinfo(translate("Sucesso", self.language), translate("Categorias recarregadas com sucesso a partir do ficheiro!", self.language), parent=self)
            else:
                messagebox.showwarning(translate("Atenção", self.language), translate("Nenhum ficheiro CSV válido selecionado para recarregar.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _toggle_auto_classification(self):
        try:
            from category_classifier import load_rules, save_rules
            data = load_rules()
            data["enabled"] = bool(self._auto_cat_enabled_var.get())
            save_rules(data)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _add_classification_rule(self):
        try:
            from category_classifier import load_rules, save_rules
            keyword = self._rule_keyword_var.get().strip()
            category = self._rule_category_var.get().strip()
            if not keyword or not category:
                messagebox.showwarning(translate("Atenção", self.language), translate("Preencha palavra-chave e categoria destino.", self.language), parent=self)
                return
            data = load_rules()
            rules = data.get("rules", [])
            rules.append({"keywords": [keyword.lower()], "category": category, "priority": 15})
            data["rules"] = rules
            if save_rules(data):
                self._rule_keyword_var.set("")
                self._rule_category_var.set("")
                self._refresh_rules_list()
                messagebox.showinfo(translate("Guardado", self.language), translate("Regra adicionada com sucesso.", self.language), parent=self)
            else:
                messagebox.showerror(translate("Erro", self.language), translate("Não foi possível guardar a regra.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _learn_from_current_file(self):
        try:
            selected_file = self.path_var.get().strip().strip('"').strip("'")
            if not selected_file or not os.path.isfile(selected_file):
                selected_file = self.fornecedor_var.get().strip().strip('"').strip("'")
            if not selected_file or not os.path.isfile(selected_file):
                messagebox.showwarning(translate("Atenção", self.language), translate("Selecione ou arraste um ficheiro CSV primeiro.", self.language), parent=self)
                return
            headers, rows = _read_csv_any_delimiter(selected_file)
            if not rows:
                messagebox.showwarning(translate("Atenção", self.language), translate("Não foi possível ler o ficheiro ou está vazio.", self.language), parent=self)
                return
            mapping = load_field_mapping()
            count = learn_from_file_rows(rows, mapping)
            self._refresh_rules_list()
            if hasattr(self, '_category_settings_cache'):
                self._category_settings_cache = None
            messagebox.showinfo(translate("Aprendido", self.language), f"{translate('Aprendidas novas regras com base no ficheiro.', self.language)} ({{count}})", parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _preview_classification(self):
        try:
            selected_file = self.path_var.get().strip().strip('"').strip("'")
            if not selected_file or not os.path.isfile(selected_file):
                selected_file = self.fornecedor_var.get().strip().strip('"').strip("'")
            if not selected_file or not os.path.isfile(selected_file):
                messagebox.showwarning(translate("Atenção", self.language), translate("Selecione ou arraste um ficheiro CSV primeiro.", self.language), parent=self)
                return
            headers, rows = _read_csv_any_delimiter(selected_file)
            if not rows:
                messagebox.showwarning(translate("Atenção", self.language), translate("Não foi possível ler o ficheiro ou está vazio.", self.language), parent=self)
                return
            mapping = load_field_mapping()
            lines = []
            for i, row in enumerate(rows[:15]):
                try:
                    product_name = get_mapped_value(row, "design", mapping)
                    current_cat = get_mapped_value(row, "familia_principal", mapping)
                    suggested = classify_product(product_name, current_cat)
                    if suggested and not current_cat:
                        lines.append(f"{i+1}. {product_name[:40]:40} -> {suggested}")
                    elif current_cat:
                        lines.append(f"{i+1}. {product_name[:40]:40} [ATUAL: {current_cat}]")
                    else:
                        lines.append(f"{i+1}. {product_name[:40]:40} -> (sem sugestão)")
                except Exception:
                    continue
            if hasattr(self, '_preview_text'):
                self._preview_text.config(state="normal")
                self._preview_text.delete("1.0", "end")
                self._preview_text.insert("1.0", "\n".join(lines) if lines else "Sem dados para pré-visualizar")
                self._preview_text.config(state="disabled")
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _refresh_rules_list(self):
        try:
            from category_classifier import load_rules
            data = load_rules()
            rules = data.get("rules", [])
            learned = data.get("learned", [])
            lines = []
            for r in rules[-25:]:
                kws = ", ".join(r.get("keywords", []))
                lines.append(f"[REGRA] {kws} -> {r.get('category', '')}")
            for l in learned[-15:]:
                kws = ", ".join(l.get("keywords", []))
                lines.append(f"[APRENDIDO] {kws} -> {l.get('category', '')}")
            if hasattr(self, '_rules_list_text'):
                self._rules_list_text.config(state="normal")
                self._rules_list_text.delete("1.0", "end")
                self._rules_list_text.insert("1.0", "\n".join(lines) if lines else "Nenhuma regra adicional")
                self._rules_list_text.config(state="disabled")
        except Exception:
            pass

    def _save_category_settings(self):
        try:
            new_cats = self._get_listbox_values(self._cat_new_listbox)
            set_category_settings(
                new_categories=new_cats,
                cat_keywords=[""] * len(new_cats),
                apply_to_all=False,
                selected_prefix="",
                use_parent=True,
            )
        except Exception:
            # Guardar silencioso no mapeamento (sem alertas)
            pass
        self._refresh_cat_pai_combo()
        self._refresh_cat_fornecedor_combo()
        self._refresh_subcat_parent_combo()
        self._refresh_subcat_listbox()
        # Atualizar o dropdown da aba CATEGORIAS M com as novas categorias pai
        self._refresh_massive_parent_combo()

    def _refresh_cat_pai_combo(self):
        """Preenche os dropdowns de categoria pai (M1, M2, M3, M4) com as categorias configuradas."""
        try:
            cat_settings = get_category_settings()
            new_cats = [c.strip() for c in cat_settings.get("new_categories", []) if c.strip()]
            all_dests = get_all_category_destinations()
            if hasattr(self, "_cat_pai_m1_combo"):
                self._cat_pai_m1_combo["values"] = new_cats
            if hasattr(self, "_cat_pai_m2_combo"):
                self._cat_pai_m2_combo["values"] = new_cats
            if hasattr(self, "_cat_pai_m3_combo"):
                self._cat_pai_m3_combo["values"] = all_dests
            if hasattr(self, "_cat_pai_m4_combo"):
                self._cat_pai_m4_combo["values"] = all_dests
            if hasattr(self, "_cat_pai_combo"):
                self._cat_pai_combo["values"] = new_cats
        except Exception:
            pass

    def _refresh_cat_adv_combos(self):
        try:
            unique_cats = getattr(self, "_unique_categories", [])
            subcat_cats = getattr(self, "_subcat_categories", [])
            subsubcat_cats = getattr(self, "_massive_subsubcat_categories", [])
            if hasattr(self, "_adv_cat_m1_combo"):
                self._adv_cat_m1_combo["values"] = unique_cats
            if hasattr(self, "_adv_cat_m2_combo"):
                self._adv_cat_m2_combo["values"] = unique_cats
            if hasattr(self, "_adv_subcat_m3_combo"):
                self._adv_subcat_m3_combo["values"] = subcat_cats
            if hasattr(self, "_adv_subcat_m4_combo"):
                self._adv_subcat_m4_combo["values"] = subcat_cats + subsubcat_cats
            if hasattr(self, "_adv_cat_combo"):
                self._adv_cat_combo["values"] = unique_cats
            if hasattr(self, "_adv_subcat_combo"):
                self._adv_subcat_combo["values"] = subcat_cats
        except Exception:
            pass

    def _refresh_cat_fornecedor_combo(self):
        """Preenche o dropdown de fornecedor da aba Categorias com os perfis."""
        try:
            profiles = list_profiles()
            if hasattr(self, "_cat_fornecedor_combo"):
                self._cat_fornecedor_combo["values"] = profiles
                if not self._cat_fornecedor_var.get():
                    self._cat_fornecedor_var.set(get_active_profile())
        except Exception:
            pass

    def _on_cat_fornecedor_change(self, _event=None):
        """Muda o perfil ativo quando o usuário escolhe um fornecedor na aba Categorias."""
        name = self._cat_fornecedor_var.get().strip()
        if name:
            self._set_active_profile_global(name)

    def _add_map1_rule(self):
        """Mapeamento 1: Uma categoria única vai para a categoria pai. Junta a categoria e todas as subcategorias e sub-subcategorias (mapping_mode=2)."""
        cat_in = self._adv_cat_m1_var.get().strip() if hasattr(self, "_adv_cat_m1_var") else ""
        parent_cat = self._cat_pai_m1_combo.get().strip() if hasattr(self, "_cat_pai_m1_combo") else ""
        if not cat_in or not parent_cat:
            messagebox.showwarning(translate("Atenção", self.language), translate("Preencha a Categoria e selecione a Categoria Pai de destino.", self.language), parent=self)
            return
        try:
            if add_keyword_rule(cat_in, "", parent_cat, priority=10, mapping_mode=2):
                self._adv_cat_m1_var.set("")
                self._cat_pai_m1_combo.set("")
                self._refresh_adv_rules_list()
                self._filter_categories()
                self._refresh_cat_preview()
                messagebox.showinfo(translate("Guardado", self.language), translate("Regra de Mapeamento 1 adicionada com sucesso.", self.language), parent=self)
            else:
                messagebox.showerror(translate("Erro", self.language), translate("Não foi possível guardar a regra.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _add_map2_rule(self):
        """Mapeamento 2: Todas as subcategorias são agrupadas numa categoria pai. Junta todas as subcategorias diretamente numa categoria pai sem a categoria (mapping_mode=1)."""
        cat_in = self._adv_cat_m2_var.get().strip() if hasattr(self, "_adv_cat_m2_var") else ""
        parent_cat = self._cat_pai_m2_combo.get().strip() if hasattr(self, "_cat_pai_m2_combo") else ""
        if not cat_in or not parent_cat:
            messagebox.showwarning(translate("Atenção", self.language), translate("Preencha a Categoria e selecione a Categoria Pai de destino.", self.language), parent=self)
            return
        try:
            if add_keyword_rule(cat_in, "", parent_cat, priority=10, mapping_mode=1):
                self._adv_cat_m2_var.set("")
                self._cat_pai_m2_combo.set("")
                self._refresh_adv_rules_list()
                self._filter_categories()
                self._refresh_cat_preview()
                messagebox.showinfo(translate("Guardado", self.language), translate("Regra de Mapeamento 2 adicionada com sucesso.", self.language), parent=self)
            else:
                messagebox.showerror(translate("Erro", self.language), translate("Não foi possível guardar a regra.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _add_map3_rule(self):
        """Mapeamento 3: Uma subcategoria única vai para a categoria pai. Uma só linha da subcategoria escolhida vai para a categoria pai (mapping_mode=3)."""
        subcat_in = self._adv_subcat_m3_var.get().strip() if hasattr(self, "_adv_subcat_m3_var") else ""
        parent_cat = self._cat_pai_m3_combo.get().strip() if hasattr(self, "_cat_pai_m3_combo") else ""
        if not subcat_in or not parent_cat:
            messagebox.showwarning(translate("Atenção", self.language), translate("Preencha a Subcategoria e selecione a Categoria Pai de destino.", self.language), parent=self)
            return
        try:
            if add_keyword_rule("", subcat_in, parent_cat, priority=10, mapping_mode=3):
                self._adv_subcat_m3_var.set("")
                self._cat_pai_m3_combo.set("")
                self._refresh_adv_rules_list()
                self._filter_categories()
                self._refresh_cat_preview()
                messagebox.showinfo(translate("Guardado", self.language), translate("Regra de Mapeamento 3 adicionada com sucesso.", self.language), parent=self)
            else:
                messagebox.showerror(translate("Erro", self.language), translate("Não foi possível guardar a regra.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _add_map4_rule(self):
        """Mapeamento 4: Uma sub-subcategoria única vai para a subcategoria pai (mapping_mode=4)."""
        subcat_in = self._adv_subcat_m4_var.get().strip() if hasattr(self, "_adv_subcat_m4_var") else ""
        parent_cat = self._cat_pai_m4_combo.get().strip() if hasattr(self, "_cat_pai_m4_combo") else ""
        if not subcat_in or not parent_cat:
            messagebox.showwarning(translate("Atenção", self.language), translate("Preencha a Subcategoria e selecione a Subcategoria Pai de destino.", self.language), parent=self)
            return
        try:
            if add_keyword_rule("", subcat_in, parent_cat, priority=10, mapping_mode=4):
                self._adv_subcat_m4_var.set("")
                self._cat_pai_m4_combo.set("")
                self._refresh_adv_rules_list()
                self._filter_categories()
                self._refresh_cat_preview()
                messagebox.showinfo(translate("Guardado", self.language), translate("Regra de Mapeamento 4 adicionada com sucesso.", self.language), parent=self)
            else:
                messagebox.showerror(translate("Erro", self.language), translate("Não foi possível guardar a regra.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _refresh_cat_preview(self):
        """Atualiza a pré-visualização do ficheiro convertido com as regras aplicadas na aba Categorias I."""
        if not hasattr(self, "_cat_preview_tree"):
            return
        for item in self._cat_preview_tree.get_children():
            self._cat_preview_tree.delete(item)

        filepath = getattr(self, "_last_loaded_filepath", None)
        if not filepath or not os.path.isfile(filepath):
            if hasattr(self, "path_var") and self.path_var.get() and os.path.isfile(self.path_var.get().strip()):
                filepath = self.path_var.get().strip()
            elif hasattr(self, "fornecedor_var") and self.fornecedor_var.get() and os.path.isfile(self.fornecedor_var.get().strip()):
                filepath = self.fornecedor_var.get().strip()
        if filepath and os.path.isfile(filepath):
            self._last_loaded_filepath = filepath

        rows = []
        if filepath and os.path.isfile(filepath):
            try:
                _, rows = _read_csv_any_delimiter(filepath)
            except Exception:
                pass

        if not rows:
            ex_dir = Path(__file__).parent.parent / "csv_examples"
            if ex_dir.exists():
                csvs = list(ex_dir.glob("*.csv"))
                if csvs:
                    try:
                        _, rows = _read_csv_any_delimiter(str(csvs[0]))
                    except Exception:
                        pass

        if rows:
            mapping = load_field_mapping()
            compiled_rules = get_compiled_keyword_rules()
            conv_cols = ["Name", "Categories"]
            for row in rows[:30]:
                try:
                    conv = convert_row(row, mapping, compiled_rules=compiled_rules)
                    vals = [str(conv.get(c, "")) for c in conv_cols]
                    self._cat_preview_tree.insert("", "end", values=vals)
                except Exception:
                    pass

    def _remove_all_advanced_keyword_rules(self):
        """Remove todas as regras de mapeamento avançado de uma vez."""
        rules = get_keyword_rules()
        if not rules:
            messagebox.showinfo(translate("Informação", self.language), translate("Não há regras avançadas para remover.", self.language), parent=self)
            return
        if messagebox.askyesno(translate("Apagar Tudo", self.language), translate("Tem a certeza que deseja apagar TODAS as regras de mapeamento?", self.language), parent=self):
            from core.field_mapping import set_keyword_rules
            set_keyword_rules([])
            self._refresh_adv_rules_list()
            self._filter_categories()
            self._refresh_cat_preview()
            messagebox.showinfo(translate("Guardado", self.language), translate("Todas as regras de mapeamento foram removidas.", self.language), parent=self)

    def _add_advanced_keyword_rule(self):
        """Adiciona uma regra de mapeamento avançado (legacy - usa Cat.: + Subcat.: + Pai:)."""
        cat_in = self._adv_cat_var.get().strip()
        subcat_in = self._adv_subcat_var.get().strip()
        parent_cat = self._cat_pai_combo.get().strip() if hasattr(self, "_cat_pai_combo") else ""
        if not cat_in or not parent_cat:
            messagebox.showwarning(translate("Atenção", self.language), translate("Preencha a Categoria e selecione a Categoria Pai de destino.", self.language), parent=self)
            return
        try:
            if add_keyword_rule(cat_in, subcat_in, parent_cat, priority=10):
                self._adv_cat_var.set("")
                self._adv_subcat_var.set("")
                self._cat_pai_combo.set("") if hasattr(self, "_cat_pai_combo") else None
                self._refresh_adv_rules_list()
                self._filter_categories()
                messagebox.showinfo(translate("Guardado", self.language), translate("Regra avançada adicionada com sucesso.", self.language), parent=self)
            else:
                messagebox.showerror(translate("Erro", self.language), translate("Não foi possível guardar a regra.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _refresh_adv_rules_list(self):
        """Preenche a lista de regras avançadas (maior prioridade primeiro)."""
        try:
            rules = get_keyword_rules()
            if hasattr(self, "_adv_rules_listbox"):
                self._adv_rules_listbox.delete(0, tk.END)
                if rules:
                    for r in rules:
                        if "keywords" in r:
                            kws = ", ".join(r.get("keywords", []))
                            self._adv_rules_listbox.insert(tk.END, f"(P{r.get('priority', 0)}) [Legado] {kws} -> {r.get('parent_category', '')}")
                        else:
                            c = r.get("category", "")
                            s = r.get("subcategory", "")
                            p = r.get("parent_category", "")
                            priority = r.get("priority", 0)
                            mode = int(r.get("mapping_mode", 2))
                            map_num = "1" if mode == 2 else ("2" if mode == 1 else "3")
                            if mode == 3:
                                source_cat = s if s else c
                            else:
                                source_cat = c + (f" > {s}" if s else "")
                            self._adv_rules_listbox.insert(tk.END, f"(P{priority}) Map {map_num}: ({source_cat}) > {p}")
                else:
                    self._adv_rules_listbox.insert(tk.END, "(Nenhuma regra avançada configurada)")
        except Exception:
            pass

    def _remove_advanced_keyword_rule(self):
        """Remove a regra selecionada na lista de regras avançadas (aba Categorias)."""
        rules = get_keyword_rules()
        if not rules:
            messagebox.showinfo(translate("Informação", self.language), translate("Não há regras para remover.", self.language), parent=self)
            return
        sel = self._adv_rules_listbox.curselection()
        if sel:
            index = sel[0]
            if index < len(rules):
                r = rules[index]
                if "keywords" in r:
                    desc = ", ".join(r.get("keywords", []))
                else:
                    c = r.get("category", "")
                    s = r.get("subcategory", "")
                    p = r.get("parent_category", "")
                    priority = r.get("priority", 0)
                    mode = int(r.get("mapping_mode", 2))
                    map_num = "1" if mode == 2 else ("2" if mode == 1 else "3")
                    if mode == 3:
                        source_cat = s if s else c
                    else:
                        source_cat = c + (f" > {s}" if s else "")
                    desc = f"(P{priority}) Map {map_num}: ({source_cat}) > {p}"
                if messagebox.askyesno("Remover Regra", f"Remover a regra:\n'{desc}'?", parent=self):
                    remove_keyword_rule(index)
                    self._refresh_adv_rules_list()
                    # A categoria deixa de estar mapeada: volta a aparecer na coluna 1.
                    self._filter_categories()
                    self._refresh_cat_preview()
            return
        messagebox.showwarning(translate("Atenção", self.language), translate("Selecione uma regra na lista para remover.", self.language), parent=self)

    def _refresh_lic_status_label(self):
        """Atualiza o rótulo de status da licença na aba Sobre."""
        try:
            from core.license_manager import load_license_state
            state = load_license_state()
            method = state.get("activation_method", "")
            email = state.get("activation_email", "")
            tier = state.get("activation_tier", "")
            key = state.get("activation_key", "")

            if method == "account" and email:
                tier_txt = f" ({tier})" if tier else ""
                self._lic_status_var.set(f"Licença ativa via conta online: {email}{tier_txt}")
                self._lic_status_label.config(fg=BLUE_700)
            elif key:
                self._lic_status_var.set("Licença ativa via código de ativação")
                self._lic_status_label.config(fg=BLUE_700)
            else:
                self._lic_status_var.set("Nenhuma licença ativa. Clique em 'Gerenciar Licença' para ativar.")
                self._lic_status_label.config(fg=GRAY_600)
        except Exception:
            self._lic_status_var.set("Não foi possível carregar o status da licença.")
            self._lic_status_label.config(fg=ERROR_FG)

    def _build_tab_destaques(self):
        """Constrói a aba 'Destaques'."""
        frm = ttk.Frame(self.tab_destaques, padding=6)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Mapeamento", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 6))

        hb_header_row = ttk.Frame(frm)
        hb_header_row.pack(fill="x", pady=(0, 8))
        ttk.Label(hb_header_row, text="Crie categorias pai para Destaques", font=("Segoe UI", 9), foreground=GRAY_600).pack(side="left")
        ttk.Label(hb_header_row, text="  Fornecedor:", font=("Segoe UI", 9)).pack(side="left", padx=(10, 4))
        self._hb_fornecedor_var = tk.StringVar(value=get_active_profile())
        self._hb_fornecedor_combo = ttk.Combobox(hb_header_row, textvariable=self._hb_fornecedor_var, state="readonly", width=24)
        self._hb_fornecedor_combo.pack(side="left")
        self._hb_fornecedor_combo.bind("<<ComboboxSelected>>", self._on_hb_fornecedor_change)
        self._refresh_hb_fornecedor_combo()

        hb_settings = get_highlights_brands_settings()
        self._hb_new_listbox = self._build_dynamic_list(
            parent=frm,
            label="Categorias Pai de Destaques",
            values=hb_settings.get("new_categories", []),
            add_command=self._add_hb_new_item,
            remove_command=self._remove_hb_new_item,
        )

        self._hb_use_parent_var = tk.BooleanVar(value=True)

        ttk.Button(frm, text="Guardar todas as configurações de Destaques", command=self._save_highlights_brands_settings, width=45).pack(anchor="w", pady=(4, 0))

        # ---- Mapeamento Avançado (regras por Categoria e Subcategoria) ----
        ttk.Separator(frm, orient="horizontal").pack(fill="x", pady=(10, 6))
        ttk.Label(frm, text="Mapeamento Avançado — regras por Categoria e Subcategoria", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
        ttk.Label(frm, text="Associe automaticamente produtos a uma categoria pai de destaques com base na Categoria e Subcategoria do fornecedor.", font=("Segoe UI", 8), foreground=GRAY_600).pack(anchor="w", pady=(0, 2))
        hb_adv_row = ttk.Frame(frm)
        hb_adv_row.pack(fill="x", pady=2)
        ttk.Label(hb_adv_row, text="Cat.:").pack(side="left", padx=(0, 2))
        self._hb_adv_cat_var = tk.StringVar()
        self._hb_adv_cat_combo = ttk.Combobox(hb_adv_row, textvariable=self._hb_adv_cat_var)
        self._hb_adv_cat_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Label(hb_adv_row, text="Subcat.:").pack(side="left", padx=(4, 2))
        self._hb_adv_subcat_var = tk.StringVar()
        self._hb_adv_subcat_combo = ttk.Combobox(hb_adv_row, textvariable=self._hb_adv_subcat_var)
        self._hb_adv_subcat_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Label(hb_adv_row, text="Pai:").pack(side="left", padx=(4, 2))
        self._hb_pai_combo = ttk.Combobox(hb_adv_row, state="readonly")
        self._hb_pai_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(hb_adv_row, text="Adicionar Regra", command=self._hb_add_advanced_keyword_rule, width=14).pack(side="left", padx=(0, 4))
        ttk.Button(hb_adv_row, text="Remover Regra", command=self._hb_remove_advanced_keyword_rule, width=14).pack(side="left")
        self._refresh_hb_pai_combo()

        ttk.Label(frm, text="Regras configuradas (mais recente = maior prioridade) — selecione para remover:", font=("Segoe UI", 9), foreground=GRAY_600).pack(anchor="w", pady=(6, 2))
        hb_adv_frame = ttk.Frame(frm)
        hb_adv_frame.pack(fill="both", expand=True)
        self._hb_adv_rules_listbox = tk.Listbox(hb_adv_frame, height=6, relief="sunken", bg=GRAY_100, font=("Consolas", 8), selectmode="single")
        hb_adv_scroll = ttk.Scrollbar(hb_adv_frame, orient="vertical", command=self._hb_adv_rules_listbox.yview)
        self._hb_adv_rules_listbox.configure(yscrollcommand=hb_adv_scroll.set)
        self._hb_adv_rules_listbox.pack(side="left", fill="both", expand=True)
        hb_adv_scroll.pack(side="right", fill="y")
        self._hb_adv_rules_listbox.bind("<Double-Button-1>", lambda e: self._hb_remove_advanced_keyword_rule())
        self._refresh_hb_adv_rules_list()

        ttk.Separator(frm, orient="horizontal").pack(fill="x", pady=(10, 6))

        # Listagem em duas colunas: Categorias Únicas e Categorias e Subcategorias
        hb_lists_container = ttk.Frame(frm)
        hb_lists_container.pack(fill="both", expand=True, pady=(2, 0))
        hb_lists_container.columnconfigure(0, weight=1)
        hb_lists_container.columnconfigure(1, weight=1)
        hb_lists_container.rowconfigure(0, weight=1)

        # Coluna 1: Categorias Únicas
        hb_col1_frame = ttk.Frame(hb_lists_container)
        hb_col1_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        self._hb_unique_title_var = tk.StringVar(value="CATEGORIAS ÚNICAS (0)")
        ttk.Label(hb_col1_frame, textvariable=self._hb_unique_title_var, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))

        hb_c1_box = ttk.Frame(hb_col1_frame)
        hb_c1_box.pack(fill="both", expand=True)
        self._hb_unique_text = tk.Text(hb_c1_box, height=12, relief="sunken", bg=GRAY_100, font=("Consolas", 8), wrap="none")
        hb_c1_scroll = ttk.Scrollbar(hb_c1_box, orient="vertical", command=self._hb_unique_text.yview)
        self._hb_unique_text.configure(yscrollcommand=hb_c1_scroll.set)
        self._hb_unique_text.pack(side="left", fill="both", expand=True)
        hb_c1_scroll.pack(side="right", fill="y")
        self._hb_unique_text.config(state="disabled")

        # Coluna 2: Categorias e Subcategorias
        hb_col2_frame = ttk.Frame(hb_lists_container)
        hb_col2_frame.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        self._hb_subcat_title_var = tk.StringVar(value="CATEGORIAS E SUBCATEGORIAS (0)")
        ttk.Label(hb_col2_frame, textvariable=self._hb_subcat_title_var, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))

        hb_c2_box = ttk.Frame(hb_col2_frame)
        hb_c2_box.pack(fill="both", expand=True)
        self._hb_subcat_text = tk.Text(hb_c2_box, height=12, relief="sunken", bg=GRAY_100, font=("Consolas", 8), wrap="none")
        hb_c2_scroll = ttk.Scrollbar(hb_c2_box, orient="vertical", command=self._hb_subcat_text.yview)
        self._hb_subcat_text.configure(yscrollcommand=hb_c2_scroll.set)
        self._hb_subcat_text.pack(side="left", fill="both", expand=True)
        hb_c2_scroll.pack(side="right", fill="y")
        self._hb_subcat_text.config(state="disabled")

        hb_search_row = ttk.Frame(frm)
        hb_search_row.pack(fill="x", pady=(6, 4))
        ttk.Label(hb_search_row, text="🔍 Pesquisar:").pack(side="left", padx=(0, 4))
        self._hb_search_var = tk.StringVar()
        self._hb_search_var.trace_add("write", lambda *args: self._hb_filter_categories())
        ttk.Entry(hb_search_row, textvariable=self._hb_search_var, width=28).pack(side="left", padx=(0, 8))
        ttk.Button(hb_search_row, text="🔄 Recarregar", command=self._reload_categories, width=14).pack(side="left")

    def _build_tab_marcas(self):
        """Constrói a aba 'Marcas' com mapeamento avançado por Marca, Categoria e Subcategoria."""
        frm = ttk.Frame(self.tab_marcas, padding=6)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Mapeamento", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 6))

        brand_header_row = ttk.Frame(frm)
        brand_header_row.pack(fill="x", pady=(0, 8))
        ttk.Label(brand_header_row, text="Crie categorias pai para agrupar as marcas e produtos", font=("Segoe UI", 9), foreground=GRAY_600).pack(side="left")
        ttk.Label(brand_header_row, text="  Fornecedor:", font=("Segoe UI", 9)).pack(side="left", padx=(10, 4))
        self._brand_fornecedor_var = tk.StringVar(value=get_active_profile())
        self._brand_fornecedor_combo = ttk.Combobox(brand_header_row, textvariable=self._brand_fornecedor_var, state="readonly", width=24)
        self._brand_fornecedor_combo.pack(side="left")
        self._brand_fornecedor_combo.bind("<<ComboboxSelected>>", self._on_brand_fornecedor_change)
        self._refresh_brand_fornecedor_combo()

        brand_settings = get_highlights_brands_settings()
        self._brand_new_listbox = self._build_dynamic_list(
            parent=frm,
            label="Categorias Pai de Marcas",
            values=brand_settings.get("new_categories", []),
            add_command=self._add_brand_new_item,
            remove_command=self._remove_brand_new_item,
        )

        ttk.Button(frm, text="Guardar todas as configurações de Marcas", command=self._save_brand_settings, width=45).pack(anchor="w", pady=(4, 0))

        # ---- Mapeamento Avançado (regras por Marca, Categoria e Subcategoria) ----
        ttk.Separator(frm, orient="horizontal").pack(fill="x", pady=(10, 6))
        ttk.Label(frm, text="Mapeamento Avançado — Regras por Marca de produto.", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
        ttk.Label(frm, text="Associe automaticamente produtos a uma categoria pai com base na Marca, Categoria e Subcategoria originais do fornecedor.", font=("Segoe UI", 8), foreground=GRAY_600).pack(anchor="w", pady=(0, 2))

        brand_adv_row = ttk.Frame(frm)
        brand_adv_row.pack(fill="x", pady=2)
        ttk.Label(brand_adv_row, text="Marca:").pack(side="left", padx=(0, 2))
        self._brand_adv_marca_var = tk.StringVar()
        self._brand_adv_marca_combo = ttk.Combobox(brand_adv_row, textvariable=self._brand_adv_marca_var)
        self._brand_adv_marca_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Label(brand_adv_row, text="Cat.:").pack(side="left", padx=(4, 2))
        self._brand_adv_cat_var = tk.StringVar()
        self._brand_adv_cat_combo = ttk.Combobox(brand_adv_row, textvariable=self._brand_adv_cat_var)
        self._brand_adv_cat_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Label(brand_adv_row, text="Subcat.:").pack(side="left", padx=(4, 2))
        self._brand_adv_subcat_var = tk.StringVar()
        self._brand_adv_subcat_combo = ttk.Combobox(brand_adv_row, textvariable=self._brand_adv_subcat_var)
        self._brand_adv_subcat_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Label(brand_adv_row, text="Pai:").pack(side="left", padx=(4, 2))
        self._brand_pai_combo = ttk.Combobox(brand_adv_row, state="readonly")
        self._brand_pai_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(brand_adv_row, text="Adicionar Regra", command=self._brand_add_advanced_rule, width=14).pack(side="left", padx=(0, 4))
        ttk.Button(brand_adv_row, text="Remover Regra", command=self._brand_remove_advanced_rule, width=14).pack(side="left")
        self._refresh_brand_pai_combo()

        ttk.Label(frm, text="Regras configuradas (mais recente = maior prioridade) — selecione para remover:", font=("Segoe UI", 9), foreground=GRAY_600).pack(anchor="w", pady=(6, 2))
        brand_adv_frame = ttk.Frame(frm)
        brand_adv_frame.pack(fill="both", expand=True)
        self._brand_adv_rules_listbox = tk.Listbox(brand_adv_frame, height=5, relief="sunken", bg=GRAY_100, font=("Consolas", 8), selectmode="single")
        brand_adv_scroll = ttk.Scrollbar(brand_adv_frame, orient="vertical", command=self._brand_adv_rules_listbox.yview)
        self._brand_adv_rules_listbox.configure(yscrollcommand=brand_adv_scroll.set)
        self._brand_adv_rules_listbox.pack(side="left", fill="both", expand=True)
        brand_adv_scroll.pack(side="right", fill="y")
        self._brand_adv_rules_listbox.bind("<Double-Button-1>", lambda e: self._brand_remove_advanced_rule())
        self._refresh_brand_adv_rules_list()

        ttk.Separator(frm, orient="horizontal").pack(fill="x", pady=(10, 6))

        # Listagem em duas colunas: Marcas únicas e Marcas Categorias/subcategorias
        brand_lists_container = ttk.Frame(frm)
        brand_lists_container.pack(fill="both", expand=True, pady=(2, 0))
        brand_lists_container.columnconfigure(0, weight=1)
        brand_lists_container.columnconfigure(1, weight=1)
        brand_lists_container.rowconfigure(0, weight=1)

        # Coluna 1: Marcas únicas
        brand_col1_frame = ttk.Frame(brand_lists_container)
        brand_col1_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        self._brand_unique_title_var = tk.StringVar(value="MARCAS ÚNICAS (0)")
        ttk.Label(brand_col1_frame, textvariable=self._brand_unique_title_var, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))

        bc1_box = ttk.Frame(brand_col1_frame)
        bc1_box.pack(fill="both", expand=True)
        self._brand_unique_text = tk.Text(bc1_box, height=5, relief="sunken", bg=GRAY_100, font=("Consolas", 8), wrap="none")
        bc1_scroll = ttk.Scrollbar(bc1_box, orient="vertical", command=self._brand_unique_text.yview)
        self._brand_unique_text.configure(yscrollcommand=bc1_scroll.set)
        self._brand_unique_text.pack(side="left", fill="both", expand=True)
        bc1_scroll.pack(side="right", fill="y")
        self._brand_unique_text.config(state="disabled")

        # Coluna 2: Marcas Categorias/subcategorias
        brand_col2_frame = ttk.Frame(brand_lists_container)
        brand_col2_frame.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        self._brand_subcat_title_var = tk.StringVar(value="MARCAS CATEGORIAS E SUBCATEGORIAS (0)")
        ttk.Label(brand_col2_frame, textvariable=self._brand_subcat_title_var, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))

        bc2_box = ttk.Frame(brand_col2_frame)
        bc2_box.pack(fill="both", expand=True)
        self._brand_subcat_text = tk.Text(bc2_box, height=5, relief="sunken", bg=GRAY_100, font=("Consolas", 8), wrap="none")
        bc2_scroll = ttk.Scrollbar(bc2_box, orient="vertical", command=self._brand_subcat_text.yview)
        self._brand_subcat_text.configure(yscrollcommand=bc2_scroll.set)
        self._brand_subcat_text.pack(side="left", fill="both", expand=True)
        bc2_scroll.pack(side="right", fill="y")
        self._brand_subcat_text.config(state="disabled")

        brand_search_row = ttk.Frame(frm)
        brand_search_row.pack(fill="x", pady=(6, 4))
        ttk.Label(brand_search_row, text="🔍 Pesquisar:").pack(side="left", padx=(0, 4))
        self._brand_search_var = tk.StringVar()
        self._brand_search_var.trace_add("write", lambda *args: self._brand_filter_categories())
        ttk.Entry(brand_search_row, textvariable=self._brand_search_var, width=28).pack(side="left", padx=(0, 8))
        ttk.Button(brand_search_row, text="🔄 Recarregar", command=self._reload_categories, width=12).pack(side="left")

    def _save_highlights_brands_settings(self):
        try:
            new_cats = self._get_listbox_values(self._hb_new_listbox)
            set_highlights_brands_settings(
                new_categories=new_cats,
                apply_to_all=False,
                selected_prefix="",
                use_parent=True,
            )
        except Exception:
            pass
        self._refresh_hb_pai_combo()

    def _add_hb_new_item(self):
        """Adiciona um item à lista dinâmica de categorias pai de destaques."""
        if not hasattr(self, "_hb_new_listbox"):
            return
        value = self._hb_new_listbox._entry_var.get().strip()
        if not value:
            return
        self._hb_new_listbox._listbox.insert(tk.END, value)
        self._hb_new_listbox._entry_var.set("")
        self._save_highlights_brands_settings()

    def _remove_hb_new_item(self, listbox):
        """Remove o item selecionado da lista dinâmica de categorias pai de destaques."""
        selection = listbox.curselection()
        if selection:
            listbox.delete(selection[0])
            self._save_highlights_brands_settings()

    def _refresh_hb_pai_combo(self):
        try:
            hb_settings = get_highlights_brands_settings()
            new_cats = [c.strip() for c in hb_settings.get("new_categories", []) if c.strip()]
            if hasattr(self, "_hb_pai_combo"):
                self._hb_pai_combo["values"] = new_cats
        except Exception:
            pass

    def _refresh_hb_adv_combos(self):
        try:
            if hasattr(self, "_hb_adv_cat_combo"):
                self._hb_adv_cat_combo["values"] = getattr(self, "_unique_categories", [])
            if hasattr(self, "_hb_adv_subcat_combo"):
                self._hb_adv_subcat_combo["values"] = getattr(self, "_subcat_categories", [])
        except Exception:
            pass

    def _refresh_hb_fornecedor_combo(self):
        try:
            profiles = list_profiles()
            if hasattr(self, "_hb_fornecedor_combo"):
                self._hb_fornecedor_combo["values"] = profiles
                active = get_active_profile()
                if active not in profiles:
                    active = profiles[0] if profiles else ""
                self._hb_fornecedor_var.set(active)
        except Exception:
            pass

    def _on_hb_fornecedor_change(self, _event=None):
        name = self._hb_fornecedor_var.get().strip()
        if name:
            self._set_active_profile_global(name)

    def _hb_add_advanced_keyword_rule(self):
        cat_in = self._hb_adv_cat_var.get().strip()
        subcat_in = self._hb_adv_subcat_var.get().strip()
        parent_cat = self._hb_pai_combo.get().strip()
        if not cat_in or not parent_cat:
            messagebox.showwarning(translate("Atenção", self.language), translate("Preencha a Categoria e selecione a Categoria Pai de destino.", self.language), parent=self)
            return
        try:
            if add_highlights_brands_keyword_rule(cat_in, subcat_in, parent_cat, priority=10):
                self._hb_adv_cat_var.set("")
                self._hb_adv_subcat_var.set("")
                self._refresh_hb_adv_rules_list()
                messagebox.showinfo(translate("Guardado", self.language), translate("Regra avançada adicionada com sucesso.", self.language), parent=self)
            else:
                messagebox.showerror(translate("Erro", self.language), translate("Não foi possível guardar a regra.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _refresh_hb_adv_rules_list(self):
        try:
            rules = get_highlights_brands_keyword_rules()
            if hasattr(self, "_hb_adv_rules_listbox"):
                self._hb_adv_rules_listbox.delete(0, tk.END)
                if rules:
                    for r in rules:
                        if "keywords" in r:
                            kws = ", ".join(r.get("keywords", []))
                            self._hb_adv_rules_listbox.insert(tk.END, f"[P{r.get('priority', 0)}] [Legado] {kws} -> {r.get('parent_category', '')}")
                        else:
                            c = r.get("category", "")
                            s = r.get("subcategory", "")
                            p = r.get("parent_category", "")
                            sub_txt = f" > {s}" if s else " (Todas subcats)"
                            self._hb_adv_rules_listbox.insert(tk.END, f"[P{r.get('priority', 0)}] Cat: {c}{sub_txt} -> {p}")
                else:
                    self._hb_adv_rules_listbox.insert(tk.END, "(Nenhuma regra avançada configurada)")
        except Exception:
            pass

    def _hb_remove_advanced_keyword_rule(self):
        rules = get_highlights_brands_keyword_rules()
        if not rules:
            messagebox.showinfo(translate("Informação", self.language), translate("Não há regras para remover.", self.language), parent=self)
            return
        sel = self._hb_adv_rules_listbox.curselection()
        if sel:
            index = sel[0]
            if index < len(rules):
                r = rules[index]
                if "keywords" in r:
                    desc = ", ".join(r.get("keywords", []))
                else:
                    desc = f"Cat: {r.get('category','')}" + (f" > {r.get('subcategory','')}" if r.get('subcategory','') else "")
                cat = r.get("parent_category", "")
                if messagebox.askyesno("Remover Regra", f"Remover a regra:\n'{desc} → {cat}'?", parent=self):
                    remove_highlights_brands_keyword_rule(index)
                    self._refresh_hb_adv_rules_list()
            return
        messagebox.showwarning(translate("Atenção", self.language), translate("Selecione uma regra na lista para remover.", self.language), parent=self)

    def _refresh_brand_pai_combo(self):
        try:
            values = get_all_category_destinations()
            if hasattr(self, "_brand_pai_combo"):
                self._brand_pai_combo["values"] = values
        except Exception:
            pass

    def _refresh_brand_adv_combos(self):
        try:
            if hasattr(self, "_brand_adv_marca_combo"):
                self._brand_adv_marca_combo["values"] = getattr(self, "_unique_brands", [])
            if hasattr(self, "_brand_adv_cat_combo"):
                self._brand_adv_cat_combo["values"] = getattr(self, "_unique_categories", [])
            if hasattr(self, "_brand_adv_subcat_combo"):
                self._brand_adv_subcat_combo["values"] = getattr(self, "_subcat_categories", [])
        except Exception:
            pass

    def _refresh_brand_fornecedor_combo(self):
        try:
            profiles = list_profiles()
            if hasattr(self, "_brand_fornecedor_combo"):
                self._brand_fornecedor_combo["values"] = profiles
                active = get_active_profile()
                if active not in profiles:
                    active = profiles[0] if profiles else ""
                self._brand_fornecedor_var.set(active)
        except Exception:
            pass

    def _on_brand_fornecedor_change(self, _event=None):
        name = self._brand_fornecedor_var.get().strip()
        if name:
            self._set_active_profile_global(name)

    def _save_brand_settings(self):
        try:
            new_cats = self._get_listbox_values(self._brand_new_listbox)
            set_highlights_brands_settings(
                new_categories=new_cats,
                apply_to_all=False,
                selected_prefix="",
                use_parent=True,
            )
        except Exception:
            pass
        self._refresh_brand_pai_combo()

    def _add_brand_new_item(self):
        """Adiciona um item à lista dinâmica de categorias pai de marcas."""
        if not hasattr(self, "_brand_new_listbox"):
            return
        value = self._brand_new_listbox._entry_var.get().strip()
        if not value:
            return
        self._brand_new_listbox._listbox.insert(tk.END, value)
        self._brand_new_listbox._entry_var.set("")
        self._save_brand_settings()

    def _remove_brand_new_item(self, listbox):
        """Remove o item selecionado da lista dinâmica de categorias pai de marcas."""
        selection = listbox.curselection()
        if selection:
            listbox.delete(selection[0])
            self._save_brand_settings()

    def _brand_add_advanced_rule(self):
        marca = self._brand_adv_marca_var.get().strip()
        cat = self._brand_adv_cat_var.get().strip()
        subcat = self._brand_adv_subcat_var.get().strip()
        parent_cat = self._brand_pai_combo.get().strip()
        if not marca or not parent_cat:
            messagebox.showwarning(translate("Atenção", self.language), translate("Preencha a Marca e selecione a Categoria Pai de destino.", self.language), parent=self)
            return
        try:
            if add_brands_keyword_rule(marca, cat, subcat, parent_cat, priority=10):
                self._brand_adv_marca_var.set("")
                self._brand_adv_cat_var.set("")
                self._brand_adv_subcat_var.set("")
                self._refresh_brand_adv_rules_list()
                messagebox.showinfo(translate("Guardado", self.language), translate("Regra de marca avançada adicionada com sucesso.", self.language), parent=self)
            else:
                messagebox.showerror(translate("Erro", self.language), translate("Não foi possível guardar a regra de marca.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _refresh_brand_adv_rules_list(self):
        try:
            rules = get_brands_keyword_rules()
            if hasattr(self, "_brand_adv_rules_listbox"):
                self._brand_adv_rules_listbox.delete(0, tk.END)
                if rules:
                    for r in rules:
                        m = r.get("marca", "")
                        c = r.get("category", "")
                        s = r.get("subcategory", "")
                        p = r.get("parent_category", "")
                        m_str = f"Marca: {m}" if m else "Marca: (Qualquer)"
                        c_str = f"Cat: {c}" if c else "Cat: (Todas)"
                        s_str = f"Subcat: {s}" if s else "Subcat: (Todas)"
                        self._brand_adv_rules_listbox.insert(tk.END, f"[P{r.get('priority', 0)}] {m_str} | {c_str} | {s_str} -> {p}")
                else:
                    self._brand_adv_rules_listbox.insert(tk.END, "(Nenhuma regra de marca avançada configurada)")
        except Exception:
            pass

    def _brand_remove_advanced_rule(self):
        rules = get_brands_keyword_rules()
        if not rules:
            messagebox.showinfo(translate("Informação", self.language), translate("Não há regras de marca para remover.", self.language), parent=self)
            return
        sel = self._brand_adv_rules_listbox.curselection()
        if sel:
            index = sel[0]
            if index < len(rules):
                r = rules[index]
                desc = f"Marca: {r.get('marca','')}" + (f", Cat: {r.get('category','')}" if r.get('category','') else "") + (f" > {r.get('subcategory','')}" if r.get('subcategory','') else "")
                cat = r.get("parent_category", "")
                if messagebox.askyesno("Remover Regra", f"Remover a regra de marca:\n'{desc} → {cat}'?", parent=self):
                    remove_brands_keyword_rule(index)
                    self._refresh_brand_adv_rules_list()
            return
        messagebox.showwarning(translate("Atenção", self.language), translate("Selecione uma regra na lista para remover.", self.language), parent=self)

    def _build_tab_sku_prefix(self):
        """Constrói a aba 'Prefixo SKU' — prefixo de 3 letras + traço por fornecedor."""
        frm = ttk.Frame(self.tab_sku_prefix, padding=12)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Prefixo SKU", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(0, 8))
        ttk.Label(
            frm,
            text=(
                "O prefixo SKU é usado para certificar quem é o fornecedor dos produtos numa venda, "
                "quando há mais de 1 fornecedor e a encomenda pode ter produtos de vários fornecedores.\n\n"
                "Formato: 3 letras e um traço (ex: VIP-). O prefixo será colocado antes do SKU dos produtos.\n"
                "Cada fornecedor pode ter o seu próprio prefixo."
            ),
            font=("Segoe UI", 9),
            foreground=GRAY_600,
            justify="left",
            wraplength=700,
        ).pack(anchor="w", pady=(0, 12))

        # Linha: Prefixo SKU | Seletor de Fornecedor | Salvar
        row = ttk.Frame(frm)
        row.pack(fill="x", pady=4)
        self._sku_prefix_var = tk.StringVar()
        ttk.Label(row, text="Prefixo SKU:").pack(side="left")
        self._sku_prefix_entry = ttk.Entry(row, textvariable=self._sku_prefix_var, width=12)
        self._sku_prefix_entry.pack(side="left", padx=(6, 12))

        ttk.Label(row, text="Fornecedor:").pack(side="left")
        self._sku_fornecedor_var = tk.StringVar(value=get_active_profile())
        self._sku_fornecedor_combo = ttk.Combobox(row, textvariable=self._sku_fornecedor_var, state="readonly", width=24)
        self._sku_fornecedor_combo.pack(side="left", padx=(6, 12))
        self._sku_fornecedor_combo.bind("<<ComboboxSelected>>", self._on_sku_fornecedor_change)
        self._refresh_sku_fornecedor_combo()

        ttk.Button(row, text="Salvar", command=self._save_sku_prefix, width=10).pack(side="left", padx=(4, 0))

        ttk.Label(
            frm,
            text="Exemplo: SKU '12345' com prefixo 'VIP-' fica 'VIP-12345'.",
            font=("Segoe UI", 8),
            foreground=GRAY_600,
        ).pack(anchor="w", pady=(8, 0))

    def _refresh_sku_fornecedor_combo(self):
        """Preenche o dropdown de fornecedor da aba Prefixo SKU e carrega o prefixo salvo."""
        try:
            profiles = list_profiles()
            if hasattr(self, "_sku_fornecedor_combo"):
                self._sku_fornecedor_combo["values"] = profiles
                active = get_active_profile()
                if active not in profiles:
                    active = profiles[0] if profiles else ""
                self._sku_fornecedor_var.set(active)
                # Carregar o prefixo salvo do fornecedor ativo
                if active and hasattr(self, "_sku_prefix_var"):
                    self._sku_prefix_var.set(get_sku_prefix(active))
        except Exception:
            pass

    def _on_sku_fornecedor_change(self, _event=None):
        """Quando muda o fornecedor na aba Prefixo SKU, recarrega o prefixo desse fornecedor."""
        name = self._sku_fornecedor_var.get().strip()
        if name:
            self._set_active_profile_global(name)

    def _save_sku_prefix(self):
        """Guarda o prefixo SKU para o fornecedor selecionado."""
        prefix = self._sku_prefix_var.get().strip()
        name = self._sku_fornecedor_var.get().strip()
        if not name:
            messagebox.showwarning(translate("Atenção", self.language), translate("Selecione um fornecedor.", self.language), parent=self)
            return
        if not prefix:
            set_sku_prefix("", name)
            messagebox.showinfo(translate("Guardado", self.language), f"{translate('Prefixo SKU removido para', self.language)} '{name}'.", parent=self)
            return
        # Valida: 3 letras + traço (ex: VIP-)
        import re
        if not re.match(r"^[A-Za-z]{3}-$", prefix):
            messagebox.showwarning(translate("Atenção", self.language), translate("O prefixo deve ter 3 letras seguidas de um traço (ex: VIP-).", self.language), parent=self)
            return
        prefix = prefix.upper()
        self._sku_prefix_var.set(prefix)
        if set_sku_prefix(prefix, name):
            messagebox.showinfo(translate("Guardado", self.language), f"{translate('Prefixo SKU guardado para', self.language)} '{name}': '{prefix}'.", parent=self)
        else:
            messagebox.showerror(translate("Erro", self.language), translate("Não foi possível guardar o prefixo SKU.", self.language), parent=self)

    def _build_tab_highlights_brands(self):
        """Constrói a aba 'Destaques e Marcas' — idêntica à aba Categorias."""
        frm = ttk.Frame(self.tab_highlights_brands, padding=6)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Mapeamento", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 6))

        # Linha de instrução com seletor de fornecedor ao lado (igual ao separador Categorias)
        hb_header_row = ttk.Frame(frm)
        hb_header_row.pack(fill="x", pady=(0, 8))
        ttk.Label(hb_header_row, text="Crie categorias pai para agrupar as categorias do fornecedor", font=("Segoe UI", 9), foreground=GRAY_600).pack(side="left")
        ttk.Label(hb_header_row, text="  Fornecedor:", font=("Segoe UI", 9)).pack(side="left", padx=(10, 4))
        self._hb_fornecedor_var = tk.StringVar(value=get_active_profile())
        self._hb_fornecedor_combo = ttk.Combobox(hb_header_row, textvariable=self._hb_fornecedor_var, state="readonly", width=24)
        self._hb_fornecedor_combo.pack(side="left")
        self._hb_fornecedor_combo.bind("<<ComboboxSelected>>", self._on_hb_fornecedor_change)
        self._refresh_hb_fornecedor_combo()

        hb_settings = get_highlights_brands_settings()
        self._hb_new_listbox = self._build_dynamic_list(
            parent=frm,
            label="Categorias Pai de Destaques e Marcas",
            values=hb_settings.get("new_categories", []),
            add_command=self._add_hb_new_item,
            remove_command=self._remove_hb_new_item,
        )

        # Manter hierarquia original está sempre activo (não é configurável pelo utilizador)
        self._hb_use_parent_var = tk.BooleanVar(value=True)

        ttk.Button(frm, text="Guardar todas as configurações de Destaques e Marcas", command=self._save_highlights_brands_settings, width=45).pack(anchor="w", pady=(4, 0))

        # ---- Mapeamento Avançado (regras por Categoria e Subcategoria) ----
        ttk.Separator(frm, orient="horizontal").pack(fill="x", pady=(10, 6))
        ttk.Label(frm, text="Mapeamento Avançado — regras por Categoria e Subcategoria", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
        ttk.Label(frm, text="Associe automaticamente produtos a uma categoria pai de destaques/marcas com base na Categoria e Subcategoria do fornecedor.", font=("Segoe UI", 8), foreground=GRAY_600).pack(anchor="w", pady=(0, 2))
        hb_adv_row = ttk.Frame(frm)
        hb_adv_row.pack(fill="x", pady=2)
        ttk.Label(hb_adv_row, text="Cat.:").pack(side="left", padx=(0, 2))
        self._hb_adv_cat_var = tk.StringVar()
        ttk.Entry(hb_adv_row, textvariable=self._hb_adv_cat_var, width=18).pack(side="left", padx=(0, 4))
        ttk.Label(hb_adv_row, text="Subcat.:").pack(side="left", padx=(4, 2))
        self._hb_adv_subcat_var = tk.StringVar()
        ttk.Entry(hb_adv_row, textvariable=self._hb_adv_subcat_var, width=18).pack(side="left", padx=(0, 4))
        ttk.Label(hb_adv_row, text="Pai:").pack(side="left", padx=(4, 2))
        self._hb_pai_combo = ttk.Combobox(hb_adv_row, state="readonly", width=22)
        self._hb_pai_combo.pack(side="left", padx=(0, 4))
        ttk.Button(hb_adv_row, text="Adicionar Regra", command=self._hb_add_advanced_keyword_rule, width=14).pack(side="left", padx=(0, 4))
        ttk.Button(hb_adv_row, text="Remover Regra", command=self._hb_remove_advanced_keyword_rule, width=14).pack(side="left")
        self._refresh_hb_pai_combo()

        ttk.Label(frm, text="Regras configuradas (mais recente = maior prioridade) — selecione para remover:", font=("Segoe UI", 9), foreground=GRAY_600).pack(anchor="w", pady=(6, 2))
        hb_adv_frame = ttk.Frame(frm)
        hb_adv_frame.pack(fill="both", expand=True)
        self._hb_adv_rules_listbox = tk.Listbox(hb_adv_frame, height=6, relief="sunken", bg=GRAY_100, font=("Consolas", 8), selectmode="single")
        hb_adv_scroll = ttk.Scrollbar(hb_adv_frame, orient="vertical", command=self._hb_adv_rules_listbox.yview)
        self._hb_adv_rules_listbox.configure(yscrollcommand=hb_adv_scroll.set)
        self._hb_adv_rules_listbox.pack(side="left", fill="both", expand=True)
        hb_adv_scroll.pack(side="right", fill="y")
        self._hb_adv_rules_listbox.bind("<Double-Button-1>", lambda e: self._hb_remove_advanced_keyword_rule())
        self._refresh_hb_adv_rules_list()

        ttk.Separator(frm, orient="horizontal").pack(fill="x", pady=(10, 6))

        # Listagem em duas colunas: Categorias Únicas e Categorias e Subcategorias
        hb_lists_container = ttk.Frame(frm)
        hb_lists_container.pack(fill="both", expand=True, pady=(2, 0))
        hb_lists_container.columnconfigure(0, weight=1)
        hb_lists_container.columnconfigure(1, weight=1)
        hb_lists_container.rowconfigure(0, weight=1)

        # Coluna 1: Categorias Únicas
        hb_col1_frame = ttk.Frame(hb_lists_container)
        hb_col1_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        self._hb_unique_title_var = tk.StringVar(value="CATEGORIAS ÚNICAS (0)")
        ttk.Label(hb_col1_frame, textvariable=self._hb_unique_title_var, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))

        hb_c1_box = ttk.Frame(hb_col1_frame)
        hb_c1_box.pack(fill="both", expand=True)
        self._hb_unique_text = tk.Text(hb_c1_box, height=12, relief="sunken", bg=GRAY_100, font=("Consolas", 8), wrap="none")
        hb_c1_scroll = ttk.Scrollbar(hb_c1_box, orient="vertical", command=self._hb_unique_text.yview)
        self._hb_unique_text.configure(yscrollcommand=hb_c1_scroll.set)
        self._hb_unique_text.pack(side="left", fill="both", expand=True)
        hb_c1_scroll.pack(side="right", fill="y")
        self._hb_unique_text.config(state="disabled")

        # Coluna 2: Categorias e Subcategorias
        hb_col2_frame = ttk.Frame(hb_lists_container)
        hb_col2_frame.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        self._hb_subcat_title_var = tk.StringVar(value="CATEGORIAS E SUBCATEGORIAS (0)")
        ttk.Label(hb_col2_frame, textvariable=self._hb_subcat_title_var, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))

        hb_c2_box = ttk.Frame(hb_col2_frame)
        hb_c2_box.pack(fill="both", expand=True)
        self._hb_subcat_text = tk.Text(hb_c2_box, height=12, relief="sunken", bg=GRAY_100, font=("Consolas", 8), wrap="none")
        hb_c2_scroll = ttk.Scrollbar(hb_c2_box, orient="vertical", command=self._hb_subcat_text.yview)
        self._hb_subcat_text.configure(yscrollcommand=hb_c2_scroll.set)
        self._hb_subcat_text.pack(side="left", fill="both", expand=True)
        hb_c2_scroll.pack(side="right", fill="y")
        self._hb_subcat_text.config(state="disabled")

        hb_search_row = ttk.Frame(frm)
        hb_search_row.pack(fill="x", pady=(6, 4))
        ttk.Label(hb_search_row, text="🔍 Pesquisar:").pack(side="left", padx=(0, 4))
        self._hb_search_var = tk.StringVar()
        self._hb_search_var.trace_add("write", lambda *args: self._hb_filter_categories())
        ttk.Entry(hb_search_row, textvariable=self._hb_search_var, width=28).pack(side="left", padx=(0, 8))
        ttk.Button(hb_search_row, text="🔄 Recarregar", command=self._reload_categories, width=14).pack(side="left")

    def _save_highlights_brands_settings(self):
        try:
            new_cats = self._get_listbox_values(self._hb_new_listbox)
            set_highlights_brands_settings(
                new_categories=new_cats,
                apply_to_all=False,
                selected_prefix="",
                use_parent=True,
            )
        except Exception:
            # Guardar silencioso no mapeamento (sem alertas)
            pass
        self._refresh_hb_pai_combo()

    def _refresh_hb_pai_combo(self):
        """Preenche o dropdown com as categorias pai já configuradas e subcategorias pai no fim."""
        try:
            values = get_all_category_destinations()
            if hasattr(self, "_hb_pai_combo"):
                self._hb_pai_combo["values"] = values
        except Exception:
            pass

    def _refresh_hb_fornecedor_combo(self):
        """Preenche o dropdown de fornecedor da aba Destaques e Marcas."""
        try:
            profiles = list_profiles()
            if hasattr(self, "_hb_fornecedor_combo"):
                self._hb_fornecedor_combo["values"] = profiles
                active = get_active_profile()
                if active not in profiles:
                    active = profiles[0] if profiles else ""
                self._hb_fornecedor_var.set(active)
        except Exception:
            pass

    def _on_hb_fornecedor_change(self, _event=None):
        """Muda o perfil ativo quando o usuário escolhe um fornecedor na aba Destaques e Marcas."""
        name = self._hb_fornecedor_var.get().strip()
        if name:
            self._set_active_profile_global(name)

    def _hb_add_advanced_keyword_rule(self):
        """Adiciona uma regra de mapeamento avançado baseada em Categoria e Subcategoria (Destaques e Marcas)."""
        cat_in = self._hb_adv_cat_var.get().strip()
        subcat_in = self._hb_adv_subcat_var.get().strip()
        parent_cat = self._hb_pai_combo.get().strip()
        if not cat_in or not parent_cat:
            messagebox.showwarning(translate("Atenção", self.language), translate("Preencha a Categoria e selecione a Categoria Pai de destino.", self.language), parent=self)
            return
        try:
            if add_highlights_brands_keyword_rule(cat_in, subcat_in, parent_cat, priority=10):
                self._hb_adv_cat_var.set("")
                self._hb_adv_subcat_var.set("")
                self._refresh_hb_adv_rules_list()
                messagebox.showinfo(translate("Guardado", self.language), translate("Regra avançada adicionada com sucesso.", self.language), parent=self)
            else:
                messagebox.showerror(translate("Erro", self.language), translate("Não foi possível guardar a regra.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _refresh_hb_adv_rules_list(self):
        """Preenche a lista de regras avançadas de Destaques e Marcas (maior prioridade primeiro)."""
        try:
            rules = get_highlights_brands_keyword_rules()
            if hasattr(self, "_hb_adv_rules_listbox"):
                self._hb_adv_rules_listbox.delete(0, tk.END)
                if rules:
                    for r in rules:
                        if "keywords" in r:
                            kws = ", ".join(r.get("keywords", []))
                            self._hb_adv_rules_listbox.insert(tk.END, f"[P{r.get('priority', 0)}] [Legado] {kws} -> {r.get('parent_category', '')}")
                        else:
                            c = r.get("category", "")
                            s = r.get("subcategory", "")
                            p = r.get("parent_category", "")
                            sub_txt = f" > {s}" if s else " (Todas subcats)"
                            self._hb_adv_rules_listbox.insert(tk.END, f"[P{r.get('priority', 0)}] Cat: {c}{sub_txt} -> {p}")
                else:
                    self._hb_adv_rules_listbox.insert(tk.END, "(Nenhuma regra avançada configurada)")
        except Exception:
            pass

    def _hb_remove_advanced_keyword_rule(self):
        """Remove a regra selecionada na lista de regras avançadas (aba Destaques e Marcas)."""
        rules = get_highlights_brands_keyword_rules()
        if not rules:
            messagebox.showinfo(translate("Informação", self.language), translate("Não há regras para remover.", self.language), parent=self)
            return
        sel = self._hb_adv_rules_listbox.curselection()
        if sel:
            index = sel[0]
            if index < len(rules):
                r = rules[index]
                if "keywords" in r:
                    desc = ", ".join(r.get("keywords", []))
                else:
                    desc = f"Cat: {r.get('category','')}" + (f" > {r.get('subcategory','')}" if r.get('subcategory','') else "")
                cat = r.get("parent_category", "")
                if messagebox.askyesno("Remover Regra", f"Remover a regra:\n'{desc} → {cat}'?", parent=self):
                    remove_highlights_brands_keyword_rule(index)
                    self._refresh_hb_adv_rules_list()
            return
        messagebox.showwarning(translate("Atenção", self.language), translate("Selecione uma regra na lista para remover.", self.language), parent=self)

    def _build_tab_configuracoes(self):
        """Constrói a aba de definições gerais da aplicação."""
        frm = ttk.Frame(self.tab_configuracoes, padding=12)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=translate("Configurações", self.language), font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=(0, 10))
        language_row = ttk.Frame(frm)
        language_row.pack(anchor="w", fill="x")
        ttk.Label(language_row, text=translate("Idioma da interface:", self.language), width=24).pack(side="left")
        language_names = {
            "pt-PT": translate("Português europeu", self.language),
            "pt-BR": translate("Português brasileiro", self.language),
            "en": translate("Inglês", self.language),
        }
        self._language_codes = list(language_names)
        self._language_names = list(language_names.values())
        self._language_var = tk.StringVar(value=language_names.get(self.language, self._language_names[0]))
        self._language_combo = ttk.Combobox(
            language_row, textvariable=self._language_var,
            values=self._language_names, state="readonly", width=28,
        )
        self._language_combo.pack(side="left", padx=(0, 8))
        ttk.Button(
            language_row, text=translate("Guardar idioma", self.language),
            command=self._save_language, width=18,
        ).pack(side="left")
        ttk.Label(
            frm, text=translate("O idioma será aplicado ao reiniciar a aplicação.", self.language),
            foreground=GRAY_600,
        ).pack(anchor="w", pady=(8, 0))

        # Opções gerais da janela e atualizações
        options_label = ttk.Label(frm, text=translate("Opções gerais", self.language), font=("Segoe UI", 10, "bold"))
        options_label.pack(anchor="w", pady=(12, 4))
        self.start_maximized_var = tk.BooleanVar(value=get_start_maximized())
        ttk.Checkbutton(
            frm,
            text=translate("Abrir maximizado", self.language),
            variable=self.start_maximized_var,
            command=self._on_start_maximized_toggle,
        ).pack(anchor="w")
        self.auto_update_var = tk.BooleanVar(value=get_auto_check_updates())
        ttk.Checkbutton(
            frm,
            text=translate("Verificar atualizações automaticamente ao iniciar", self.language),
            variable=self.auto_update_var,
            command=self._on_auto_update_toggle,
        ).pack(anchor="w", pady=(2, 0))

    def _on_start_maximized_toggle(self):
        try:
            set_start_maximized(self.start_maximized_var.get())
        except Exception:
            pass

    def _save_language(self):
        selected_name = self._language_var.get()
        try:
            language = self._language_codes[self._language_names.index(selected_name)]
        except (ValueError, IndexError):
            language = "pt-PT"
        if set_language(language):
            messagebox.showinfo(
                translate("Idioma guardado", self.language),
                translate("Reinicie a aplicação para aplicar o novo idioma.", self.language),
                parent=self,
            )
        else:
            messagebox.showerror(
                translate("Erro", self.language),
                translate("Não foi possível guardar o idioma.", self.language),
                parent=self,
            )

    def _build_tab_sobre(self):
        """Constrói a aba 'Sobre' com informações da aplicação."""
        frm = ttk.Frame(self.tab_sobre, padding=12)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Conversor Jumpseller", font=("Segoe UI", 14, "bold")).pack(anchor="w")
        ttk.Label(frm, text=f"Versão {get_current_version()}", font=("Segoe UI", 10)).pack(anchor="w", pady=(0, 8))

        # Botão Verificar Atualizações
        check_up_btn = tk.Button(
            frm,
            text="🔄 Verificar Atualizações",
            command=self._check_for_updates,
            bg=BLUE_700,
            fg=WHITE,
            activebackground=BLUE_500,
            activeforeground=WHITE,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=14,
            pady=6,
            cursor="hand2",
        )
        check_up_btn.pack(anchor="w", pady=(0, 6))

        # Botão Gerenciar Licença
        lic_btn = tk.Button(
            frm,
            text="🔑 Gerenciar Licença",
            command=self._open_license_window,
            bg=BLUE_700,
            fg=WHITE,
            activebackground=BLUE_500,
            activeforeground=WHITE,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=14,
            pady=6,
            cursor="hand2",
        )
        lic_btn.pack(anchor="w", pady=(0, 6))

        # Status da licença atual
        self._lic_status_var = tk.StringVar()
        self._lic_status_label = tk.Label(
            frm,
            textvariable=self._lic_status_var,
            bg=BG_WINDOW,
            fg=GRAY_800,
            font=("Segoe UI", 9),
            justify="left",
            wraplength=700,
        )
        self._lic_status_label.pack(anchor="w", pady=(0, 8))
        self._refresh_lic_status_label()

        # Atualizações automáticas são configuradas na aba de definições;
        # aqui mostramos apenas o estado atual, sem duplicar o controlo.

        ttk.Label(frm, text="Notas de versão", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(0, 4))
        notas = tk.Text(
            frm,
            height=10,
            relief="flat",
            bg=BG_WINDOW,
            fg=GRAY_800,
            font=("Segoe UI", 10),
            borderwidth=0,
            wrap="word",
            padx=0,
            pady=0,
        )
        notas.pack(fill="both", expand=True)
        notas.insert("1.0", """
        v0.6.22 (2026-12-04)
        - Correção: Ajustada a formatação do Mapeamento 4 para omitir a categoria e subcategoria do fornecedor, ligando a subcategoria pai diretamente à sub-subcategoria (folha) do fornecedor, ideal para catálogos com 3 níveis (ex: Viptrónica).
        - Adicionado teste unitário para o Mapeamento 4.
        v0.6.21 (2026-12-04)
        - Correção: Implementado o Mapeamento 4 definitivo para formato Viptrónica (subcategoria pai + sub-subcategoria do fornecedor, omitindo categoria e subcategoria do fornecedor).
        - Correção: Atualização instantânea dos menus de seleção de categorias ao adicionar novas categorias pai ou subcategorias pai.
        v0.6.20 (2026-12-04)
        - UI / Categorias I: Adicionado o Mapeamento 4 para sub-subcategorias mapeadas diretamente em subcategorias pai.
        - UI / Categorias I: Os 4 títulos dos mapeamentos aparecem em Negrito (Bold).
        - Correção: Atualização automática imediata da lista de categorias pai e subcategorias pai criadas sem necessidade de reiniciar.
        v0.6.19 (2026-12-03)
        - UI / Categorias I: Adicionada a criação de subcategorias pai (até ao 4º nível), com layout em duas colunas e aviso dedicado.
        - Conversão: Adicionado seletor de modo de conversão no separador Novo Ficheiro para converter separadamente Destaques, Marcas, Categorias I ou Categorias M.
        v0.6.18 (2026-12-01)
        - UI: Propagação em tempo real das alterações de lucro, desconto, IVA e sequências para todos os previews do programa (Novo Ficheiro, Atualizar Loja, Categorias I, Lucro e Taxas).
        v0.6.17 (2026-12-01)
        - UI: Aba "Lucro e Taxas" remodelada com campos de lucro estimado, desconto, lucro obtido automático, seleção de regime de IVA e sequência de aplicação, com painel de verificação de preços ("Cost per item" e "Price") lado a lado.
        - Correção: Mapeamento da coluna "Cost per item" com o preço do fornecedor e "Price" com o preço final calculado.
        v0.6.16 (2026-11-30)
        - UI: Preview de categorias passa a carregar automaticamente o ficheiro carregado/atualizado pelo utilizador.
        v0.6.15 (2026-11-30)
        - UI: Formato ajustado para literalmente incluir a categoria única entre parênteses: (P10) Map X: (Categoria Única) > Categoria Pai.
        v0.6.13 (2026-11-30)
        - UI: Adicionada barra de deslocamento horizontal e mais largura à lista de regras configuradas para evitar que nomes compridos fiquem escondidos.
        v0.6.12 (2026-11-30)
        - UI: Formato da lista de regras atualizado para Map X: "<categoria>" (<categoria minúscula>) > "<caminho>", padronizando Mapeamento 1, Mapeamento 2 e Mapeamento 3.
        v0.6.11 (2026-11-30)
        - UI: Descrições detalhadas na lista de regras configuradas para diferenciar claramente Mapeamento 1 (Pai > Categoria > Subcat) e Mapeamento 2 (Pai > Subcat, sem categoria), evitando qualquer ambiguidade.
        v0.6.10 (2026-11-30)
        - UI: Adicionada identificação explícita do tipo de mapeamento ([Mapeamento 1], [Mapeamento 2], [Mapeamento 3]) na lista de regras configuradas para evitar confusão entre os modos.
        v0.6.9 (2026-11-30)
        - Correção: Ajuste visual dos títulos e descrições dos Mapeamentos 1, 2 e 3 (sem quebras de linha artificiais nos títulos das molduras).
        v0.6.8 (2026-11-30)
        - Correção: Mapeamento 1 (mapping_mode=2) passa a incluir corretamente a categoria original como filha da pai (Pai > Categoria > Subcategoria), diferenciando-se do Mapeamento 2 (que agrupa subcategorias diretamente na pai sem a categoria).
        v0.6.7 (2026-11-30)
        - Layout: Mapeamento 1, Mapeamento 2 e Mapeamento 3 alinhados na horizontal (lado a lado, em 3 colunas) na ordem correta.
        v0.6.6 (2026-11-30)
        - Layout: Mapeamento 1, Mapeamento 2 e Mapeamento 3 reorganizados verticalmente (empilhados) na ordem correta.
        - Preview: pré-visualização atualiza-se imediatamente ao apagar ou adicionar regras de categorias.
        v0.6.5 (2026-11-30)
        - Build: removida a compilação do instalador setup (Inno Setup), gerando apenas o executável portátil.
        v0.6.4 (2026-11-30)
        - Pré-visualização (Categorias I): removidos os campos secundários (preço, stock, brand, SKU, etc.), mantendo apenas "Name" e "Categories".
        v0.6.3 (2026-11-30)
        - Correção: Mapeamento 3 passa a permitir adicionar regras baseadas apenas na subcategoria, sem exigir preenchimento da categoria principal.
        v0.6.2 (2026-11-30)
        - Categorias I: remodelação da aba para os 3 tipos de mapeamento (Mapeamento 1, Mapeamento 2, Mapeamento 3) com ordem correta e campos específicos.
        - Categorias I: adição de painel de pré-visualização (preview) lado a lado com a lista de regras aplicadas.
        v0.6.1 (2026-11-23)
        - Categorias: ao converter, se existirem regras de mapeamento, a aplicação pergunta se quer converter apenas as linhas com regra ou todas.
        - Categorias: novo indicador no resultado da conversão com o número de linhas ignoradas por não terem regra correspondente.
        v0.6.0 (2026-11-23)
        - Instalador Windows com Inno Setup: a aplicação passa a ser distribuída em ConversorJumpseller-Setup-v0.6.0-x64.exe, com atalhos no menu iniciar e no ambiente de trabalho.
        - Atualização automática: ao detetar uma nova versão, a aplicação descarrega o instalador, instala silenciosamente (/VERYSILENT /SUPPRESSMSGBOXES /NORESTART) e reinicia sozinha, sem abrir o navegador.
        - O estado da licença em %LOCALAPPDATA%\\ConversorJumpseller\\ é preservado na instalação, atualização e desinstalação.
        v0.5.14 (2026-11-22)
        - Licença: o botão "Gerar Código" copia o código e abre o ShopSync já com o código preenchido.
        - SaaS: o ecrã de ativação regista o código automaticamente antes de mostrar o botão de autorização.
        v0.5.13 (2026-11-22)
        - Licença: novo diálogo com três métodos de ativação — conta vinculada online, código do dispositivo e código de ativação.
        - Licença: a ativação por conta SaaS valida o plano (Pro ou Lifetime) no servidor.
        - Licença: aba Sobre mostra o estado da licença e o botão "Gerenciar Licença" abre o diálogo de ativação.
        - Correção: o botão "Gerenciar Licença" voltou a abrir o diálogo (deixou de falhar por um argumento obsoleto).
        - SaaS: endpoints de código do dispositivo (registo, consulta e aprovação) para ativação remota.
        v0.5.12 (2026-11-22)
        - Migração para o sistema de licenciamento por chaves.
        v0.5.11 (2026-11-22)
        - Corrigidos métodos da aba Lucro e Taxas que causavam erro no executável.
        v0.5.10 (2026-11-20)
        - Ao converter, abre um diálogo de confirmação com o fornecedor ativo e o respetivo prefixo SKU, para evitar que um CSV de um fornecedor fique com o prefixo de outro.
        - Categorias: a lista de categorias únicas passa a mostrar apenas as que ainda não têm mapeamento, com o título "CATEGORIAS ÚNICAS SEM MAPEAMENTO (N de M)".
        - Categorias: mapear uma categoria faz desaparecer da lista; remover a regra fá-la reaparecer.
        v0.5.9 (2026-11-19)
        - CATEGORIAS M: as sugestões de agrupamento já não vêm pré-selecionadas; a aprovação é explícita e o diálogo mostra quantas categorias estão selecionadas.
        v0.5.8 (2026-11-19)
        - CATEGORIAS M: botão "Analisar Sugestões" propõe agrupamentos por palavras-chave.
        - CATEGORIAS M: as sugestões usam a coluna selecionada (Únicas, +Subcategorias, +Sub-subcategorias) e são aprovadas por área.
        - CATEGORIAS M: corrigidas as colunas de categorias e a pesquisa, que nunca eram preenchidas.
        - As regras massivas passam a aplicar-se em qualquer nível da hierarquia (família, subcategoria ou sub-subcategoria).
        - Correção: o matching por palavras-chave do agrupamento automático deixou de casar por substring (ex.: "ram" classificava "Ferramentas" como Informática).
        - Correção: as regras gravadas a partir das colunas 2/3 passam a incluir a família, cobrindo os produtos da mesma área.
        - Correção: as falhas do motor de sugestões e do filtro de categorias passam a ser registadas em vez de serem ignoradas.
        - Removida a maquinaria morta de ``column_level`` (o nível de coluna já não influencia a correspondência por caminho).
        v0.5.7 (2026-11-19)
        - Lucro e Taxas: apenas uma linha pode estar ativa por vez (mutuamente exclusiva).
        - Lucro e Taxas: caixas de seleção "Ativo" persistem entre sessões.
        v0.5.6 (2026-11-19)
        - Lucro e Taxas: campos em branco são tratados como 0 (não aplicado), não como não configurado.
        v0.5.5 (2026-11-19)
        - Lucro e Taxas: as caixas de seleção "Ativo" agora mantêm o estado ao fechar e reabrir o programa.
        v0.5.4 (2026-11-19)
        - Lucro e Taxas: cada linha tem caixa de seleção "Ativo" para ligar/desligar a regra de preço (inicialmente desmarcada).
        - Cada linha é aplicada apenas quando sua caixa "Ativo" está selecionada.
        v0.5.3 (2026-11-19)
        - Lucro e Taxas: duas linhas fixas com caixas de seleção "Limpar" para cada linha.
        - Lucro e Taxas: ordem de aplicação por linha (Linha 1: Lucro → IVA → Portes / Linha 2: IVA → Portes → Lucro).
        - Cada linha tem botão Guardar e caixa de seleção Limpar.
        v0.5.2 (2026-11-19)
        - Lucro e Taxas: duas linhas fixas com ordem de aplicação (Linha 1: Lucro → IVA → Portes / Linha 2: IVA → Portes → Lucro).
        - Cada linha tem botão Guardar e × para limpar.
        v0.5.1 (2026-11-19)
        - Lucro e Taxas: adicionar coluna "Ordem" (Lucro, IVA, Portes / IVA, Portes, Lucro) para cada linha de preço.
        - Lucro e Taxas: cada linha de preço é aplicada sequencialmente, respeitando a ordem configurada.
        v0.5.0 (2026-11-19)
        - Lucro e Taxas: múltiplas linhas de configuração de preço por perfil (Lucro %, IVA %, Portes €) com botão Guardar individual e botão × para remover linha.
        - Lucro e Taxas: cada linha é aplicada independientemente ao preço do fornecedor.
        v0.4.9 (2026-11-18)
        - Correção: substituir abreviatura "S/" por "SEM" nas categorias (ex: "MICROFONES S/ FIOS" → "MICROFONES SEM FIOS").
        - Correção: substituir barras "/" restantes por " e " nas categorias (ex: "RECETORES / TRANSMISSORES" → "RECETORES e TRANSMISSORES").
        - Correção: listar categorias, subcategorias e sub-subcategorias por ordem alfabética no ficheiro convertido.
        v0.4.8 (2026-11-18)
        - Correção: método _on_massive_column_level_changed ausente causava erro ao abrir a aba CATEGORIAS M.
        v0.4.6 (2026-11-17)
        - Correção: substituir vírgulas por " e " nas categorias do fornecedor (ex: "consolas, brinquedos" → "consolas e brinquedos").
        - CATEGORIAS M: opção "Apenas converter produtos com categorias mapeadas" para filtrar o ficheiro de saída.
        - Correção: filtro de categorias mapeadas verifica as categorias pai em vez de apenas a presença de "/".
        v0.4.5 (2026-11-16)
        - CATEGORIAS M: interface reescrita para mapeamento hierárquico completo (Categoria Pai → Área de Atividade → Coluna).
        - Três colunas de listas: Categorias Únicas | + Subcategorias | + Sub-subcategorias.
        - Formato de saída Jumpseller: Nível1,Nível1/Nível2,Nível1/Nível2/Nível3,Nível1/Nível2/Nível3/Nível4.
        - Dropdown de Categoria Pai populado automaticamente com as categorias da aba Categorias I.
        v0.4.4 (2026-11-15)
        - CATEGORIAS M: interface reescrita para mapeamento hierárquico completo (Categoria Pai → Área de Atividade → Coluna).
        - Três colunas de listas: Categorias Únicas | + Subcategorias | + Sub-subcategorias.
        - Formato de saída Jumpseller: Nível1,Nível1/Nível2,Nível1/Nível2/Nível3,Nível1/Nível2/Nível3/Nível4.
        - Dropdown de Categoria Pai populado automaticamente com as categorias da aba Categorias I.
        v0.4.3 (2026-11-14)
        - CATEGORIAS M: ao adicionar uma categoria única na lista, a aplicação inclui automaticamente todas as subcategorias existentes no CSV carregado (ex.: "Ferramentas Elétricas" inclui "Ferramentas Elétricas > Acessórios > Brocas").
        - CATEGORIAS M: a lista de regras configuradas mostra agora o caminho completo com subcategorias.
        v0.4.2 (2026-11-14)
        - Correção: categorias pai adicionadas na aba "Categorias I" aparecem agora automaticamente no dropdown "Categoria Pai" da aba "Categorias M".
        - Correção: adicionar categoria pai na aba "Categorias I" não falhava mais (sobreescrita de referência entre abas).
        - CATEGORIAS M: removido o botão "Selecionar Categorias de Origem..." e a lista de origens antiga.
        - CATEGORIAS M: campo "Categoria Pai" passou a ser um dropdown populado com as categorias criadas na aba "Categorias I".
        - CATEGORIAS M: adicionados botões "Apagar Selecionados" e "Apagar Tudo" para gerir as regras massivas.
        - Correção: a aplicação não carrega mais automaticamente o último ficheiro CSV ao iniciar.
        - Novo: botão "Limpar" no separador "Novo Ficheiro" para remover o ficheiro CSV carregado e limpar o preview.
        v0.4.1 (2026-11-13)
        - CATEGORIAS M: substituída a seleção manual de categorias por agrupamento em lote via lista colada.
        - CATEGORIAS M: entrada de lista de categorias únicas, categoria pai e botão "ADICIONAR LISTA".
        - CATEGORIAS M: visualização das fórmulas geradas (ex.: Loja INFORMÁTICA/Portáteis).
        - CATEGORIAS M: seleção múltipla com cliques simples nas listas de categorias.
        v0.4.0 (2026-11-12)
        - Versionamento semântico: funcionalidades novas elevam a versão de 0.3.x para 0.4.0.
        - Listas dinâmicas: Categorias Pai, Destaques, Marcas e regras de mapeamento passam a aceitar itens ilimitados com um único campo e botões Adicionar/Remover.
        - Responsividade: a janela lembra o tamanho usado pelo utilizador entre sessões, com opção "Abrir maximizado" nas definições.
        - Correções de português europeu na interface (ex.: "Definições", "Guardar", "Eliminar").
        - Atualizações: verificação passa a consultar a API pública do GitHub em vez do domínio antigo.
        - CATEGORIAS M: campo "Nome da regra:" adicionado na linha de regras, igual ao mapeamento avançado.
        - CATEGORIAS M: label duplicado "Categorias Pai" removido da coluna da esquerda.
        - Abas: "CATEGORIAS i" → "Categorias I"; "CATEGORIAS M" → "Categorias M".
        - UI: logo reduzida no header (160x60).

        v0.3.81 (2026-11-12)
        - Mapeamento massivo de categorias: nova aba "Categorias M" permite associar várias categorias de origem do fornecedor a uma categoria pai criada pelo utilizador, preservando a hierarquia original (até 4 níveis).
        - Correspondência de categorias sem distinção de maiúsculas/minúsculas e sem acentos; regras legadas continuam a funcionar.
        - Internacionalização: interface disponível em Português Europeu (padrão), Português Brasileiro e Inglês, com seleção na aba de Configurações.
        - Licença, atualizações e integração de pagamento traduzidas.
        - Documentação do projeto (CLAUDE.md) e plano de implementação adicionados.

        v0.3.80 (2026-11-11)
        - Atualizações automáticas: adicionada caixa de marcação na aba "Sobre" para ativar/desativar a verificação automática de atualizações no arranque com notificação inteligente.

        v0.3.79 (2026-11-11)
        - Licenciamento: adição de alerta automático exibido 7 dias antes da licença expirar.
        - Interface: exibição da contagem de produtos lidos no total e no preview nas árvores de dados.

        v0.3.78 (2026-11-11)
        - Ajustes na UI: botão "Comprar Licença" ocultado automaticamente quando existe uma licença válida; botão "Verificar Atualizações" movido para a aba "Sobre".

        v0.3.77 (2026-11-11)
        - Correção de interatividade: envio explícito da imagem de fundo para o fundo absoluto (lower()) e elevação do notebook de abas (lift()) para garantir que os separadores fiquem clicáveis.

        v0.3.76 (2026-11-11)
        - Otimização de desempenho no arranque e carregamento de ficheiros: leitura de CSV e extração de categorias movidas para thread em background (não bloqueia a interface / sem efeito de loading demorado).

        v0.3.75 (2026-11-11)
        - Correção do ícone da aplicação no Windows (uso explícito de iconbitmap com o ficheiro icon.ico para substituir o ícone padrão de pena do Tkinter).

        v0.3.74 (2026-11-11)
        - Correção no carregamento e visualização de CSVs após rebranding (filtragem de metadados de preço/SKU no mapeamento e auto-deteção inteligente robusta de colunas de fornecedor).

        v0.3.72 (2026-11-11)
        - Separação dos separadores Destaques e Marcas em abas independentes com mapeamento avançado específico por marca e listagens duplas de marcas.

        v0.3.71 (2026-11-11)
        - Refinamento das listas de categorias em duas colunas (Categorias Únicas e Categorias e Subcategorias) sem uso de barra como separador.

        v0.3.53 (2026-11-10)
        - Novo separador Fornecedores: gestão completa de fornecedores (perfis): listar, adicionar e remover fornecedores, com propagação instantânea da seleção para todo o programa

        v0.3.52 (2026-11-10)
        - Mapeamento Avançado: botão "Remover Regra" e seleção por lista adicionados nas abas Categorias Pai e Destaques e Marcas
        - Contagem de categorias: exibição da quantidade de categorias encontradas no ficheiro
        - Prefixo SKU: carregamento e persistência corrigidos por fornecedor ao iniciar/mudar perfil

        v0.3.51 (2026-11-10)
        - Visual / cabeçalho: logo reduzida no header e ícone da janela aplicado (assets/icon.png)

        v0.3.50 (2026-11-10)
        - Reordenação das abas: 1 Novo Ficheiro, 2 Atualizar Loja, 3 Lucro e Taxas, 4 Prefixo SKU, 5 Categorias Pai, 6 Destaques e Marcas, 7 Sobre; removida aba Como Usar; renomeada aba Categorias para Categorias Pai

        v0.3.49 (2026-11-10)
        - UI / aba Categorias e Destaques e Marcas: dropdown "Regra" integrado na linha do Mapeamento Avançado (substitui o segundo campo categoria pai), removido dropdown separado abaixo da lista de regras

        v0.3.48 (2026-11-10)
        - UI / aba Categorias e Destaques e Marcas: removido checkbox "Aplicar a TODAS as categorias do ficheiro" (padrão desmarcado), "Manter hierarquia original" sempre activo, removida seção "Aplicar apenas se a categoria contiver"; dropdown "Categorias pai configuradas" movido para dentro do Mapeamento Avançado como "Regra"

        v0.3.47 (2026-11-10)
        - Nova aba "Como Usar" com passo-a-passo instrutivo (licença, fornecedor/perfil, conversão, atualizar loja, categorias, mapeamento avançado, prefixo SKU, destaques e marcas, sobre)

        v0.3.46 (2026-11-10)
        - UI / aba Destaques e Marcas: refeita para ser idêntica ao separador Categorias (seletor de fornecedor na linha de instrução, 10 campos de categoria pai, dropdown de categorias configuradas e lista de categorias do ficheiro), para criar lista de destaques e marcas com mapeamento avançado abaixo

        v0.3.45 (2026-11-10)
        - UI / aba Destaques e Marcas: adicionada seção de Mapeamento Avançado com regras por palavra-chave, para escolher a categoria pai de destaques ou marcas e agrupar as respetivas categorias

        v0.3.44 (2026-11-10)
        - UI / aba Prefixo SKU: prefixo agora é por fornecedor, com seletor de fornecedor ao lado do campo e botão Salvar

        v0.3.43 (2026-11-10)
        - UI / aba Destaques e Marcas: refeita para ser idêntica à aba Categorias (10 campos de categoria pai, checkboxes, dropdown de categorias configuradas e lista de categorias do ficheiro)

        v0.3.42 (2026-11-10)
        - UI / cabeçalho: o fornecedor (perfil ativo) fica visível no topo da janela, para orientar quem está a trabalhar

        v0.3.41 (2026-11-10)
        - Novo separador Prefixo SKU: prefixo de 3 letras + traço (ex: VIP-) antes do SKU para identificar o fornecedor
        - Novo separador Destaques e Marcas: categorias pai para destaques e marcas com mapeamento avançado
        - Fix: Sobre mostra a versão correta (get_current_version lê VERSION.txt da raiz do projeto)

        v0.3.40 (2026-11-10)
        - UI / aba Categorias: removidas as colunas de palavras-chave das 10 categorias pai
        - UI / aba Categorias: adicionado seletor de fornecedor na linha de instrução
        - UI / aba Categorias: restaurada a seção de Mapeamento Avançado (regras por palavra-chave com prioridade)

        v0.3.36 (2026-11-09)
        - Sobre: links clicáveis para e-mail (mailto) e WhatsApp (wa.me) nos contatos do desenvolvedor, revendedor e suporte

        v0.3.35 (2026-11-09)
        - Novo: Mapeamento de Categorias por Palavras-Chave com Prioridade na aba "Categorias"
        - Associar produtos a uma categoria pai através de palavras-chave, com sistema de prioridade (regras mais recentes vencem)
        - Funciona tanto na "Conversão" (novo ficheiro) quanto no "Atualizar Loja" (merge)
        - Interface: categoria pai + palavras-chave + botão "Adicionar Regra" + lista de regras

        v0.3.33 (2026-11-09)
        - Atualizada página de download e version.txt para v0.3.32
        - Botão 'Verificar Atualizações' consulta o site público (version.txt)
        - Simplificado estilo de alerta na página de download (removido border lateral)

        v0.3.32 (2026-11-09)
        - UI: Janela maximizada por padrão
        - UI: Fundo aplicado em toda a janela
        - UI: Logo redimensionado (máx 140x50) e espaço vazio reduzido no cabeçalho
        - Correção: duplicidade na criação de abas (causava espaço extra)

        v0.3.31 (2026-11-09)
        - Logo redimensionado (máx 140x50) para não empurrar as tabs e botões do cabeçalho
        - PIL/Pillow necessário para redimensionamento automático da logo

        v0.3.30 (2026-11-08)
        - Novo: até 10 categorias pai (Categoria 1 ... Categoria 10) para agrupar categorias do fornecedor
        - Removida a aba Organizador de Categorias (arrastar/soltar)
        - Mantido o mapeamento direto de categorias pai na conversão

        v0.3.29 (2026-11-08)
        - Novo: mapeamento de categorias do fornecedor para categoria pai da Jumpseller (até 10 associações)
        - Campo 1: categoria do fornecedor; Campo 2: categoria pai da Jumpseller
        - Substituído o sistema de arrastar/soltar por mapeamento direto de categorias pai

        v0.3.28 (2026-11-08)
        - Janela agora abre maximizada
        - Logo redimensionado (máx 200x70) para não empurrar as tabs e botões do cabeçalho
        - Fundo apenas na área de drop da conversão

        v0.3.27 (2026-11-07)
        - Novo: integração das logos/identidade com assets/logo.png e assets/fundo.png
        - Consistência: opção "RETIRAR PRODUTOS INDISPONÍVEIS" aplicada também ao fluxo "Atualizar loja" (merge_update)
        - UI: pequenas melhorias de layout e branding

        v0.3.26 (2026-11-07)
        - Novo: opção "RETIRAR PRODUTOS INDISPONÍVEIS" (ignora stock 0 / not-available na conversão)
        - Confirmação: stock 0 no fornecedor é convertido como Status not-available

        v0.3.25 (2026-11-07)
        - Correção: exportar hierarquia completa de categorias no CSV (inclui nível raiz do mapeamento em todos os caminhos Jumpseller)

        v0.3.24 (2026-11-05)
        - UI: "Mapeamento" (removido "Macro"), texto do filtro mais claro, guardar sem alertas no mapeamento

        v0.3.23 (2026-11-05)
        - Correção: exibir subcategorias/filhas na árvore do organizador (render recursivo como no standalone)

        v0.3.22 (2026-11-05)
        - Correção: árvore de categorias vazia no organizador (scrollregion/dimensionamento do canvas) + log de diagnóstico

        v0.3.21 (2026-11-05)
        - Carregador visual na área da árvore de categorias durante o carregamento

        v0.3.20 (2026-11-04)
        - Melhorias no organizador de categorias (arrastar/soltar, persistência)
        - Guardar organização de categorias entre sessões

        v0.3.14 (2026-10-28)
        - Fix: Ajuste de layout no diálogo "Mapear Campos" (evitar truncamento de texto)

        v0.3.14 (2026-10-28)
        - Fix: Layout dos botões no diálogo de mapeamento (empilhamento vertical)
        - Tradução completa das instruções de mapeamento para pt-PT

        v0.3.13 (2026-10-28)
        - Fix: Limitar categorias a 4 níveis e normalizar "/" por " e " no modo Atualizar loja

        v0.3.11 (2026-10-27)
        - Fix: Substituir "/" por " e " nos nomes de categorias e subcategorias

        v0.3.10 (2026-10-11)
        - Fix: NameError no _refresh_profile_combo (_PROFILE_DEFAULT não importado)
        - Fix: import _PROFILE_DEFAULT do field_mapping na dropdown de fornecedores

        v0.3.8 (2026-10-10)
        - Mapeamento de campos personalizável
        - Suporte a CSVs com nomes de colunas diferentes dos padrão
        - Botão "Mapear Campos..." para configurar
        - Arquivo de configuração: field_mapping_config.json

        v0.3.7 (2026-10-07)
        - Fix: verificar atualizações usa o site público (version.txt)

        v0.3.6 (2026-10-07)
        - Fix: repo correto para verificar atualizações
        - Fix: VERSION.txt embutido no exe
        - Fix: versão no exe mostra corretamente

        v0.3.5 (2026-10-07)
        - Fix: VERSION.txt embutido no exe
        - Fix: versão no exe mostra corretamente
        - Fix: repo correto para verificar atualizações

        v0.3.4 (2026-10-07)
        - Fix: versão no exe via version_info.txt
        - Fix: licença Sair fecha o programa
        - Fix: Sover com versão, desenvolvedor e contacto
        - Fix: ttk.Button.Tonal not found

        v0.3.3 (2026-10-07)
        - Fix: Sair no diálogo de licença fecha o programa
        - Fix: Sover agora mostra versão correcta
        - Fix: Sover inclui desenvolvedor e contacto
        - Fix: ttk.Button.Tonal not found — usar tk.Button
        - Fix: get_current_version import

        v0.3.2 (2026-10-07)
        - Fix: ttk.Button.Tonal not found — usar tk.Button

        v0.3.1 (2026-10-07)
        - Fix: import get_current_version na aba Sover (NameError)
        - Aba Sover com notas de versão e estado da licença
        - _open_license_window fecha dialog se licença válida
        - Botão Comprar Licença desativado
        - Botão Verificar Atualizações

        v0.3.0 (2026-10-07)
        - Aba Sover com notas de versão e estado da licença
        - _open_license_window verifica licença e fecha dialog se válida
        - Botão Comprar Licença desativado
        - Botão Verificar Atualizações

        v0.2.0 (2026-10-07)
        - Correção de encoding UTF-16 em arquivos de loja
        - Botão Comprar Licença desativado até integração com Stripe
        - Botão Verificar Atualizações
        - Licença não pede novamente se válida

        v0.1.0 (2026-10-03)
        - Versão inicial com licença offline
        - Conversão de CSV para Jumpseller
        - Atualização de loja com cruza de dados
        """)
        notas.config(state="disabled")
        
        ttk.Label(frm, text="Mapeamento de Campos", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(16, 4))
        mapping_info = tk.Text(
            frm,
            height=6,
            relief="flat",
            bg=BG_WINDOW,
            fg=GRAY_800,
            font=("Segoe UI", 9),
            borderwidth=0,
            wrap="word",
            padx=0,
            pady=0,
        )
        mapping_info.pack(fill="both", expand=True)
        mapping_info.insert("1.0", """
        v0.3.10 (2026-10-11)
        - Fix: NameError no _refresh_profile_combo (_PROFILE_DEFAULT não importado)
        - Fix: import _PROFILE_DEFAULT do field_mapping na dropdown de fornecedores

        v0.3.8 (2026-10-10)
        - Mapeamento de campos personalizável
        - Suporte a CSVs com nomes de colunas diferentes
        - Botão "Mapear Campos..." para configurar
        - Arquivo de configuração: field_mapping_config.json
        - Compatibilidade mantida com CSVs antigos (mapeamento vazio por padrão)

        """)
        mapping_info.config(state="disabled")
        
        ttk.Label(frm, text="Licença", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(16, 4))
        lic_path = self._stored_license_path()
        lic_status = "Não detectada"
        if lic_path.is_file():
            try:
                data = json.loads(lic_path.read_text(encoding="utf-8"))
                lic_status = f"Válida até: {data.get('expires', '—')}"
            except (OSError, ValueError):
                lic_status = "Inválida"
        ttk.Label(frm, text=lic_status, font=("Segoe UI", 10)).pack(anchor="w")

        ttk.Label(frm, text="Desenvolvedor", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(16, 4))
        ttk.Label(frm, text="Alexsander Fernandes", font=("Segoe UI", 10)).pack(anchor="w")
        self._make_link_label(frm, "afgouveia90@gmail.com", "mailto:afgouveia90@gmail.com").pack(anchor="w")
        self._make_link_label(frm, "WhatsApp: +351 923 337 992", "https://wa.me/351923337992").pack(anchor="w")

        ttk.Label(frm, text="Revendedor Autorizado", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(16, 4))
        ttk.Label(frm, text="Miguel Meireles", font=("Segoe UI", 10)).pack(anchor="w")
        self._make_link_label(frm, "inforgreen.recondicionados@gmail.com", "mailto:inforgreen.recondicionados@gmail.com").pack(anchor="w")
        self._make_link_label(frm, "WhatsApp: +351 914 321 860", "https://wa.me/351914321860").pack(anchor="w")

        ttk.Label(frm, text="Contacto", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(16, 4))
        self._make_link_label(frm, "E-mail de Suporte: afgouveia90@gmail.com", "mailto:afgouveia90@gmail.com").pack(anchor="w")
        self._make_link_label(frm, "E-mail de Vendas: inforgreen.recondicionados@gmail.com", "mailto:inforgreen.recondicionados@gmail.com").pack(anchor="w")

        btn_lic = tk.Button(
            frm,
            text="Renovar Licença",
            command=self._open_license_window,
            bg=GRAY_100,
            fg=GRAY_800,
            activebackground="#E0E0E0",
            relief="flat",
            font=("Segoe UI", 10),
            padx=12,
            pady=4,
            cursor="hand2",
        )
        btn_lic.pack(anchor="w", pady=(12, 0))

    def _make_link_label(self, parent, text: str, url: str) -> tk.Label:
        """Cria um label de texto azul, sublinhado e clicável que abre url no navegador."""
        lbl = tk.Label(
            parent,
            text=text,
            fg="#1565C0",
            cursor="hand2",
            font=("Segoe UI", 10, "underline"),
        )
        lbl.bind("<Button-1>", lambda e: webbrowser.open(url))
        return lbl

    # -- handlers -------------------------------------------------------

    def _browse(self):
        path = filedialog.askopenfilename(
            title="Selecione o CSV de entrada",
            filetypes=[("CSVs", "*.csv"), ("Todos os arquivos", "*")],
        )
        if path:
            self.path_var.set(path)
            set_last_input_file(path)
            self._last_loaded_filepath = path
            self._update_drop_text(path)
            self._extract_categories_from_file(path)
            self._refresh_cat_preview()

    def _clear_input_file(self):
        """Limpa o campo de seleção de ficheiro e reseta o preview."""
        self.path_var.set("")
        self.out_dir_var.set(str(Path.home() / "Downloads"))
        self._update_drop_text("")
        self._preview_orig_tree.delete(*self._preview_orig_tree.get_children())
        self._preview_conv_tree.delete(*self._preview_conv_tree.get_children())
        self._orig_preview_title_var.set("📄 CSV ORIGINAL (Nenhum ficheiro carregado)")
        self._conv_preview_title_var.set("✨ PREVIEW CONVERTIDO (Nenhum ficheiro carregado)")
        self.open_folder_btn.config(state="disabled")

    def _browse_export(self):
        path = filedialog.askopenfilename(
            title="Selecione o export da loja (Jumpseller)",
            filetypes=[("CSVs", "*.csv"), ("Todos os arquivos", "*")],
        )
        if path:
            self.export_var.set(path)

    def _browse_fornecedor(self):
        path = filedialog.askopenfilename(
            title="Selecione o novo ficheiro do fornecedor",
            filetypes=[("CSVs", "*.csv"), ("Todos os arquivos", "*")],
        )
        if path:
            self.fornecedor_var.set(path)
            self._last_loaded_filepath = path
            self._extract_categories_from_file(path)
            self._refresh_cat_preview()

    def _merge(self):
        out_dir = self.out_dir_var.get().strip()
        if not out_dir or not os.path.isdir(out_dir):
            messagebox.showerror(translate("Erro", self.language), translate("Escolha uma pasta de destino valida.", self.language), parent=self)
            return
        export_raw = self.export_var.get().strip().strip('"').strip("'")
        forn_raw = self.fornecedor_var.get().strip().strip('"').strip("'")
        if not export_raw or not forn_raw:
            messagebox.showwarning("Faltam ficheiros",
                                   "Selecione o export da loja E o novo ficheiro do fornecedor.",
                                   parent=self)
            return
        if not os.path.isfile(export_raw):
            messagebox.showerror(translate("Erro", self.language), f"{translate('Export da loja nao encontrado:', self.language)}\n{export_raw}", parent=self)
            return
        if not os.path.isfile(forn_raw):
            messagebox.showerror(translate("Erro", self.language), f"{translate('Ficheiro do fornecedor nao encontrado:', self.language)}\n{forn_raw}", parent=self)
            return

        self.merge_btn.config(state="disabled")
        self._set_drop_text("A atualizar loja em background (otimizado com cache e threads)...", "#FFF9C4", "#F57F17", widget=self.drop_text_update)
        self.update_idletasks()

        def worker():
            try:
                exclude_unavailable = bool(getattr(self, "exclude_unavailable_var", None) and self.exclude_unavailable_var.get())
                out, n_atual, n_novos, n_intactos, removed = merge_update(export_raw, forn_raw, out_dir, exclude_unavailable=exclude_unavailable)
                self.last_output = Path(out)
                resumo = (
                    f"Atualizados: {n_atual}\nNovos: {n_novos}\n"
                    f"Intactos (so na loja): {n_intactos}\n"
                )
                if exclude_unavailable and removed:
                    resumo += f"Removidos indisponíveis: {removed}\n"
                resumo += f"\nFicheiro: {out}"

                def on_success():
                    self._set_drop_text(resumo, BLUE_100, BLUE_700, widget=self.drop_text_update)
                    self.open_folder_btn.config(state="normal")
                    self.open_folder_btn2.config(state="normal")
                    messagebox.showinfo("Concluido", resumo, parent=self)
                    self.merge_btn.config(state="normal")
                self.after(0, on_success)
            except Exception as exc:
                err_msg = f"Erro inesperado: {exc}"
                def on_err():
                    self._set_drop_text(err_msg, "#FFEBEE", "#C62828", widget=self.drop_text_update)
                    messagebox.showerror(translate("Erro", self.language), err_msg, parent=self)
                    self.merge_btn.config(state="normal")
                self.after(0, on_err)

        threading.Thread(target=worker, daemon=True).start()

    def _browse_output(self):
        d = filedialog.askdirectory(
            title="Selecione a pasta de destino", initialdir=self.out_dir_var.get(),
        )
        if d:
            self.out_dir_var.set(d)

    def _on_drop(self, event):
        files = event.data.strip().strip("{}")
        candidates = files.replace("\r\n", " ").split()
        csv_found = next((f for f in candidates if f.lower().endswith(".csv")), None)
        if csv_found:
            self.path_var.set(csv_found)
            set_last_input_file(csv_found)
            self._update_drop_text(csv_found)
            self._extract_categories_from_file(csv_found)
        else:
            messagebox.showwarning("Arquivo invalido", "Arraste apenas um arquivo .csv.", parent=self)

    def _set_drop_text(self, text, bg, fg, widget=None):
        target = widget or self._status_widget
        if target is None:
            return
        target.config(state="normal", bg=bg, fg=fg)
        target.delete("1.0", "end")
        target.insert("1.0", text)
        target.config(state="disabled")

    def _update_drop_text(self, path):
        self._set_drop_text(
            f"Arquivo: {Path(path).name}", BLUE_100, BLUE_700,
            widget=self._status_widget,
        )

    def _open_folder(self):
        out = self.last_output
        if not out or not out.exists():
            self._set_drop_text("Nenhum resultado recente para abrir.", "#FFEBEE", "#C62828")
            return
        folder = str(out.parent)
        try:
            subprocess.Popen(["explorer.exe", folder])
        except Exception as exc:
            messagebox.showerror("Nao foi possivel abrir", f"Erro ao abrir a pasta:\n{exc}", parent=self)

    # -- gate de licenca ------------------------------------------------

    def _ensure_license(self):
        """
        Garante que existe uma licenca valida antes de qualquer conversao.

        Devolve True quando a licenca actual e valida. Devolve False se o
        utilizador fechou o dialog sem conseguir activar.

        A validacao corre dentro do ciclo do dialog, e nao depois: assim o
        utilizador pode tentar varias licencas seguidas sem sair da
        aplicacao, e o motivo da recusa aparece no proprio ecra onde ele
        esta a arrastar o ficheiro.
        """
        # Verificar se já há uma chave válida guardada no estado
        try:
            from core.license_manager import load_license_state, verify_activation_key
            state = load_license_state()
            saved_key = state.get("activation_key", "").strip()
            if saved_key:
                ok, _ = verify_activation_key(saved_key)
                if ok:
                    self._licensed = True
                    self._license_warning_shown = False
                    return True
        except Exception:
            pass

        # Verificar se já há uma conta SaaS válida guardada no estado
        try:
            from core.license_manager import load_license_state
            state = load_license_state()
            method = state.get("activation_method", "")
            email = state.get("activation_email", "").strip()
            if method == "account" and email:
                self._licensed = True
                self._license_warning_shown = False
                return True
        except Exception:
            pass

        # Verificar se já há um código de dispositivo válido guardado no estado
        try:
            from core.license_manager import load_license_state
            state = load_license_state()
            method = state.get("activation_method", "")
            device_code = state.get("activation_device_code", "").strip()
            if method == "device" and device_code:
                self._licensed = True
                self._license_warning_shown = False
                return True
        except Exception:
            pass

        # Não há chave válida: mostrar dialog para colar nova chave
        try:
            dialog = LicenseDialog(
                self,
                LICENSE_DIR,
                on_submit=self._accept_license,
                on_cancel=self._deny_license,
            )
            dialog.win.lift()
            dialog.win.attributes('-topmost', True)
            dialog.win.after(100, lambda: dialog.win.attributes('-topmost', False))
            self.wait_window(dialog.win)
            return self._licensed
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror(
                "Erro de Licença",
                f"Não foi possível abrir o diálogo de ativação:\n{e}",
                parent=self,
            )
            return False

    def _deny_license(self):
        """Chamado quando o utilizador clica em 'Sair' no diálogo de licença."""
        self._licensed = False
        # Não desabilitar o botão Converter; o utilizador pode clicar novamente para tentar ativar

    def _stored_license_path(self) -> Path:
        """Licença guardada na ultima activacao, ou o caminho por defeito."""
        cached = load_license_state().get("license_path")
        if cached and Path(cached).is_file():
            return Path(cached)
        return LICENSE_DIR / "conversor.lic"

    def _accept_license(self, method: str, value: str, tier: str | None = None) -> tuple[bool, str]:
        """
        Chamado pelo dialog com a chave de ativação colada ou conta SaaS.
        Devolve (ok, message).

        Guarda a chave/conta em %LOCALAPPDATA%/ConversorJumpseller/licenses/conversor.lic
        para sobreviver a reinícios.
        """
        from datetime import datetime, timezone
        from core.license_manager import verify_activation_key

        if method == "account":
            # Ativação via conta SaaS (já validada por verify_saas_account)
            try:
                LICENSE_DIR.mkdir(parents=True, exist_ok=True)
                target = LICENSE_DIR / "conversor.lic"
                account_data = {
                    "method": "account",
                    "email": value,
                    "tier": tier,
                    "activated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                }
                target.write_text(json.dumps(account_data, ensure_ascii=False), encoding="utf-8")
            except OSError as exc:
                messagebox.showwarning(
                    "Aviso",
                    f"Conta válida, mas não foi possível guardá-la:\n{exc}\n"
                    "Faça login novamente na próxima vez que abrir o programa.",
                    parent=self,
                )
            self._licensed = True
            self._license_warning_shown = False
            msg = f"Conta ativa para: {value}"
            self._last_license_message = msg
            # Guardar a conta no estado para sobreviver a reinícios
            try:
                state = load_license_state()
                state["activation_method"] = "account"
                state["activation_email"] = value
                state["activation_tier"] = tier
                save_license_state(data=state)
            except Exception:
                pass
            return True, msg

        if method == "device":
            # Ativação via Código do Dispositivo (já validado por verify_device_code)
            try:
                LICENSE_DIR.mkdir(parents=True, exist_ok=True)
                target = LICENSE_DIR / "conversor.lic"
                device_data = {
                    "method": "device",
                    "device_code": value,
                    "tier": tier,
                    "activated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                }
                target.write_text(json.dumps(device_data, ensure_ascii=False), encoding="utf-8")
            except OSError as exc:
                messagebox.showwarning(
                    "Aviso",
                    f"Código válido, mas não foi possível guardá-lo:\n{exc}\n"
                    "Tente novamente na próxima vez que abrir o programa.",
                    parent=self,
                )
            self._licensed = True
            self._license_warning_shown = False
            msg = f"Dispositivo ativado via código: {value}"
            self._last_license_message = msg
            # Guardar o código no estado para sobreviver a reinícios
            try:
                state = load_license_state()
                state["activation_method"] = "device"
                state["activation_device_code"] = value
                state["activation_tier"] = tier
                save_license_state(data=state)
            except Exception:
                pass
            return True, msg

        ok, reason = verify_activation_key(value)
        if ok:
            try:
                LICENSE_DIR.mkdir(parents=True, exist_ok=True)
                target = LICENSE_DIR / "conversor.lic"
                target.write_text(value, encoding="utf-8")
            except OSError as exc:
                messagebox.showwarning(
                    "Aviso",
                    f"Chave válida, mas não foi possível guardá-la:\n{exc}\n"
                    "Cole novamente a chave na próxima vez que abrir o programa.",
                    parent=self,
                )
            self._licensed = True
            self._license_warning_shown = False
            try:
                data = json.loads(value)
                msg = f"Chave ativa para: {data.get('licensee', '—')}"
            except (OSError, ValueError):
                msg = "Chave ativa"
            self._last_license_message = msg
            # Guardar a chave no estado para sobreviver a reinícios
            try:
                state = load_license_state()
                state["activation_key"] = value
                save_license_state(data=state)
            except Exception:
                pass
            return True, msg
        else:
            self._licensed = False
            self._last_license_message = reason
            return False, reason

    # -- acesso a licenca (botao no rodape) -------------------------------

    def _open_license_window(self):
        """Botão 'Licença…' / 'Renovar Licença': mostra a licença ativa e permite renovar/carregar nova chave."""
        lic_path = self._stored_license_path()
        ok, reason = check_license(lic_path)

        detail = ""
        if lic_path.is_file():
            try:
                data = json.loads(lic_path.read_text(encoding="utf-8"))
                detail = (
                    f"Chave ativa:\n"
                    f"• Loja / Licenciado: {data.get('licensee', '—')}\n"
                    f"• Válida até: {data.get('expires', '—')}\n\n"
                )
            except (OSError, ValueError):
                pass

        # Abre diretamente o diálogo para colar a nova chave de ativação.
        dialog = LicenseDialog(
            self,
            LICENSE_DIR,
            on_submit=self._accept_license,
        )
        self.wait_window(dialog.win)

    def _save_price_line(self, line_key, profit_var, iva_var, shipping_var):
        """Guarda uma linha individual de configuração de preço."""
        try:
            profit_str = profit_var.get().strip().replace(",", ".")
            iva_str = iva_var.get().strip().replace(",", ".")
            shipping_str = shipping_var.get().strip().replace(",", ".")

            profit_pct = None
            iva_pct = None
            shipping = None

            if profit_str:
                try:
                    p = float(profit_str)
                    if p > 0:
                        profit_pct = p
                except ValueError:
                    pass
            if iva_str:
                try:
                    p = float(iva_str)
                    if p >= 0:
                        iva_pct = p
                except ValueError:
                    pass
            if shipping_str:
                try:
                    p = float(shipping_str)
                    if p >= 0:
                        shipping = p
                except ValueError:
                    pass

            from core.field_mapping import get_active_profile
            order = "Lucro, IVA, Portes" if line_key == "line1" else "IVA, Portes, Lucro"

            # Ler estado ativo da checkbox correspondente
            active_var = self._price_line1_active_var if line_key == "line1" else self._price_line2_active_var
            is_active = active_var.get()

            # Construir dicionário da linha com estado ativo
            price_line = {
                "profit_percentage": profit_pct,
                "iva_percentage": iva_pct,
                "shipping_cost": shipping,
                "price_formula": order,
                "active": is_active
            }

            if set_price_settings(profit_percentage=profit_pct, iva_percentage=iva_pct, shipping_cost=shipping, price_formula=order, profile_name=get_active_profile(), price_line=price_line):
                messagebox.showinfo(translate("Guardado", self.language), translate("Configurações de preço guardadas.", self.language), parent=self)
            else:
                messagebox.showerror(translate("Erro", self.language), translate("Não foi possível guardar as configurações de preço.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _toggle_price_line(self, line_key, active_var):
        """Alterna a linha de preço entre ativo e inativo."""
        active_var.set(not active_var.get())

    def _toggle_line1_active(self):
        """Alterna a linha 1 e desmarca a linha 2 (mutuamente exclusivo)."""
        if self._price_line1_active_var.get():
            self._price_line2_active_var.set(False)
            self._save_price_line("line2", self._price_line2_profit_var, self._price_line2_iva_var, self._price_line2_shipping_var)
        self._save_price_line("line1", self._price_line1_profit_var, self._price_line1_iva_var, self._price_line1_shipping_var)

    def _toggle_line2_active(self):
        """Alterna a linha 2 e desmarca a linha 1 (mutuamente exclusivo)."""
        if self._price_line2_active_var.get():
            self._price_line1_active_var.set(False)
            self._save_price_line("line1", self._price_line1_profit_var, self._price_line1_iva_var, self._price_line1_shipping_var)
        self._save_price_line("line2", self._price_line2_profit_var, self._price_line2_iva_var, self._price_line2_shipping_var)

    def _save_price_settings(self):
        """Guarda as configurações de preços."""
        try:
            profit_str = self._price_profit_var.get().strip().replace(",", ".")
            iva_str = self._price_iva_var.get().strip().replace(",", ".")
            shipping_str = self._price_shipping_var.get().strip().replace(",", ".")

            profit_pct = None
            iva_pct = None
            shipping = None

            if profit_str:
                try:
                    p = float(profit_str)
                    if p > 0:
                        profit_pct = p
                except ValueError:
                    pass
            if iva_str:
                try:
                    p = float(iva_str)
                    if p >= 0:
                        iva_pct = p
                except ValueError:
                    pass
            if shipping_str:
                try:
                    p = float(shipping_str)
                    if p >= 0:
                        shipping = p
                except ValueError:
                    pass

            from core.field_mapping import get_active_profile
            if set_price_settings(profit_percentage=profit_pct, iva_percentage=iva_pct, shipping_cost=shipping, price_formula="detailed", profile_name=get_active_profile()):
                messagebox.showinfo(translate("Guardado", self.language), translate("Configurações de preços guardadas para este perfil.", self.language), parent=self)
            else:
                messagebox.showerror(translate("Erro", self.language), translate("Não foi possível guardar as configurações de preços.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}: {e}", parent=self)

    def _auto_save_price_settings(self):
        """Guarda automaticamente as configurações de preços da interface antes de converter."""
        try:
            # Salvar linha 1 (Lucro → IVA → Portes)
            profit_str = self._price_line1_profit_var.get().strip().replace(",", ".")
            iva_str = self._price_line1_iva_var.get().strip().replace(",", ".")
            shipping_str = self._price_line1_shipping_var.get().strip().replace(",", ".")

            profit_pct = None
            iva_pct = None
            shipping = None

            if profit_str:
                try:
                    p = float(profit_str)
                    if p > 0:
                        profit_pct = p
                except ValueError:
                    pass
            if iva_str:
                try:
                    p = float(iva_str)
                    if p >= 0:
                        iva_pct = p
                except ValueError:
                    pass
            if shipping_str:
                try:
                    p = float(shipping_str)
                    if p >= 0:
                        shipping = p
                except ValueError:
                    pass

            from core.field_mapping import get_active_profile, set_price_settings
            set_price_settings(
                profit_percentage=profit_pct,
                iva_percentage=iva_pct,
                shipping_cost=shipping,
                price_formula="Lucro, IVA, Portes",
                profile_name=get_active_profile()
            )

            # Salvar linha 2 (IVA → Portes → Lucro)
            profit_str = self._price_line2_profit_var.get().strip().replace(",", ".")
            iva_str = self._price_line2_iva_var.get().strip().replace(",", ".")
            shipping_str = self._price_line2_shipping_var.get().strip().replace(",", ".")

            profit_pct = None
            iva_pct = None
            shipping = None

            if profit_str:
                try:
                    p = float(profit_str)
                    if p > 0:
                        profit_pct = p
                except ValueError:
                    pass
            if iva_str:
                try:
                    p = float(iva_str)
                    if p >= 0:
                        iva_pct = p
                except ValueError:
                    pass
            if shipping_str:
                try:
                    p = float(shipping_str)
                    if p >= 0:
                        shipping = p
                except ValueError:
                    pass

            set_price_settings(
                profit_percentage=profit_pct,
                iva_percentage=iva_pct,
                shipping_cost=shipping,
                price_formula="IVA, Portes, Lucro",
                profile_name=get_active_profile()
            )
        except Exception:
            pass

    def _open_stripe_checkout(self):
        """Botão 'Comprar Licença': abre a página de pagamento Stripe."""
        open_stripe_checkout(language=self.language)

    def _check_for_updates(self):
        """Botão 'Verificar Atualizações': verifica se há novas versões."""
        check_for_updates(show_message=True, parent=self, language=self.language)

    def _on_auto_update_toggle(self):
        try:
            set_auto_check_updates(self.auto_update_var.get())
        except Exception:
            pass

    def _check_updates_startup(self):
        if not get_auto_check_updates():
            return
        def worker():
            try:
                from core.updater import get_latest_version, _parse_version, get_current_version
                current = get_current_version()
                latest = get_latest_version()
                if latest and _parse_version(latest) > _parse_version(current):
                    def notify():
                        if messagebox.askyesno(
                            translate("Atualização disponível", self.language),
                            f"{translate('Nova versão disponível:', self.language)} {latest}\n\n{translate('Pretende instalar agora?', self.language)}",
                            parent=self
                        ):
                            # Inicia o fluxo de download/instalação silenciosa
                            from core.updater import start_auto_update_flow
                            start_auto_update_flow(latest, parent=self, language=self.language)
                    self.after(0, notify)
            except Exception:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def _refresh_profile_combo(self):
        """Actualiza a lista de fornecedores na dropdown."""
        profiles = list_profiles()
        self.profile_combo["values"] = profiles
        active = get_active_profile()
        if active not in profiles:
            active = profiles[0] if profiles else _PROFILE_DEFAULT
            set_active_profile(active)
        self.profile_var.set(active)

    def _on_profile_change(self, _event=None):
        """Chamado quando o utilizador troca o fornecedor na dropdown."""
        name = self.profile_var.get().strip()
        if name:
            self._set_active_profile_global(name)

    def _new_profile(self):
        """Cria um novo perfil de fornecedor."""
        name = simpledialog.askstring(
            "Novo fornedor",
            "Nome do novo fornedor:",
            parent=self,
        )
        if not name:
            return
        name = name.strip()
        if not name:
            return
        try:
            if save_profile(name, {}) and set_active_profile(name):
                self._refresh_profile_combo()
                messagebox.showinfo(
                    "Fornedor criado",
                    f"Perfil '{name}' criado (mapeamento vazio).\n"
                    "Use o botão 'Mapear Campos...' para configurar os campos.",
                    parent=self,
                )
            else:
                messagebox.showerror(translate("Erro", self.language), translate("Nao foi possivel criar o perfil.", self.language), parent=self)
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}:\n{e}", parent=self)

    def _delete_profile(self):
        """Apaga o perfil de fornedor atualmente selecionado."""
        name = self.profile_var.get().strip()
        if not name:
            return
        try:
            if delete_profile(name):
                self._refresh_profile_combo()
                messagebox.showinfo(translate("Fornedor apagado", self.language), f"{translate('Perfil foi removido.', self.language)}: '{name}'", parent=self)
            else:
                messagebox.showwarning(
                    "Nao foi possivel apagar",
                    "Nao e possivel apagar o unico perfil existente.", parent=self,
                )
        except Exception as e:
            messagebox.showerror(translate("Erro", self.language), f"{translate('Erro', self.language)}:\n{e}", parent=self)

    def _open_field_mapping(self):
        """Botão 'Mapear Campos...': abre o diálogo de mapeamento de campos."""
        current_mapping = load_field_mapping()
        detected_mapping = {}
        # Try to auto-detect from selected file if available
        try:
            selected_file = self.path_var.get().strip().strip('"').strip("'")
            if selected_file and os.path.isfile(selected_file):
                headers, _ = _read_csv_any_delimiter(selected_file)
                detected_mapping = _detect_field_mapping_from_headers(headers)
        except Exception:
            detected_mapping = {}
        # Also try for update tab files
        if not detected_mapping:
            try:
                fornecedor_file = self.fornecedor_var.get().strip().strip('"').strip("'")
                if fornecedor_file and os.path.isfile(fornecedor_file):
                    headers, _ = _read_csv_any_delimiter(fornecedor_file)
                    detected_mapping = _detect_field_mapping_from_headers(headers)
            except Exception:
                detected_mapping = {}

        dialog = FieldMappingDialog(self, current_mapping, detected_mapping)
        result = dialog.show()
        if result is not None:
            messagebox.showinfo(
                "Mapeamento atualizado",
                "O mapeamento de campos foi atualizado.\n"
                "A próxima conversão usará as novas configurações.",
                parent=self,
            )

    def _confirmar_fornecedor_ao_converter(self) -> bool | None:
        """Pede confirmação do fornecedor/prefixo antes de converter.

        Devolve True se o utilizador confirmou (com o perfil ativo ou um escolhido
        no diálogo), False se cancelou, None em erro.
        """
        if not hasattr(self, "language"):
            return True

        try:
            perfis = list_profiles()
            if not perfis:
                return None
            ativo = get_active_profile()
        except Exception:
            return None

        if ativo not in perfis:
            ativo = perfis[0]

        dialog = tk.Toplevel(self)
        dialog.title(translate("Confirmar Fornecedor", self.language))
        dialog.transient(self)
        dialog.grab_set()
        dialog.geometry("420x260")
        dialog.minsize(360, 220)
        dialog.columnconfigure(0, weight=1)

        resultado = {"confirmado": False, "perfil": None}

        frame = ttk.LabelFrame(
            dialog, text=translate("Fornecedor ativo", self.language), padding=(14, 10)
        )
        frame.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 4))
        frame.columnconfigure(1, weight=1)

        fornecedor_var = tk.StringVar(master=dialog, value=ativo)
        prefixo_var = tk.StringVar(master=dialog, value=get_sku_prefix(ativo))

        def _atualizar_prefixo(_event=None):
            prefixo_var.set(get_sku_prefix(fornecedor_var.get().strip()))

        ttk.Label(frame, text=translate("Fornecedor:", self.language)).grid(
            row=0, column=0, sticky="w", padx=(0, 6), pady=4
        )
        combo = ttk.Combobox(
            frame, textvariable=fornecedor_var, state="readonly",
            values=perfis, width=28,
        )
        combo.grid(row=0, column=1, sticky="ew", pady=4)
        combo.bind("<<ComboboxSelected>>", _atualizar_prefixo)

        ttk.Label(frame, text=translate("Prefixo SKU", self.language)).grid(
            row=1, column=0, sticky="w", padx=(0, 6), pady=4
        )
        ttk.Label(
            frame, textvariable=prefixo_var,
            font=("Segoe UI", 10, "bold"), foreground=BLUE_700,
        ).grid(row=1, column=1, sticky="w", pady=4)

        btn_frame = ttk.Frame(dialog)
        btn_frame.grid(row=1, column=0, sticky="ew", padx=12, pady=(8, 12))

        def _confirmar():
            resultado["perfil"] = fornecedor_var.get().strip()
            resultado["confirmado"] = True
            dialog.destroy()

        def _cancelar():
            resultado["confirmado"] = False
            dialog.destroy()

        ttk.Button(
            btn_frame, text=translate("Cancelar", self.language), command=_cancelar
        ).pack(side="left")
        ttk.Button(
            btn_frame, text=translate("Converter", self.language), command=_confirmar
        ).pack(side="right")

        dialog.bind("<Escape>", lambda _e: _cancelar())
        dialog.protocol("WM_DELETE_WINDOW", _cancelar)

        dialog.wait_window()

        if not resultado["confirmado"]:
            return False

        try:
            escolhido = resultado["perfil"] or ""
            if escolhido and escolhido != get_active_profile():
                self._set_active_profile_global(escolhido)
            # O prefixo aplicado é sempre get_sku_prefix(get_active_profile()),
            # que o convert_row já lê sozinho.
            return True
        except Exception as exc:
            messagebox.showerror(
                translate("Erro", self.language),
                f"{translate('Erro ao propagar fornecedor:', self.language)} {exc}",
                parent=self,
            )
            return None

    def _ask_conversion_mode(self) -> str | None:
        """Pede ao utilizador qual o modo de conversão (Categorias I, M, Destaques, Marcas ou Todas)."""
        dialog = tk.Toplevel(self)
        dialog.title(translate("Modo de Conversão", self.language))
        dialog.geometry("450x300")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()

        mode_var = tk.StringVar(value="all")

        ttk.Label(
            dialog,
            text=translate("Selecione o que pretende converter:", self.language),
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", padx=20, pady=(16, 12))

        modes = [
            ("all", translate("Todas as regras / Conversão completa", self.language)),
            ("categorias_i", translate("Categorias I (Regras individuais)", self.language)),
            ("categorias_m", translate("Categorias M (Mapeamento massivo)", self.language)),
            ("destaques", translate("Destaques (Apenas destaques)", self.language)),
            ("marcas", translate("Marcas (Apenas marcas)", self.language)),
        ]

        for val, label in modes:
            ttk.Radiobutton(
                dialog, text=label, variable=mode_var, value=val
            ).pack(anchor="w", padx=30, pady=4)

        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(fill="x", padx=20, pady=(20, 16))

        result = {"mode": None}

        def _ok():
            result["mode"] = mode_var.get()
            dialog.destroy()

        def _cancel():
            result["mode"] = None
            dialog.destroy()

        ttk.Button(btn_frame, text=translate("Cancelar", self.language), command=_cancel, width=12).pack(side="left")
        ttk.Button(btn_frame, text=translate("Converter", self.language), command=_ok, width=15).pack(side="right")

        dialog.bind("<Escape>", lambda _e: _cancel())
        dialog.protocol("WM_DELETE_WINDOW", _cancel)
        self.wait_window(dialog)
        return result["mode"]

    def _convert(self):
        if not self._ensure_license():
            return
        raw = self.path_var.get().strip().strip('"').strip("'")
        if not raw:
            messagebox.showwarning("Campo vazio", "Selecione ou digite um arquivo CSV primeiro.", parent=self)
            return

        confirmacao = self._confirmar_fornecedor_ao_converter()
        if confirmacao is not True:
            return

        conversion_mode = self._ask_conversion_mode()
        if conversion_mode is None:
            return

        filter_to_rules_only = False
        if conversion_mode == "all" and has_category_rules():
            resp = messagebox.askyesnocancel(
                translate("Tipo de Conversão", self.language),
                translate(
                    "Existem regras de Categorias configuradas nos separadores.\n\n"
                    "Sim: converter apenas as linhas com regras inseridas.\n"
                    "Não: converter todas as linhas (conversão completa).\n"
                    "Cancelar: cancelar a conversão.",
                    self.language
                ),
                parent=self
            )
            if resp is None:  # Cancelar
                return
            filter_to_rules_only = resp  # True = Sim (apenas regras), False = Não (completa)
        elif conversion_mode != "all":
            filter_to_rules_only = True

        self._auto_save_price_settings()
        self.convert_btn.config(state="disabled")
        self._set_drop_text("A processar conversão em background (otimizado com cache e threads)...", "#FFF9C4", "#F57F17", widget=self._status_widget)
        self.update_idletasks()

        def worker():
            try:
                import time
                start_time = time.time()
                out_dir = self.out_dir_var.get()
                exclude_unavailable = bool(getattr(self, "exclude_unavailable_var", None) and self.exclude_unavailable_var.get())
                filter_mapped_only = bool(getattr(self, "_filter_mapped_only_var", None) and self._filter_mapped_only_var.get())
                n, out, removed, removed_not_mapped, removed_not_rule = process_csv(
                    raw, out_dir,
                    exclude_unavailable=exclude_unavailable,
                    filter_mapped_only=filter_mapped_only,
                    filter_to_rules_only=filter_to_rules_only,
                    conversion_mode=conversion_mode,
                )
                elapsed = time.time() - start_time
                if elapsed < 60:
                    time_str = f"{elapsed:.1f} segundos"
                else:
                    mins = int(elapsed // 60)
                    secs = int(elapsed % 60)
                    time_str = f"{mins}m {secs}s"

                self.last_output = Path(out)
                status_msg = f"Concluído: {n} linha(s) em {time_str} -> {self.last_output.name}"
                if removed_not_mapped > 0:
                    status_msg += f" (ignorado(s) não mapeado(s): {removed_not_mapped})"
                if removed_not_rule > 0:
                    status_msg += f" (ignorado(s) sem regra: {removed_not_rule})"
                if exclude_unavailable and removed:
                    status_msg += f" | Removidos indisponíveis: {removed}"

                def on_success():
                    self._set_drop_text(
                        status_msg,
                        BLUE_100, BLUE_700, widget=self._status_widget,
                    )
                    self.open_folder_btn.config(state="normal")
                    info_msg = f"{n} linha(s) convertida(s) com sucesso em {time_str}!\nFicheiro guardado em:\n{out}"
                    if exclude_unavailable:
                        info_msg += f"\n\nProdutos indisponíveis removidos (stock 0 / not-available): {removed}"
                    if removed_not_rule > 0:
                        info_msg += f"\n\nLinhas ignoradas (sem regra correspondente): {removed_not_rule}"
                    info_msg += "\n\nAbrir pasta do resultado abaixo."
                    messagebox.showinfo("Concluído", info_msg, parent=self)
                    self.convert_btn.config(state="normal")
                self.after(0, on_success)
            except FileNotFoundError as exc:
                err_msg = str(exc)
                def on_err1():
                    self._set_drop_text(err_msg, ERROR_BG, ERROR_FG, widget=self._status_widget)
                    messagebox.showerror(translate("Erro", self.language), err_msg, parent=self)
                    self.convert_btn.config(state="normal")
                self.after(0, on_err1)
            except Exception as exc:
                err_msg = f"Erro inesperado: {exc}"
                def on_err2():
                    self._set_drop_text(err_msg, ERROR_BG, ERROR_FG, widget=self._status_widget)
                    messagebox.showerror(translate("Erro", self.language), err_msg, parent=self)
                    self.convert_btn.config(state="normal")
                self.after(0, on_err2)

        threading.Thread(target=worker, daemon=True).start()


if __name__ == "__main__":
    app = App()
    app._licensed = False
    app._last_license_message = ""
    app.update_idletasks()
    app.lift()
    app.attributes('-topmost', True)
    app.after(100, lambda: app.attributes('-topmost', False))

    # Verificar licença após o mainloop começar (evita travar na inicialização)
    def _check_license_on_start():
        if not app._ensure_license():
            app.convert_btn.config(state="disabled")
        app.lift()
        app.attributes('-topmost', True)
        app.after(100, lambda: app.attributes('-topmost', False))

    app.after(200, _check_license_on_start)
    app.mainloop()