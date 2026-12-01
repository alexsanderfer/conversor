import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from gui.csv_converter_gui import _calc_price
from core.field_mapping import set_price_settings, get_price_settings, set_active_profile

def test_price_calculations():
    print("Testando cálculos de preços com lucro estimado, desconto, lucro obtido e IVA...")
    set_active_profile("Default")

    # Teste 1: Custo 100.00, Lucro estimado 40%, Desconto 15% -> Lucro obtido 25%, IVA 23% (Preço » Lucro obtido » IVA)
    # Cálculo: (100 * 1.25) * 1.23 = 125 * 1.23 = 153.75
    set_price_settings(profit_percentage=40.0, discount_percentage=15.0, iva_percentage=23.0, price_formula="Lucro, IVA, Portes")
    res = _calc_price("100.00")
    print(f"Custo 100, Lucro est 40%, Desc 15% (Obtido 25%), IVA 23% -> Resultado: {res} (Esperado: 153.75)")
    assert float(res) == 153.75, f"Esperado 153.75, obtido {res}"

    print("Todos os testes de preços passaram com sucesso!")

if __name__ == "__main__":
    test_price_calculations()
