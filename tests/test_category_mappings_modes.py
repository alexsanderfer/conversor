#!/usr/bin/env python3
"""
Testes unitários para os 3 modos de mapeamento de categorias, limpeza total e mapa de categorias.
"""

import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from gui.csv_converter_gui import build_categories
from core.field_mapping import (
    add_massive_category_rule, get_massive_category_rules, set_massive_category_rules,
    clear_keyword_rules
)


class TestCategoryMappingModes(unittest.TestCase):
    """Testa os três modos de mapeamento de categorias e funções auxiliares."""

    def setUp(self):
        set_massive_category_rules([])

    def test_mapping_modes_persistence(self):
        """Verifica se o modo de mapeamento (mapping_mode) é guardado corretamente na regra."""
        add_massive_category_rule(
            category_group="Informatica - Portateis",
            parent_category="Loja Tech",
            mapping_mode=1
        )
        rules = get_massive_category_rules()
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0]["mapping_mode"], 1)

    def test_mode_1_conversion(self):
        """Modo 1: Agrupa subcategorias na categoria pai sem enviar a categoria única."""
        add_massive_category_rule(
            category_group="Informatica",
            parent_category="Tecnologia",
            mapping_mode=1
        )
        # Atualizar source_categories para cobrir a família
        rules = get_massive_category_rules()
        rules[0]["source_categories"] = ["Informatica"]
        set_massive_category_rules(rules)

        row = {
            "familia_principal": "Informatica",
            "sub_familia": "Portateis",
            "sub_sub_familia": "MacBook"
        }
        res = build_categories(row, mapping={})
        # Modo 1 espera: "Tecnologia/Portateis" e "Tecnologia/Portateis/MacBook" (sem "Tecnologia/Informatica")
        self.assertIn("Tecnologia/Portateis", res)
        self.assertNotIn("Tecnologia/Informatica", res)

    def test_mode_3_conversion(self):
        """Modo 3: Envia apenas a subcategoria diretamente sob a categoria pai."""
        add_massive_category_rule(
            category_group="Informatica",
            parent_category="Tecnologia",
            mapping_mode=3
        )
        rules = get_massive_category_rules()
        rules[0]["source_categories"] = ["Informatica"]
        set_massive_category_rules(rules)

        row = {
            "familia_principal": "Informatica",
            "sub_familia": "Portateis",
            "sub_sub_familia": ""
        }
        res = build_categories(row, mapping={})
        # Modo 3 espera apenas "Tecnologia/Portateis"
        self.assertEqual(res, "Tecnologia/Portateis")

    def test_individual_mapping_mode_3_subcat_only(self):
        """Verifica se add_keyword_rule aceita subcategoria sem categoria principal (Modo 3)."""
        from core.field_mapping import add_keyword_rule, get_keyword_rules, set_keyword_rules
        set_keyword_rules([])
        success = add_keyword_rule("", "Apple > iPhone", "iPhones", priority=10, mapping_mode=3)
        self.assertTrue(success)
        rules = get_keyword_rules()
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0]["category"], "")
        self.assertEqual(rules[0]["subcategory"], "Apple > iPhone")
        self.assertEqual(rules[0]["parent_category"], "iPhones")
        self.assertEqual(rules[0]["mapping_mode"], 3)

    def test_individual_mapping_mode_3_conversion(self):
        """Verifica se uma regra de Mapeamento 3 (individual por subcategoria) converte corretamente a linha."""
        from core.field_mapping import add_keyword_rule, set_keyword_rules, set_category_settings, get_compiled_keyword_rules
        set_keyword_rules([])
        set_category_settings(new_categories=[])
        set_massive_category_rules([])
        add_keyword_rule("", "Informatica > Portateis", "Tecnologia", priority=10, mapping_mode=3)
        row = {
            "familia_principal": "Informatica",
            "sub_familia": "Portateis",
            "sub_sub_familia": ""
        }
        compiled = get_compiled_keyword_rules()
        res = build_categories(row, mapping={}, compiled_rules=compiled)
        self.assertEqual(res, "Tecnologia/Portateis")

    def test_mapping_mode_4_conversion(self):
        """Mapeamento 4: A categoria e subcategoria do fornecedor desaparecem; segue-se a sub-subcategoria."""
        from core.field_mapping import add_keyword_rule, set_keyword_rules, set_category_settings, get_compiled_keyword_rules
        set_keyword_rules([])
        set_category_settings(new_categories=[])
        set_massive_category_rules([])
        add_keyword_rule("", "BLUETOOTH", "Loja - Informática e Acessórios > RECONDICIONADOS PRO", priority=10, mapping_mode=4)
        row = {
            "familia_principal": "SOM E LUZ",
            "sub_familia": "COLUNAS",
            "sub_sub_familia": "BLUETOOTH"
        }
        compiled = get_compiled_keyword_rules()
        res = build_categories(row, mapping={}, compiled_rules=compiled)
        self.assertEqual(res, "Loja - Informática e Acessórios/RECONDICIONADOS PRO/BLUETOOTH")
        import tempfile
        from gui.csv_converter_gui import process_csv
        add_massive_category_rule(
            category_group="Informatica",
            parent_category="Tecnologia",
            mapping_mode=2
        )
        rules = get_massive_category_rules()
        rules[0]["source_categories"] = ["Informatica"]
        set_massive_category_rules(rules)

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "input.csv"
            csv_path.write_text(
                "Referência;Nome;Preço;Stock;Família Principal;Sub-Família\n"
                "REF1;Portátil;100;10;Informatica;Portáteis\n"
                "REF2;Camisa;50;5;Moda;Vestuário\n",
                encoding="utf-8-sig"
            )
            n, out_path, removed_unav, removed_not_mapped, removed_not_rule = process_csv(
                str(csv_path), output_dir=tmpdir, filter_to_rules_only=True
            )
            # Apenas 1 linha (Informatica) deve passar, Moda deve ser filtrada
            self.assertEqual(n, 1)
            self.assertEqual(removed_not_rule, 1)


if __name__ == "__main__":
    unittest.main()
