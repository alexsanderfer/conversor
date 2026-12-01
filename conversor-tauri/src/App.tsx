import { useState, useRef, useEffect } from "react";
import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";
import { ReactCompareSlider } from "react-compare-slider";
import "./App.css";

interface PreviewData {
  headers: string[];
  rows: Record<string, string>[];
  total_rows: number;
}

interface AppSettings {
  profit_margin: number;
  profit_percentage: number;
  iva_percentage: number;
  shipping_cost: number;
  price_formula: string;
  language: string;
}

interface AppConfig {
  active_profile: string;
  profiles: Record<string, Record<string, string>>;
  settings: AppSettings;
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

  // Fornecedores State (Persistidos no storage/backend Rust)
  const [profiles, setProfiles] = useState<string[]>(["Padrão"]);
  const [activeProfile, setActiveProfile] = useState<string>("Padrão");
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

  // Destino
  const [destFolder, setDestFolder] = useState("C:/Users/Alexsander/Downloads");

  // Carregar configuração do storage/backend Rust ao iniciar
  useEffect(() => {
    async function loadStorage() {
      try {
        if (typeof invoke === 'function') {
          const cfg = await invoke<AppConfig>("get_app_config");
          if (cfg && cfg.profiles) {
            const profileList = Object.keys(cfg.profiles);
            if (profileList.length > 0) {
              setProfiles(profileList);
            }
            if (cfg.active_profile && profileList.includes(cfg.active_profile)) {
              setActiveProfile(cfg.active_profile);
            }
            if (cfg.settings) {
              setProfitEstimated(cfg.settings.profit_percentage.toString());
              setVatRate(cfg.settings.iva_percentage.toString());
            }
          }
        }
      } catch (e) {
        console.error("Erro ao carregar configuração do storage:", e);
      }
    }
    loadStorage();
  }, []);

  async function saveConfigToStorage(newProfiles: string[], newActive: string) {
    try {
      if (typeof invoke === 'function') {
        const currentCfg = await invoke<AppConfig>("get_app_config").catch(() => null);
        const profilesMap = currentCfg?.profiles || {};

        // Garantir que todos os perfis existem no mapa
        newProfiles.forEach(p => {
          if (!profilesMap[p]) profilesMap[p] = {};
        });

        const updatedCfg: AppConfig = {
          active_profile: newActive,
          profiles: profilesMap,
          settings: {
            profit_margin: 1.40,
            profit_percentage: parseFloat(profitEstimated) || 40.0,
            iva_percentage: parseFloat(vatRate) || 23.0,
            shipping_cost: 0.0,
            price_formula: "margin",
            language: "pt-PT",
          }
        };

        await invoke("save_app_config", { cfg: updatedCfg });
      }
    } catch (e) {
      console.error("Erro ao salvar configuração no storage:", e);
    }
  }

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

  // Simulação baseada nos produtos reais carregados
  const estMargin = parseFloat(profitEstimated) || 0;
  const vat = parseFloat(vatRate) || 0;
  const disc = parseFloat(discountPct) || 0;
  const obtMargin = Math.max(0, estMargin - disc);

