# Design: Remodelação da Aba "Categorias I" e Pré-visualização com Regras Aplicadas

## Intent and Why
O utilizador solicitou ajustar a aba "Categorias I" (Categorias Individuais) do mapeamento de categorias na GUI Tkinter para:
1. Corrigir a ordem e disposição dos 3 mapeamentos (Mapeamento 1, Mapeamento 2, Mapeamento 3), alinhando com a imagem de referência e especificações exatas.
2. Organizar os botões e instruções de remoção ("Selecione uma regra para a remover ou apague tudo.", [Remover Regra], [Apagar Tudo]).
3. Adicionar uma pré-visualização (preview) ao lado da lista de regras da conversão com as regras aplicadas (Task 2).

## Goals
- **Mapeamento 1**: "Uma categoria única vai para a categoria pai. Junta a categoria e todas as subcategorias e sub-subcategorias." (Campos: Cat., Pai, Adicionar | mapping_mode = 2).
- **Mapeamento 2**: "Todas as subcategorias são agrupadas numa categoria pai. Junta todas as subcategorias diretamente numa categoria pai sem a categoria." (Campos: Cat., Pai, Adicionar | mapping_mode = 1).
- **Mapeamento 3**: "Uma subcategoria única vai para a categoria pai. Uma só linha da subcategoria escolhida vai para a categoria pai." (Campos: subcat., Pai, Adicionar | mapping_mode = 3).
- **Instrução e Botões**: Texto `"Selecione uma regra para a remover ou apague tudo."` ao lado dos botões `Remover Regra` e `Apagar Tudo`.
- **Task 2**: Treeview de pré-visualização ao lado da lista de regras configuradas na aba "Categorias I", atualizada em tempo real quando as regras ou ficheiro mudam.
- **Português Europeu**: Manter toda a terminologia em português europeu.

## Non-Goals
- Alterar o motor central de conversão de CSVs ou a aba "Categorias M" (Massivas).
- Modificar o licenciamento ou outros fluxos de Jumpseller.

## Approach
Reestruturar o método `_build_tab_caturas_individuais` em `gui/csv_converter_gui.py` usando frames organizados em grelha ou linhas limpas para os 3 mapeamentos, adicionar o container com o label instrucional e botões de remoção/apagar tudo, e criar uma pré-visualização lado a lado com a listagem de regras.
