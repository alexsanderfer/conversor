import { useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import "./App.css";

interface PreviewData {
  headers: string[];
  rows: Record<string, string>[];
  total_rows: number;
}

type TabType =
  | "fornecedores"
  | "novo_ficheiro"
  | "atualizar_loja"
  | "lucro_taxas"
  | "prefixo_sku"
  | "categorias_i"
  | "categorias_m"
  | "destaques"
  | "marcas"
  | "definicoes"
  | "sobre";

export default function App() {
  const [activeTab, setActiveTab] = useState<TabType>("novo_ficheiro");

  // Fornecedores State
  const [profiles, setProfiles] = useState<string[]>(["Padrão", "Viptronica"]);
  const [activeProfile, setActiveProfile] = useState<string>("Viptronica");
  const [newProfileName, setNewProfileName] = useState("");

  // Novo Ficheiro State
  const [filePath, setFilePath] = useState("");
  const [previewData, setPreviewData] = useState<PreviewData | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [excludeUnavailable, setExcludeUnavailable] = useState(false);
  const [conversionResult, setConversionResult] = useState<string | null>(null);

  // Lucro e Taxas State
  const [profitMargin, setProfitMargin] = useState("40.0");
  const [vatRate, setVatRate] = useState("23.0");
  const [vatRegime, setVatRegime] = useState<"company" | "exempt">("exempt");
  const [calcSequence, setCalcSequence] = useState<"profit_then_vat" | "vat_then_profit">("vat_then_profit");

  // Prefixo SKU State
  const [skuPrefix, setSkuPrefix] = useState("VIP-");

  // Destino
  const [destFolder, setDestFolder] = useState("C:/Users/Alexsander/Downloads");

  async function handleLoadPreview() {
    if (!filePath) return;
    setLoadingPreview(true);
    try {
      const res = await invoke<PreviewData>("load_csv_preview", { filePath });
      setPreviewData(res);
    } catch (e) {
      alert("Erro ao carregar pré-visualização: " + e);
    } finally {
      setLoadingPreview(false);
    }
  }

  async function handleConvert() {
    if (!filePath) {
      alert("Selecione um ficheiro CSV de entrada.");
      return;
    }
    try {
      const res = await invoke<{ rows_written: number; output_path: string }>("convert_csv_file", {
        config: {
          input_path: filePath,
          exclude_unavailable: excludeUnavailable,
          filter_mapped_only: false,
        }
      });
      setConversionResult(`Conversão concluída! ${res.rows_written} linhas gravadas em: ${res.output_path}`);
    } catch (e) {
      alert("Erro na conversão: " + e);
    }
  }

  const tabs: { id: TabType; label: string }[] = [
    { id: "fornecedores", label: "Fornecedores" },
    { id: "novo_ficheiro", label: "Novo Ficheiro" },
    { id: "atualizar_loja", label: "Atualizar Loja" },
    { id: "lucro_taxas", label: "Lucro e Taxas" },
    { id: "prefixo_sku", label: "Prefixo SKU" },
    { id: "categorias_i", label: "Categorias I" },
    { id: "categorias_m", label: "Categorias M" },
    { id: "destaques", label: "Destaques" },
    { id: "marcas", label: "Marcas" },
    { id: "definicoes", label: "Definições" },
    { id: "sobre", label: "Sobre" },
  ];

  return (
    <div className="min-h-screen bg-[#121417] text-[#e2e8f0] flex flex-col font-sans select-none">
      {/* Top Header / Launcher Bar */}
      <header className="bg-[#1a1d24] border-b border-[#2a2e39] px-6 py-3 flex items-center justify-between shadow-lg">
        <div className="flex items-center space-x-3">
          <div className="bg-emerald-600 text-white px-3 py-1 rounded font-bold text-sm tracking-wider uppercase shadow-inner">
            {activeProfile}
          </div>
          <span className="text-sm font-medium text-slate-300">Conversor Jumpseller & Multi-Loja (Rust + Tauri v2)</span>
        </div>
        <div className="flex items-center space-x-3">
          <button
            onClick={() => setActiveTab("sobre")}
            className="bg-emerald-600 hover:bg-emerald-500 text-white px-4 py-1.5 rounded text-xs font-bold uppercase tracking-wider transition shadow"
          >
            Comprar Licença
          </button>
        </div>
      </header>

      {/* Navigation Tabs Bar */}
      <nav className="bg-[#161920] border-b border-[#2a2e39] px-4 py-2 flex space-x-1 overflow-x-auto">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`px-4 py-2 rounded text-xs font-semibold uppercase tracking-wider transition ${
              activeTab === tab.id
                ? "bg-blue-600 text-white shadow-md"
                : "text-slate-400 hover:bg-[#20242e] hover:text-slate-200"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {/* Main Content Area */}
      <main className="flex-1 p-6 flex flex-col gap-6 overflow-y-auto">
        {/* Fornecedores Tab */}
        {activeTab === "fornecedores" && (
          <div className="bg-[#1a1d24] p-6 rounded-lg border border-[#2a2e39] space-y-6">
            <div>
              <h2 className="text-md font-bold text-slate-200">Gestão de Fornecedores (Perfis)</h2>
              <p className="text-xs text-slate-400 mt-1">
                Aqui pode criar novos fornecedores, remover fornecedores antigos ou selecionar qual o fornecedor ativo no momento.
              </p>
            </div>
            <div className="flex items-center gap-4">
              <span className="text-xs font-semibold text-slate-300">Novo Fornecedor:</span>
              <input
                type="text"
                value={newProfileName}
                onChange={(e) => setNewProfileName(e.target.value)}
                className="bg-[#121417] border border-[#2a2e39] rounded px-3 py-1.5 text-xs text-slate-200 w-64 focus:outline-none focus:border-blue-500"
              />
              <button
                onClick={() => {
                  if (newProfileName && !profiles.includes(newProfileName)) {
                    setProfiles([...profiles, newProfileName]);
                    setNewProfileName("");
                  }
                }}
                className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-1.5 rounded text-xs font-semibold transition"
              >
                Adicionar Fornecedor
              </button>
            </div>
            <div>
              <span className="text-xs font-semibold text-slate-400 mb-2 block">Fornecedores existentes (duplo clique ou botão para definir como ativo):</span>
              <div className="bg-[#121417] border border-[#2a2e39] rounded-lg p-4 h-64 overflow-y-auto space-y-2">
                {profiles.map((p) => (
                  <div
                    key={p}
                    onClick={() => setActiveProfile(p)}
                    className={`flex items-center justify-between p-2 rounded cursor-pointer transition ${
                      activeProfile === p ? "bg-blue-600/20 border border-blue-500 text-white" : "hover:bg-[#20242e] text-slate-300"
                    }`}
                  >
                    <span className="text-xs font-medium">{p}</span>
                    {activeProfile === p && <span className="text-[10px] bg-blue-600 text-white px-2 py-0.5 rounded uppercase font-bold">Ativo</span>}
                  </div>
                ))}
              </div>
            </div>
            <div className="flex gap-3">
              <button
                onClick={() => alert(`Fornecedor ${activeProfile} definido como ativo.`)}
                className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-2 rounded text-xs font-semibold transition"
              >
                Definir como Ativo
              </button>
              <button
                onClick={() => {
                  if (profiles.length > 1) {
                    setProfiles(profiles.filter(p => p !== activeProfile));
                    setActiveProfile(profiles[0]);
                  } else {
                    alert("Não pode eliminar o único fornecedor.");
                  }
                }}
                className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-2 rounded text-xs font-semibold transition"
              >
                Eliminar Fornecedor
              </button>
            </div>
          </div>
        )}

        {/* Novo Ficheiro Tab */}
        {activeTab === "novo_ficheiro" && (
          <div className="space-y-6 flex-1 flex flex-col">
            <div className="bg-[#1a1d24] p-4 rounded-lg border border-[#2a2e39] flex items-center gap-4">
              <span className="text-xs font-semibold text-slate-300 whitespace-nowrap">Arquivo CSV de entrada:</span>
              <input
                type="text"
                value={filePath}
                onChange={(e) => setFilePath(e.target.value)}
                placeholder="C:/caminho/para/fornecedor.csv"
                className="flex-1 bg-[#121417] border border-[#2a2e39] rounded px-3 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-blue-500"
              />
              <button
                onClick={handleLoadPreview}
                disabled={loadingPreview}
                className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-1.5 rounded text-xs font-semibold transition"
              >
                {loadingPreview ? "A carregar..." : "Escolher arquivo..."}
              </button>
              <button
                onClick={() => { setFilePath(""); setPreviewData(null); }}
                className="bg-[#20242e] hover:bg-[#2a2e39] text-slate-300 px-4 py-1.5 rounded text-xs font-semibold transition"
              >
                Limpar
              </button>
            </div>

            {/* Split View: Original vs Convertido */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 flex-1">
              <div className="bg-[#1a1d24] border border-[#2a2e39] rounded-lg p-4 flex flex-col">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2">📁 CSV Original</h3>
                <div className="flex-1 bg-[#121417] border border-[#2a2e39] rounded p-3 overflow-auto max-h-[450px]">
                  {previewData ? (
                    <table className="w-full text-left text-[11px] text-slate-300">
                      <thead>
                        <tr className="border-b border-[#2a2e39]">
                          {previewData.headers.map((h, i) => <th key={i} className="p-1">{h}</th>)}
                        </tr>
                      </thead>
                      <tbody>
                        {previewData.rows.map((r, ri) => (
                          <tr key={ri} className="border-b border-[#2a2e39]/30">
                            {previewData.headers.map((h, ci) => <td key={ci} className="p-1 truncate max-w-[120px]">{r[h]}</td>)}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <span className="text-xs text-slate-500 italic">Nenhum ficheiro carregado</span>
                  )}
                </div>
              </div>

              <div className="bg-[#1a1d24] border border-[#2a2e39] rounded-lg p-4 flex flex-col">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2">⚙️ PREVIEW CONVERTIDO (Jumpseller)</h3>
                <div className="flex-1 bg-[#121417] border border-[#2a2e39] rounded p-3 overflow-auto max-h-[450px]">
                  <span className="text-xs text-slate-500 italic">Nenhum ficheiro convertido</span>
                </div>
              </div>
            </div>

            {/* Bottom Actions for Novo Ficheiro */}
            <div className="bg-[#1a1d24] p-4 rounded-lg border border-[#2a2e39] flex items-center justify-between">
              <label className="flex items-center space-x-2 text-xs text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={excludeUnavailable}
                  onChange={(e) => setExcludeUnavailable(e.target.checked)}
                  className="rounded bg-[#121417] border-[#2a2e39]"
                />
                <span>RETIRAR PRODUTOS INDISPONÍVEIS (stock 0 / not-available)</span>
              </label>

              <div className="flex items-center gap-3">
                <button className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-1.5 rounded text-xs font-semibold transition">
                  Mapear Campos...
                </button>
                <button
                  onClick={handleConvert}
                  className="bg-blue-600 hover:bg-blue-500 text-white px-6 py-1.5 rounded text-xs font-bold transition shadow"
                >
                  Converter
                </button>
                <button className="bg-[#20242e] hover:bg-[#2a2e39] text-slate-300 px-4 py-1.5 rounded text-xs font-semibold transition">
                  Sair
                </button>
              </div>
            </div>

            {conversionResult && (
              <div className="bg-emerald-950/40 border border-emerald-800 p-3 rounded text-xs text-emerald-300">
                {conversionResult}
              </div>
            )}
          </div>
        )}

        {/* Atualizar Loja Tab */}
        {activeTab === "atualizar_loja" && (
          <div className="space-y-6">
            <div className="bg-[#1a1d24] p-4 rounded-lg border border-[#2a2e39] space-y-3">
              <div className="flex items-center gap-4">
                <span className="text-xs font-semibold text-slate-300 w-44">Export da loja (Jumpseller):</span>
                <input type="text" className="flex-1 bg-[#121417] border border-[#2a2e39] rounded px-3 py-1 text-xs text-slate-200" />
                <button className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-1 rounded text-xs font-semibold">Escolher arquivo...</button>
              </div>
              <div className="flex items-center gap-4">
                <span className="text-xs font-semibold text-slate-300 w-44">Novo ficheiro do fornecedor:</span>
                <input type="text" className="flex-1 bg-[#121417] border border-[#2a2e39] rounded px-3 py-1 text-xs text-slate-200" />
                <button className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-1 rounded text-xs font-semibold">Escolher arquivo...</button>
              </div>
              <p className="text-[11px] text-slate-400 italic">
                Os produtos cujo SKU existe na loja recebem o Permalink e sao atualizados. Os que só existem no fornecedor são criados (sem Permalink). Os que só existem na loja ficam intactos.
              </p>
            </div>
            <div className="flex justify-end gap-3">
              <button className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-1.5 rounded text-xs font-semibold">Mapear Campos...</button>
              <button className="bg-blue-600 hover:bg-blue-500 text-white px-6 py-1.5 rounded text-xs font-bold">Atualizar loja</button>
            </div>
          </div>
        )}

        {/* Lucro e Taxas Tab */}
        {activeTab === "lucro_taxas" && (
          <div className="bg-[#1a1d24] p-6 rounded-lg border border-[#2a2e39] space-y-6">
            <div>
              <h2 className="text-sm font-bold text-slate-200">1. Configuração de preços e IVA (por perfil).</h2>
              <div className="flex items-center gap-6 mt-3">
                <div className="flex items-center gap-2">
                  <span className="text-xs text-slate-400">Lucro estimado %:</span>
                  <input type="text" value={profitMargin} onChange={(e) => setProfitMargin(e.target.value)} className="w-20 bg-[#121417] border border-[#2a2e39] rounded px-2 py-1 text-xs text-center" />
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs text-slate-400">IVA %:</span>
                  <input type="text" value={vatRate} onChange={(e) => setVatRate(e.target.value)} className="w-20 bg-[#121417] border border-[#2a2e39] rounded px-2 py-1 text-xs text-center" />
                </div>
                <button className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-1 rounded text-xs font-semibold">Guardar</button>
              </div>
            </div>

            <div>
              <h2 className="text-sm font-bold text-slate-200">2. Selecionar o regime de IVA</h2>
              <div className="space-y-2 mt-3">
                <label className="flex items-center space-x-3 text-xs text-slate-300">
                  <input type="radio" name="vat" checked={vatRegime === "company"} onChange={() => setVatRegime("company")} />
                  <span>a) Empresa com IVA</span>
                </label>
                <label className="flex items-center space-x-3 text-xs text-slate-300">
                  <input type="radio" name="vat" checked={vatRegime === "exempt"} onChange={() => setVatRegime("exempt")} />
                  <span>b) Isenta de IVA</span>
                </label>
              </div>
            </div>

            <div>
              <h2 className="text-sm font-bold text-slate-200">3. Selecionar a sequência de aplicação:</h2>
              <div className="space-y-2 mt-3">
                <label className="flex items-center space-x-3 text-xs text-slate-300">
                  <input type="radio" name="seq" checked={calcSequence === "profit_then_vat"} onChange={() => setCalcSequence("profit_then_vat")} />
                  <span>a) Preço » Lucro obtido » IVA</span>
                </label>
                <label className="flex items-center space-x-3 text-xs text-slate-300">
                  <input type="radio" name="seq" checked={calcSequence === "vat_then_profit"} onChange={() => setCalcSequence("vat_then_profit")} />
                  <span>b) Preço » IVA » Lucro obtido</span>
                </label>
              </div>
            </div>
          </div>
        )}

        {/* Prefixo SKU Tab */}
        {activeTab === "prefixo_sku" && (
          <div className="bg-[#1a1d24] p-6 rounded-lg border border-[#2a2e39] space-y-4">
            <h2 className="text-sm font-bold text-slate-200">Prefixo SKU</h2>
            <p className="text-xs text-slate-400">O prefixo SKU é usado para certificar quem é o fornecedor dos produtos numa venda...</p>
            <div className="flex items-center gap-4">
              <span className="text-xs text-slate-300">Prefixo SKU:</span>
              <input type="text" value={skuPrefix} onChange={(e) => setSkuPrefix(e.target.value)} className="bg-[#121417] border border-[#2a2e39] rounded px-3 py-1 text-xs w-32 font-mono" />
              <button className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-1 rounded text-xs font-semibold">Salvar</button>
            </div>
          </div>
        )}

        {/* Categorias I & M, Destaques, Marcas, Definições, Sobre */}
        {(activeTab === "categorias_i" || activeTab === "categorias_m" || activeTab === "destaques" || activeTab === "marcas" || activeTab === "definicoes" || activeTab === "sobre") && (
          <div className="bg-[#1a1d24] p-6 rounded-lg border border-[#2a2e39] space-y-6">
            <h2 className="text-md font-bold uppercase tracking-wider text-slate-200">
              {activeTab === "categorias_i" && "Mapeamento e Classificação de Categorias (Individual / Palavras-Chave)"}
              {activeTab === "categorias_m" && "Adicionar Lista de Categorias Únicas (Mapeamento Massivo)"}
              {activeTab === "destaques" && "Mapeamento de Destaques"}
              {activeTab === "marcas" && "Mapeamento de Marcas e Produtos"}
              {activeTab === "definicoes" && "Definições Gerais e Idioma (Português Europeu)"}
              {activeTab === "sobre" && "Sobre o Conversor Jumpseller (v0.6.18)"}
            </h2>

            {activeTab === "sobre" ? (
              <div className="space-y-4 text-xs text-slate-300">
                <p><strong>Conversor Jumpseller</strong> — Versão v0.6.18 (Reescrito em Rust + Tauri v2).</p>
                <p>Desenvolvido para alta performance e conversão massiva de catálogos de fornecedores.</p>
                <div className="bg-[#121417] p-4 rounded border border-[#2a2e39] space-y-2">
                  <p><strong>Desenvolvedor:</strong> Alexsander Fernandes</p>
                  <p><strong>Suporte:</strong> afgouveia90@gmail.com</p>
                </div>
              </div>
            ) : activeTab === "definicoes" ? (
              <div className="space-y-4 text-xs text-slate-300">
                <div className="flex items-center gap-4">
                  <span>Idioma da interface:</span>
                  <select className="bg-[#121417] border border-[#2a2e39] rounded px-3 py-1 text-xs">
                    <option>Português europeu</option>
                    <option>Português (Brasil)</option>
                    <option>English</option>
                  </select>
                  <button className="bg-blue-600 hover:bg-blue-500 text-white px-3 py-1 rounded">Guardar idioma</button>
                </div>
              </div>
            ) : (
              <div className="bg-[#121417] border border-[#2a2e39] rounded p-6 text-center text-xs text-slate-500 italic">
                Módulo ativo e pronto para configuração de regras para o fornecedor <span className="text-blue-400 font-bold">{activeProfile}</span>.
              </div>
            )}
          </div>
        )}
      </main>

      {/* Footer / Destination Path Bar */}
      <footer className="bg-[#161920] border-t border-[#2a2e39] px-6 py-2.5 flex items-center justify-between text-xs">
        <div className="flex items-center space-x-3 text-slate-400">
          <span>Pasta de destino:</span>
          <input
            type="text"
            value={destFolder}
            onChange={(e) => setDestFolder(e.target.value)}
            className="bg-[#121417] border border-[#2a2e39] rounded px-2 py-1 text-[11px] text-slate-300 w-80 focus:outline-none"
          />
        </div>
        <div className="flex items-center space-x-3">
          <button className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-1 rounded text-xs font-semibold transition">
            Escolher pasta...
          </button>
        </div>
      </footer>
    </div>
  );
}