  const realSimulationRows = previewData ? previewData.rows.slice(0, 50).map((row) => {
    const nameKey = Object.keys(row).find(k => k.toLowerCase().includes("nome") || k.toLowerCase().includes("design") || k.toLowerCase().includes("title")) || Object.keys(row)[1] || "";
    const priceKey = Object.keys(row).find(k => k.toLowerCase().includes("preco") || k.toLowerCase().includes("price") || k.toLowerCase().includes("custo")) || Object.keys(row).find(k => !isNaN(parseFloat(row[k]))) || "";

    const productName = row[nameKey] || "Produto";
    const rawPrice = row[priceKey] || "0";
    const cleanPrice = rawPrice.replace("€", "").replace(" ", "").replace(",", ".");
    const base = parseFloat(cleanPrice) || 0.0;

    let finalPrice = base;
    if (calcSequence === "profit_then_vat") {
      const withProfit = base * (1.0 + obtMargin / 100.0);
      finalPrice = vatRegime === "company" ? withProfit * (1.0 + vat / 100.0) : withProfit;
    } else {
      const withVat = vatRegime === "company" ? base * (1.0 + vat / 100.0) : base;
      finalPrice = withVat * (1.0 + obtMargin / 100.0);
    }

    return {
      name: productName,
      base: base.toFixed(2),
      profitVal: (base * (obtMargin / 100.0)).toFixed(2),
      vatVal: vatRegime === "company" ? (base * (vat / 100.0)).toFixed(2) : "0.00",
      final: finalPrice.toFixed(2),
    };
  }) : [];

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
        {/* 1. FORNECEDORES (Com Storage Persistido) */}
        {activeTab === "fornecedores" && (
          <div className="space-y-6 max-w-5xl">
            <div>
              <h2 className="text-sm font-bold text-[#1E3A8A]">Gestão de Fornecedores (Perfis Persistidos)</h2>
              <p className="text-xs text-[#64748B] mt-1">
                Adicione ou selecione o fornecedor ativo. Os perfis são guardados automaticamente no storage local do programa (%LOCALAPPDATA%/ConversorJumpseller).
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
                onClick={async () => {
                  if (newProfileName && !profiles.includes(newProfileName)) {
                    const updated = [...profiles, newProfileName];
                    setProfiles(updated);
                    setActiveProfile(newProfileName);
                    await saveConfigToStorage(updated, newProfileName);
                    setNewProfileName("");
                  }
                }}
                className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition"
              >
                Adicionar Fornecedor
              </button>
            </div>
            <div>
              <span className="text-xs font-semibold text-[#64748B] mb-1.5 block">Fornecedores guardados no storage:</span>
              <div className="bg-white border border-[#CBD5E1] rounded p-3 h-64 overflow-y-auto space-y-1">
                {profiles.map((p) => (
                  <div
                    key={p}
                    onClick={async () => {
                      setActiveProfile(p);
                      await saveConfigToStorage(profiles, p);
                    }}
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
                onClick={async () => {
                  await saveConfigToStorage(profiles, activeProfile);
                  alert(`Fornecedor ${activeProfile} guardado como ativo no storage.`);
                }}
                className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-2 rounded text-xs font-bold transition"
              >
                Definir como Ativo no Storage
              </button>
              <button
                onClick={async () => {
                  if (profiles.length > 1) {
                    const updated = profiles.filter(p => p !== activeProfile);
                    setProfiles(updated);
                    setActiveProfile(updated[0]);
                    await saveConfigToStorage(updated, updated[0]);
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
            </div>

            <div className="flex-1 min-h-[350px] border border-[#CBD5E1] rounded-lg overflow-hidden shadow-sm bg-[#F8FAFC]">
              <ReactCompareSlider
                className="h-full w-full"
                itemOne={
                  <div className="h-full w-full p-4 flex flex-col bg-[#F8FAFC]">
                    <h3 className="text-xs font-bold text-[#1E3A8A] mb-2">📁 FORNECEDOR ORIGINAL</h3>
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
          </div>
        )}

        {/* 4. LUCRO E TAXAS */}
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
                  <label className="flex items-center space-x-2">
                    <input type="radio" name="vat_regime" checked={vatRegime === "company"} onChange={() => setVatRegime("company")} />
                    <span>a) Empresa com IVA</span>
                  </label>
                  <label className="flex items-center space-x-2">
                    <input type="radio" name="vat_regime" checked={vatRegime === "exempt"} onChange={() => setVatRegime("exempt")} />
                    <span>b) Isenta de IVA</span>
                  </label>
                </div>
              </div>

              <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs">
                <h3 className="text-xs font-bold text-[#1E3A8A]">3. Selecionar a sequência de aplicação:</h3>
                <div className="space-y-2 text-xs">
                  <label className="flex items-center space-x-2">
                    <input type="radio" name="calc_seq" checked={calcSequence === "profit_then_vat"} onChange={() => setCalcSequence("profit_then_vat")} />
                    <span>a) Preço » Lucro obtido » IVA</span>
                  </label>
                  <label className="flex items-center space-x-2">
                    <input type="radio" name="calc_seq" checked={calcSequence === "vat_then_profit"} onChange={() => setCalcSequence("vat_then_profit")} />
                    <span>b) Preço » IVA » Lucro obtido</span>
                  </label>
                </div>
              </div>
            </div>

            <div className="border border-[#CBD5E1] rounded-lg p-4 flex flex-col bg-[#F8FAFC] h-full shadow-xs">
              <h3 className="text-xs font-bold text-[#1E3A8A] mb-3">
                Verificação de Preços com o CSV Carregado ({previewData ? `${previewData.total_rows} produtos` : "Nenhum CSV carregado"})
              </h3>
              <div className="flex-1 bg-white border border-[#CBD5E1] rounded p-2 overflow-auto">
                {previewData && realSimulationRows.length > 0 ? (
                  <table className="w-full text-left text-xs text-[#1E293B]">
                    <thead>
                      <tr className="border-b border-[#CBD5E1] bg-[#F1F5F9]">
                        <th className="p-2 font-semibold">Nome do Produto</th>
                        <th className="p-2 font-semibold">Preço Fornecedor</th>
                        <th className="p-2 font-semibold">Lucro Obtido</th>
                        <th className="p-2 font-semibold">IVA ({vatRate}%)</th>
                        <th className="p-2 font-semibold text-[#2563EB]">Preço Final</th>
                      </tr>
                    </thead>
                    <tbody>
                      {realSimulationRows.map((r, i) => (
                        <tr key={i} className="border-b border-[#F1F5F9] hover:bg-[#F8FAFC]">
                          <td className="p-2 truncate max-w-[180px]">{r.name}</td>
                          <td className="p-2 font-mono">{r.base} €</td>
                          <td className="p-2 font-mono text-emerald-600">+{r.profitVal} €</td>
                          <td className="p-2 font-mono text-slate-500">+{r.vatVal} €</td>
                          <td className="p-2 font-mono font-bold text-[#2563EB]">{r.final} €</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <div className="h-full flex items-center justify-center p-8 text-center">
                    <span className="text-xs text-[#64748B] italic">
                      Carregue um ficheiro CSV na aba "Novo Ficheiro" para ver a simulação de preços com os seus produtos reais do fornecedor.
                    </span>
                  </div>
                )}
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

        {(activeTab === "categorias_i" || activeTab === "categorias_m" || activeTab === "destaques" || activeTab === "marcas" || activeTab === "definicoes" || activeTab === "sobre") && (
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
