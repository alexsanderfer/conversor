import { useState, useRef } from "react";
import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";
import { ReactCompareSlider } from "react-compare-slider";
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
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Fornecedores State
  const [profiles, setProfiles] = useState<string[]>(["Padrão", "Viptronica"]);
  const [activeProfile, setActiveProfile] = useState<string>("Viptronica");
  const [newProfileName, setNewProfileName] = useState("");

  // Novo Ficheiro State
  const [filePath, setFilePath] = useState("");
  const [previewData, setPreviewData] = useState<PreviewData | null>(null);
  const [convertedPreviewData, setConvertedPreviewData] = useState<PreviewData | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [excludeUnavailable, setExcludeUnavailable] = useState(false);
  const [conversionResult, setConversionResult] = useState<string | null>(null);

  // Atualizar Loja State
  const [storeExportPath, setStoreExportPath] = useState("");
  const [supplierStorePath, setSupplierStorePath] = useState("");

  // Lucro e Taxas State
  const [profitEstimated, setProfitEstimated] = useState("40.0");
  const [vatRate, setVatRate] = useState("23.0");
  const [discountPct, setDiscountPct] = useState("15.0");
  const [obtainedProfit, setObtainedProfit] = useState("25.0");
  const [vatRegime, setVatRegime] = useState<"company" | "exempt">("exempt");
  const [calcSequence, setCalcSequence] = useState<"profit_then_vat" | "vat_then_profit">("vat_then_profit");

  // Prefixo SKU State
  const [skuPrefix, setSkuPrefix] = useState("VIP-");

  // Categorias I State
  const [catParents, setCatParents] = useState<string[]>([
    "LOJA INFORMATICA",
    "LOJA LAZER",
    "LOJA AUDIOVISUAL"
  ]);
  const [newCatParent, setNewCatParent] = useState("");
  const [mapRules] = useState<string[]>([
    "(P10) Map 2: (SOM E LUZ) > LOJA AUDIOVISUAL",
    "(P10) Map 1: (LUZ E PALCO) > LOJA AUDIOVISUAL"
  ]);

  // Destino
  const [destFolder, setDestFolder] = useState("C:/Users/Alexsander/Downloads");

  async function handleSelectFile(targetType: "novo" | "store" | "supplier" = "novo") {
    setLoadingPreview(true);
    try {
      const selected = await open({
        multiple: false,
        filters: [{ name: 'CSV Files', extensions: ['csv', 'txt'] }]
      });
      if (selected && typeof selected === 'string') {
        if (targetType === "store") {
          setStoreExportPath(selected);
        } else if (targetType === "supplier") {
          setSupplierStorePath(selected);
        } else {
          setFilePath(selected);
          if (typeof invoke === 'function') {
            const res = await invoke<PreviewData>("load_csv_preview", { filePath: selected });
            setPreviewData(res);
            const convRes = await invoke<PreviewData>("convert_csv_preview", { filePath: selected });
            setConvertedPreviewData(convRes);
          }
        }
      }
    } catch {
      if (fileInputRef.current) {
        fileInputRef.current.click();
      }
    } finally {
      setLoadingPreview(false);
    }
  }

  async function handleWebFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) {
      setFilePath(file.name);
      const reader = new FileReader();
      reader.onload = async (event) => {
        const text = event.target?.result as string;
        if (text) {
          const lines = text.split("\n").filter(Boolean);
          const delim = lines[0]?.includes(";") ? ";" : ",";
          const headers = lines[0]?.split(delim).map(h => h.trim().replace(/^["']|["']$/g, "")) || [];
          const rows = lines.slice(1, 51).map(line => {
            const vals = line.split(delim).map(v => v.trim().replace(/^["']|["']$/g, ""));
            const row: Record<string, string> = {};
            headers.forEach((h, i) => {
              row[h] = vals[i] || "";
            });
            return row;
          });
          setPreviewData({ headers, rows, total_rows: lines.length - 1 });

          const convRows = lines.slice(1, 51).map(line => {
            const vals = line.split(delim).map(v => v.trim().replace(/^["']|["']$/g, ""));
            return {
              "SKU": `${skuPrefix}${vals[0] || "000"}`,
              "Name": vals[1] || "Produto",
              "Price": "15.00",
              "Stock": vals[3] || "10",
              "Category": "LOJA AUDIOVISUAL",
              "Status": "available"
            };
          });
          setConvertedPreviewData({
            headers: ["SKU", "Name", "Price", "Stock", "Category", "Status"],
            rows: convRows,
            total_rows: lines.length - 1
          });
        }
      };
      reader.readAsText(file, "UTF-8");
    }
  }

  async function handleConvert() {
    if (!filePath) {
      alert("Selecione um ficheiro CSV de entrada.");
      return;
    }
    try {
      if (typeof invoke === 'function') {
        const res = await invoke<{ rows_written: number; output_path: string }>("convert_csv_file", {
          config: {
            input_path: filePath,
            exclude_unavailable: excludeUnavailable,
            filter_mapped_only: false,
          }
        });
        setConversionResult(`Conversão concluída! ${res.rows_written} linhas gravadas em: ${res.output_path}`);
      } else {
        setConversionResult(`Conversão simulada com sucesso para o ficheiro: ${filePath}`);
      }
    } catch (e) {
      alert("Erro na conversão: " + e);
    }
  }

  // Simulação de cálculo de preços para a tabela em tempo real
  const basePrices = [10.0, 25.0, 50.0, 100.0, 250.0, 500.0, 1000.0];
  const estMargin = parseFloat(profitEstimated) || 0;
  const vat = parseFloat(vatRate) || 0;
  const disc = parseFloat(discountPct) || 0;
  const obtMargin = Math.max(0, estMargin - disc);

  const simulationRows = basePrices.map((base) => {
    let finalPrice = base;
    if (calcSequence === "profit_then_vat") {
      const withProfit = base * (1.0 + obtMargin / 100.0);
      finalPrice = vatRegime === "company" ? withProfit * (1.0 + vat / 100.0) : withProfit;
    } else {
      const withVat = vatRegime === "company" ? base * (1.0 + vat / 100.0) : base;
      finalPrice = withVat * (1.0 + obtMargin / 100.0);
    }
    return {
      base: base.toFixed(2),
      profitVal: (base * (obtMargin / 100.0)).toFixed(2),
      vatVal: vatRegime === "company" ? (base * (vat / 100.0)).toFixed(2) : "0.00",
      final: finalPrice.toFixed(2),
    };
  });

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
    <div className="flex flex-col h-screen w-screen bg-[#F8FAFC] text-[#1E293B] font-sans select-none overflow-hidden">
      <input
        type="file"
        ref={fileInputRef}
        onChange={handleWebFileChange}
        accept=".csv,.txt"
        className="hidden"
      />

      {/* Top Header / Profile Bar */}
      <header className="bg-white border-b border-[#CBD5E1] px-6 py-2.5 flex items-center justify-between shadow-xs shrink-0">
        <div className="flex items-center space-x-3">
          <div className="bg-[#2563EB] text-white px-3 py-1 rounded text-xs font-bold uppercase tracking-wider">
            {activeProfile}
          </div>
          <span className="text-xs font-semibold text-[#64748B]">CsvFast - File Converter</span>
        </div>
        <div className="flex items-center space-x-3">
          <button
            onClick={() => setActiveTab("sobre")}
            className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition shadow-xs"
          >
            Comprar Licença
          </button>
        </div>
      </header>

      {/* Tabs Bar */}
      <nav className="bg-[#EFF6FF] border-b border-[#CBD5E1] px-4 py-1.5 flex space-x-1 shrink-0 overflow-x-auto">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`px-4 py-2 rounded-t text-xs font-bold transition ${
              activeTab === tab.id
                ? "bg-[#2563EB] text-white shadow-sm"
                : "text-[#1E293B] hover:bg-[#DBEAFE]"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {/* Main Content Area */}
      <main className="flex-1 p-6 flex flex-col overflow-y-auto bg-white">
        {/* 1. FORNECEDORES */}
        {activeTab === "fornecedores" && (
          <div className="space-y-6 max-w-5xl">
            <div>
              <h2 className="text-sm font-bold text-[#1E3A8A]">Gestão de Fornecedores (Perfis)</h2>
              <p className="text-xs text-[#64748B] mt-1">
                Aqui pode criar novos fornecedores, remover fornecedores antigos ou selecionar qual o fornecedor ativo no momento. O fornecedor ativo é propagado automaticamente para todas as abas do programa.
              </p>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-xs font-semibold">Novo Fornecedor:</span>
              <input
                type="text"
                value={newProfileName}
                onChange={(e) => setNewProfileName(e.target.value)}
                className="bg-white border border-[#CBD5E1] rounded px-3 py-1.5 text-xs w-64 focus:outline-none focus:border-[#2563EB]"
              />
              <button
                onClick={() => {
                  if (newProfileName && !profiles.includes(newProfileName)) {
                    setProfiles([...profiles, newProfileName]);
                    setNewProfileName("");
                  }
                }}
                className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition"
              >
                Adicionar Fornecedor
              </button>
            </div>
            <div>
              <span className="text-xs font-semibold text-[#64748B] mb-1.5 block">Fornecedores existentes:</span>
              <div className="bg-white border border-[#CBD5E1] rounded p-3 h-64 overflow-y-auto space-y-1">
                {profiles.map((p) => (
                  <div
                    key={p}
                    onClick={() => setActiveProfile(p)}
                    className={`flex items-center justify-between p-2 rounded cursor-pointer text-xs ${
                      activeProfile === p ? "bg-[#EFF6FF] text-[#1E3A8A] font-bold border border-[#2563EB]" : "hover:bg-[#F1F5F9] text-[#1E293B]"
                    }`}
                  >
                    <span>{p} {activeProfile === p ? "(Ativo)" : ""}</span>
                  </div>
                ))}
              </div>
            </div>
            <div className="flex gap-3">
              <button
                onClick={() => alert(`Fornecedor ${activeProfile} definido como ativo.`)}
                className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-2 rounded text-xs font-bold transition"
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
                className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-2 rounded text-xs font-bold transition"
              >
                Eliminar Fornecedor
              </button>
            </div>
          </div>
        )}

        {/* 2. NOVO FICHEIRO */}
        {activeTab === "novo_ficheiro" && (
          <div className="space-y-4 flex-1 flex flex-col h-full">
            <div className="flex items-center gap-3">
              <span className="text-xs font-semibold whitespace-nowrap">Arquivo CSV de entrada:</span>
              <input
                type="text"
                value={filePath}
                onChange={(e) => setFilePath(e.target.value)}
                className="flex-1 bg-white border border-[#CBD5E1] rounded px-3 py-1.5 text-xs text-[#1E293B]"
              />
              <button
                onClick={() => handleSelectFile("novo")}
                disabled={loadingPreview}
                className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition shadow-xs"
              >
                {loadingPreview ? "A carregar..." : "Escolher arquivo..."}
              </button>
              <button
                onClick={() => { setFilePath(""); setPreviewData(null); setConvertedPreviewData(null); }}
                className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition shadow-xs"
              >
                Limpar
              </button>
            </div>

            <div className="flex-1 min-h-[380px] border border-[#CBD5E1] rounded-lg overflow-hidden shadow-sm bg-[#F8FAFC]">
              <ReactCompareSlider
                className="h-full w-full"
                itemOne={
                  <div className="h-full w-full p-4 flex flex-col bg-[#F8FAFC]">
                    <h3 className="text-xs font-bold text-[#1E3A8A] mb-2 flex items-center gap-1.5">
                      <span>📁</span> CSV ORIGINAL ({previewData ? previewData.total_rows : 0} linhas)
                    </h3>
                    <div className="flex-1 bg-white border border-[#CBD5E1] rounded p-2 overflow-auto">
                      {previewData ? (
                        <table className="w-full text-left text-[11px] text-[#1E293B]">
                          <thead>
                            <tr className="border-b border-[#CBD5E1] bg-[#F1F5F9]">
                              {previewData.headers.map((h, i) => <th key={i} className="p-1 font-semibold">{h}</th>)}
                            </tr>
                          </thead>
                          <tbody>
                            {previewData.rows.map((r, ri) => (
                              <tr key={ri} className="border-b border-[#F1F5F9] hover:bg-[#F8FAFC]">
                                {previewData.headers.map((h, ci) => <td key={ci} className="p-1 truncate max-w-[120px]">{r[h]}</td>)}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      ) : (
                        <span className="text-xs text-[#64748B] italic">Nenhum ficheiro carregado</span>
                      )}
                    </div>
                  </div>
                }
                itemTwo={
                  <div className="h-full w-full p-4 flex flex-col bg-[#EFF6FF]">
                    <h3 className="text-xs font-bold text-[#1E3A8A] mb-2 flex items-center gap-1.5">
                      <span>⚙️</span> PREVIEW CONVERTIDO (Jumpseller) ({convertedPreviewData ? convertedPreviewData.total_rows : 0} linhas)
                    </h3>
                    <div className="flex-1 bg-white border border-[#CBD5E1] rounded p-2 overflow-auto">
                      {convertedPreviewData ? (
                        <table className="w-full text-left text-[11px] text-[#1E293B]">
                          <thead>
                            <tr className="border-b border-[#CBD5E1] bg-[#DBEAFE]">
                              {convertedPreviewData.headers.map((h, i) => <th key={i} className="p-1 font-semibold text-[#2563EB]">{h}</th>)}
                            </tr>
                          </thead>
                          <tbody>
                            {convertedPreviewData.rows.map((r, ri) => (
                              <tr key={ri} className="border-b border-[#F1F5F9] hover:bg-[#F8FAFC]">
                                {convertedPreviewData.headers.map((h, ci) => <td key={ci} className="p-1 truncate max-w-[120px]">{r[h]}</td>)}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      ) : (
                        <span className="text-xs text-[#64748B] italic">Nenhum ficheiro convertido</span>
                      )}
                    </div>
                  </div>
                }
              />
            </div>

            <div className="flex items-center justify-between pt-2">
              <label className="flex items-center space-x-2 text-xs font-semibold cursor-pointer">
                <input
                  type="checkbox"
                  checked={excludeUnavailable}
                  onChange={(e) => setExcludeUnavailable(e.target.checked)}
                  className="rounded border-[#CBD5E1]"
                />
                <span>RETIRAR PRODUTOS INDISPONÍVEIS (stock 0 / not-available)</span>
              </label>

              <div className="flex items-center gap-3">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold">Fornecedor:</span>
                  <select value={activeProfile} onChange={(e) => setActiveProfile(e.target.value)} className="bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs">
                    {profiles.map(p => <option key={p} value={p}>{p}</option>)}
                  </select>
                </div>
                <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition">
                  Mapear Campos...
                </button>
                <button
                  onClick={handleConvert}
                  className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-6 py-1.5 rounded text-xs font-bold transition"
                >
                  Converter
                </button>
                <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition">
                  Sair
                </button>
              </div>
            </div>

            {conversionResult && (
              <div className="bg-[#EFF6FF] border border-[#2563EB] p-3 rounded text-xs text-[#1E3A8A]">
                {conversionResult}
              </div>
            )}
          </div>
        )}

        {/* 3. ATUALIZAR LOJA */}
        {activeTab === "atualizar_loja" && (
          <div className="space-y-4 flex-1 flex flex-col h-full">
            <div className="space-y-2 shrink-0">
              <div className="flex items-center gap-3">
                <span className="text-xs font-semibold w-48">Export da loja (Jumpseller):</span>
                <input
                  type="text"
                  value={storeExportPath}
                  onChange={(e) => setStoreExportPath(e.target.value)}
                  className="flex-1 bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs text-[#1E293B]"
                />
                <button onClick={() => handleSelectFile("store")} className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1 rounded text-xs font-bold">Escolher arquivo...</button>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-xs font-semibold w-48">Novo ficheiro do fornecedor:</span>
                <input
                  type="text"
                  value={supplierStorePath}
                  onChange={(e) => setSupplierStorePath(e.target.value)}
                  className="flex-1 bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs text-[#1E293B]"
                />
                <button onClick={() => handleSelectFile("supplier")} className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1 rounded text-xs font-bold">Escolher arquivo...</button>
              </div>
              <p className="text-[11px] text-[#64748B] italic">
                Os produtos cujo SKU existe na loja recebem o Permalink e sao atualizados. Os que só existem no fornecedor sao criados (sem Permalink). Os que só existem na loja ficam intactos.
              </p>
            </div>

            <div className="flex-1 min-h-[350px] border border-[#CBD5E1] rounded-lg overflow-hidden shadow-sm bg-[#F8FAFC]">
              <ReactCompareSlider
                className="h-full w-full"
                itemOne={
                  <div className="h-full w-full p-4 flex flex-col bg-[#F8FAFC]">
                    <h3 className="text-xs font-bold text-[#1E3A8A] mb-2">📁 FORNECEDOR ORIGINAL (Primeiras Linhas)</h3>
                    <div className="flex-1 bg-white border border-[#CBD5E1] rounded p-2 overflow-auto">
                      <span className="text-xs text-[#64748B] italic">Nenhum ficheiro carregado</span>
                    </div>
                  </div>
                }
                itemTwo={
                  <div className="h-full w-full p-4 flex flex-col bg-[#EFF6FF]">
                    <h3 className="text-xs font-bold text-[#1E3A8A] mb-2">⚙️ PREVIEW CONVERTIDO (Jumpseller)</h3>
                    <div className="flex-1 bg-white border border-[#CBD5E1] rounded p-2 overflow-auto">
                      <span className="text-xs text-[#64748B] italic">Nenhum ficheiro processado</span>
                    </div>
                  </div>
                }
              />
            </div>

            <div className="flex items-center justify-between pt-2 shrink-0">
              <label className="flex items-center space-x-2 text-xs font-semibold cursor-pointer">
                <input type="checkbox" className="rounded border-[#CBD5E1]" />
                <span>RETIRAR PRODUTOS INDISPONÍVEIS (stock 0 / not-available)</span>
              </label>

              <div className="flex items-center gap-3">
                <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1 rounded text-xs font-bold transition">Mapear Campos...</button>
                <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-5 py-1 rounded text-xs font-bold transition">Atualizar loja</button>
                <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1 rounded text-xs font-bold transition">Abrir pasta do resultado</button>
                <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1 rounded text-xs font-bold transition">Sair</button>
              </div>
            </div>
          </div>
        )}

        {/* 4. LUCRO E TAXAS (Com Tabela de Simulação em Tempo Real) */}
        {activeTab === "lucro_taxas" && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-full">
            <div className="space-y-6">
              <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs">
                <h3 className="text-xs font-bold text-[#1E3A8A]">1. Configuração de preços e IVA (por perfil).</h3>
                <div className="grid grid-cols-2 gap-3 items-center">
                  <div className="flex items-center gap-2">
                    <span className="text-xs">Lucro estimado %:</span>
                    <input type="text" value={profitEstimated} onChange={(e) => setProfitEstimated(e.target.value)} className="w-20 bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs text-center font-bold" />
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs">IVA %:</span>
                    <input type="text" value={vatRate} onChange={(e) => setVatRate(e.target.value)} className="w-20 bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs text-center font-bold" />
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs">Desconto %:</span>
                    <input type="text" value={discountPct} onChange={(e) => setDiscountPct(e.target.value)} className="w-20 bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs text-center font-bold" />
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs">Lucro obtido %:</span>
                    <input type="text" value={obtainedProfit} onChange={(e) => setObtainedProfit(e.target.value)} className="w-20 bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs text-center font-bold" />
                  </div>
                </div>
                <div>
                  <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1 rounded text-xs font-bold transition">Guardar</button>
                </div>
              </div>

              <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs">
                <h3 className="text-xs font-bold text-[#1E3A8A]">2. Selecionar o regime de IVA</h3>
                <div className="space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <label className="flex items-center space-x-2">
                      <input type="radio" name="vat_regime" checked={vatRegime === "company"} onChange={() => setVatRegime("company")} />
                      <span>a) Empresa com IVA</span>
                    </label>
                    <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-3 py-0.5 rounded text-[11px] font-bold">Guardar</button>
                  </div>
                  <div className="flex items-center justify-between">
                    <label className="flex items-center space-x-2">
                      <input type="radio" name="vat_regime" checked={vatRegime === "exempt"} onChange={() => setVatRegime("exempt")} />
                      <span>b) Isenta de IVA</span>
                    </label>
                    <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-3 py-0.5 rounded text-[11px] font-bold">Guardar</button>
                  </div>
                </div>
              </div>

              <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs">
                <h3 className="text-xs font-bold text-[#1E3A8A]">3. Selecionar a sequência de aplicação:</h3>
                <div className="space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <label className="flex items-center space-x-2">
                      <input type="radio" name="calc_seq" checked={calcSequence === "profit_then_vat"} onChange={() => setCalcSequence("profit_then_vat")} />
                      <span>a) Preço » Lucro obtido » IVA</span>
                    </label>
                    <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-3 py-0.5 rounded text-[11px] font-bold">Guardar</button>
                  </div>
                  <div className="flex items-center justify-between">
                    <label className="flex items-center space-x-2">
                      <input type="radio" name="calc_seq" checked={calcSequence === "vat_then_profit"} onChange={() => setCalcSequence("vat_then_profit")} />
                      <span>b) Preço » IVA » Lucro obtido</span>
                    </label>
                    <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-3 py-0.5 rounded text-[11px] font-bold">Guardar</button>
                  </div>
                </div>
              </div>
            </div>

            {/* Painel Direito: Tabela de Simulação Interativa */}
            <div className="border border-[#CBD5E1] rounded-lg p-4 flex flex-col bg-[#F8FAFC] h-full shadow-xs">
              <h3 className="text-xs font-bold text-[#1E3A8A] mb-3">Verificação da aplicação das regras - Preço Base vs Preço Final Jumpseller</h3>
              <div className="flex-1 bg-white border border-[#CBD5E1] rounded p-2 overflow-auto">
                <table className="w-full text-left text-xs text-[#1E293B]">
                  <thead>
                    <tr className="border-b border-[#CBD5E1] bg-[#F1F5F9]">
                      <th className="p-2 font-semibold">Preço Fornecedor</th>
                      <th className="p-2 font-semibold">Lucro Obtido</th>
                      <th className="p-2 font-semibold">IVA ({vatRate}%)</th>
                      <th className="p-2 font-semibold text-[#2563EB]">Preço Final</th>
                    </tr>
                  </thead>
                  <tbody>
                    {simulationRows.map((r, i) => (
                      <tr key={i} className="border-b border-[#F1F5F9] hover:bg-[#F8FAFC]">
                        <td className="p-2 font-mono">{r.base} €</td>
                        <td className="p-2 font-mono text-emerald-600">+{r.profitVal} €</td>
                        <td className="p-2 font-mono text-slate-500">+{r.vatVal} €</td>
                        <td className="p-2 font-mono font-bold text-[#2563EB]">{r.final} €</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* 5. PREFIXO SKU */}
        {activeTab === "prefixo_sku" && (
          <div className="space-y-4 max-w-5xl">
            <h3 className="text-sm font-bold text-[#1E3A8A]">Prefixo SKU</h3>
            <div className="flex items-center gap-3">
              <span className="text-xs font-semibold">Prefixo SKU:</span>
              <input type="text" value={skuPrefix} onChange={(e) => setSkuPrefix(e.target.value)} className="bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs w-32 font-mono" />
              <button className="bg-[#2563EB] text-white px-4 py-1 rounded text-xs font-bold">Salvar</button>
            </div>
          </div>
        )}

        {/* 6. CATEGORIAS I */}
        {activeTab === "categorias_i" && (
          <div className="space-y-4 flex-1 flex flex-col h-full">
            <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-3 space-y-3 shrink-0">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-xs font-bold text-[#1E3A8A]">Mapeamento</h3>
                  <p className="text-[11px] text-[#64748B]">Crie categorias pai para agrupar as categorias do fornecedor</p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold">Fornecedor:</span>
                  <select value={activeProfile} onChange={(e) => setActiveProfile(e.target.value)} className="bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs">
                    {profiles.map(p => <option key={p} value={p}>{p}</option>)}
                  </select>
                </div>
              </div>

              <div>
                <span className="text-xs font-bold text-[#1E3A8A] mb-1 block">Categorias Pai</span>
                <div className="flex gap-2 mb-2">
                  <input
                    type="text"
                    value={newCatParent}
                    onChange={(e) => setNewCatParent(e.target.value)}
                    placeholder="Nova categoria pai..."
                    className="flex-1 bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs"
                  />
                  <button
                    onClick={() => {
                      if (newCatParent && !catParents.includes(newCatParent)) {
                        setCatParents([...catParents, newCatParent]);
                        setNewCatParent("");
                      }
                    }}
                    className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1 rounded text-xs font-bold"
                  >
                    Adicionar
                  </button>
                  <button
                    onClick={() => setCatParents([])}
                    className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1 rounded text-xs font-bold"
                  >
                    Remover
                  </button>
                </div>
                <div className="bg-white border border-[#CBD5E1] rounded p-2 h-24 overflow-y-auto space-y-1 text-xs">
                  {catParents.map((cp, idx) => (
                    <div key={idx} className="p-1 hover:bg-[#EFF6FF] rounded font-medium">{cp}</div>
                  ))}
                </div>
              </div>

              <div>
                <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold shadow-xs">
                  Guardar todas as configurações de categorias
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 shrink-0">
              <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-3 space-y-2">
                <h4 className="text-[11px] font-bold text-[#1E3A8A]">Mapeamento 1: Uma categoria única vai para a categoria pai.</h4>
                <div className="space-y-1.5 text-xs">
                  <div>
                    <span className="text-[10px] text-[#64748B] block">Cat.:</span>
                    <input type="text" className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-0.5 text-xs" />
                  </div>
                  <div>
                    <span className="text-[10px] text-[#64748B] block">Pai:</span>
                    <input type="text" className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-0.5 text-xs" />
                  </div>
                  <button className="w-full bg-[#2563EB] text-white py-1 rounded text-xs font-bold">Adicionar</button>
                </div>
              </div>

              <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-3 space-y-2">
                <h4 className="text-[11px] font-bold text-[#1E3A8A]">Mapeamento 2: Todas as subcategorias são agrupadas numa categoria pai.</h4>
                <div className="space-y-1.5 text-xs">
                  <div>
                    <span className="text-[10px] text-[#64748B] block">Cat.:</span>
                    <input type="text" className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-0.5 text-xs" />
                  </div>
                  <div>
                    <span className="text-[10px] text-[#64748B] block">Pai:</span>
                    <input type="text" className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-0.5 text-xs" />
                  </div>
                  <button className="w-full bg-[#2563EB] text-white py-1 rounded text-xs font-bold">Adicionar</button>
                </div>
              </div>

              <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-3 space-y-2">
                <h4 className="text-[11px] font-bold text-[#1E3A8A]">Mapeamento 3: Uma subcategoria única vai para a categoria pai.</h4>
                <div className="space-y-1.5 text-xs">
                  <div>
                    <span className="text-[10px] text-[#64748B] block">Subcat.:</span>
                    <input type="text" className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-0.5 text-xs" />
                  </div>
                  <div>
                    <span className="text-[10px] text-[#64748B] block">Pai:</span>
                    <input type="text" className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-0.5 text-xs" />
                  </div>
                  <button className="w-full bg-[#2563EB] text-white py-1 rounded text-xs font-bold">Adicionar</button>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 flex-1 min-h-[220px]">
              <div className="border border-[#CBD5E1] rounded p-3 flex flex-col bg-[#F8FAFC]">
                <span className="text-xs font-bold text-[#1E3A8A] mb-1">Regras configuradas</span>
                <div className="flex-1 bg-white border border-[#CBD5E1] rounded p-2 overflow-auto text-xs space-y-1 font-mono">
                  {mapRules.map((mr, idx) => <div key={idx}>{mr}</div>)}
                </div>
              </div>
              <div className="border border-[#CBD5E1] rounded p-3 flex flex-col bg-[#F8FAFC]">
                <span className="text-xs font-bold text-[#1E3A8A] mb-1">Pré-visualização do ficheiro convertido: NÃO É JÁ O FICHEIRO CONVERTIDO</span>
                <div className="flex-1 bg-white border border-[#CBD5E1] rounded p-2 overflow-auto text-xs">
                  <span className="text-slate-400 italic">Nenhum dado carregado</span>
                </div>
              </div>
            </div>
          </div>
        )}

        {(activeTab === "categorias_m" || activeTab === "destaques" || activeTab === "marcas" || activeTab === "definicoes" || activeTab === "sobre") && (
          <div className="space-y-6 max-w-5xl">
            <h3 className="text-sm font-bold text-[#1E3A8A]">
              {tabs.find(t => t.id === activeTab)?.label}
            </h3>
            <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-6 text-center text-xs text-[#64748B] italic">
              Módulo de <span className="font-bold text-[#1E293B]">{activeTab.toUpperCase()}</span> ativo para o perfil <span className="font-bold text-[#2563EB]">{activeProfile}</span>.
            </div>
          </div>
        )}
      </main>

      {/* Footer */}
      <footer className="bg-[#F1F5F9] border-t border-[#CBD5E1] px-6 py-2.5 flex items-center justify-between text-xs shrink-0">
        <div className="flex items-center space-x-3 text-[#1E293B]">
          <span className="font-semibold">Pasta de destino:</span>
          <input
            type="text"
            value={destFolder}
            onChange={(e) => setDestFolder(e.target.value)}
            className="bg-white border border-[#CBD5E1] rounded px-2.5 py-1 text-[11px] text-[#1E293B] w-96 focus:outline-none"
          />
        </div>
        <div>
          <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition shadow-xs">
            Escolher pasta...
          </button>
        </div>
      </footer>
    </div>
  );
}
