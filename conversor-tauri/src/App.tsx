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

  // Lucro e Taxas State
  const [profitMargin, setProfitMargin] = useState("40.0");
  const [vatRate, setVatRate] = useState("23.0");
  const [vatRegime, setVatRegime] = useState<"company" | "exempt">("exempt");
  const [calcSequence, setCalcSequence] = useState<"profit_then_vat" | "vat_then_profit">("vat_then_profit");

  // Prefixo SKU State
  const [skuPrefix, setSkuPrefix] = useState("VIP-");

  // Categorias I State
  const [catRules, setCatRules] = useState<string[]>([
    "(P10) Map 2: (SOM E LUZ) > LOJA AUDIOVISUAL",
    "(P10) Map 1: (LUZ E PALCO) > LOJA AUDIOVISUAL"
  ]);
  const [newCatParent, setNewCatParent] = useState("");

  // Definições State
  const [interfaceLang, setInterfaceLang] = useState("Português europeu");
  const [autoUpdate, setAutoUpdate] = useState(true);

  // Destino
  const [destFolder, setDestFolder] = useState("C:/Users/Alexsander/Downloads");

  async function handleSelectFile() {
    setLoadingPreview(true);
    try {
      const selected = await open({
        multiple: false,
        filters: [{ name: 'CSV Files', extensions: ['csv', 'txt'] }]
      });
      if (selected && typeof selected === 'string') {
        setFilePath(selected);
        if (typeof invoke === 'function') {
          const res = await invoke<PreviewData>("load_csv_preview", { filePath: selected });
          setPreviewData(res);
          const convRes = await invoke<PreviewData>("convert_csv_preview", { filePath: selected });
          setConvertedPreviewData(convRes);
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
                Aqui pode criar novos fornecedores, remover fornecedores antigos ou selecionar qual o fornecedor ativo no momento. O fornecedor ativo é propagado automaticamente para todas as abas do programa (Novo Ficheiro, Atualizar Loja, Lucro e Taxas, Prefixo SKU, Categorias e Destaques e Marcas).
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
              <span className="text-xs font-semibold text-[#64748B] mb-1.5 block">Fornecedores existentes (duplo clique ou botão para definir como ativo):</span>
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
                onClick={handleSelectFile}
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
          <div className="space-y-4 max-w-5xl">
            <div className="space-y-3">
              <div className="flex items-center gap-3">
                <span className="text-xs font-semibold w-48">Export da loja (Jumpseller):</span>
                <input type="text" className="flex-1 bg-white border border-[#CBD5E1] rounded px-3 py-1.5 text-xs text-[#1E293B]" />
                <button onClick={handleSelectFile} className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold">Escolher arquivo...</button>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-xs font-semibold w-48">Novo ficheiro do fornecedor:</span>
                <input type="text" className="flex-1 bg-white border border-[#CBD5E1] rounded px-3 py-1.5 text-xs text-[#1E293B]" />
                <button onClick={handleSelectFile} className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold">Escolher arquivo...</button>
              </div>
              <p className="text-[11px] text-[#64748B] italic">
                Os produtos cujo SKU existe na loja recebem o Permalink e sao atualizados. Os que só existem no fornecedor sao criados (sem Permalink). Os que só existem na loja ficam intactos.
              </p>
            </div>
            <div className="flex justify-end gap-3 pt-4">
              <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold">Mapear Campos...</button>
              <button className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-6 py-1.5 rounded text-xs font-bold">Atualizar loja</button>
            </div>
          </div>
        )}

        {/* 4. LUCRO E TAXAS */}
        {activeTab === "lucro_taxas" && (
          <div className="space-y-6 max-w-5xl">
            <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-3">
              <h3 className="text-xs font-bold text-[#1E3A8A]">1. Configuração de preços e IVA (por perfil).</h3>
              <div className="flex items-center gap-4">
                <span className="text-xs">Lucro estimado %:</span>
                <input type="text" value={profitMargin} onChange={(e) => setProfitMargin(e.target.value)} className="w-20 bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs text-center" />
                <span className="text-xs">IVA %:</span>
                <input type="text" value={vatRate} onChange={(e) => setVatRate(e.target.value)} className="w-20 bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs text-center" />
                <button className="bg-[#2563EB] text-white px-4 py-1 rounded text-xs font-bold">Guardar</button>
              </div>
            </div>

            <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-2">
              <h3 className="text-xs font-bold text-[#1E3A8A]">2. Selecionar o regime de IVA</h3>
              <label className="flex items-center space-x-2 text-xs">
                <input type="radio" name="vat" checked={vatRegime === "company"} onChange={() => setVatRegime("company")} />
                <span>a) Empresa com IVA</span>
              </label>
              <label className="flex items-center space-x-2 text-xs">
                <input type="radio" name="vat" checked={vatRegime === "exempt"} onChange={() => setVatRegime("exempt")} />
                <span>b) Isenta de IVA</span>
              </label>
            </div>

            <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-2">
              <h3 className="text-xs font-bold text-[#1E3A8A]">3. Selecionar a sequência de aplicação:</h3>
              <label className="flex items-center space-x-2 text-xs">
                <input type="radio" name="seq" checked={calcSequence === "profit_then_vat"} onChange={() => setCalcSequence("profit_then_vat")} />
                <span>a) Preço » Lucro obtido » IVA</span>
              </label>
              <label className="flex items-center space-x-2 text-xs">
                <input type="radio" name="seq" checked={calcSequence === "vat_then_profit"} onChange={() => setCalcSequence("vat_then_profit")} />
                <span>b) Preço » IVA » Lucro obtido</span>
              </label>
            </div>
          </div>
        )}

        {/* 5. PREFIXO SKU */}
        {activeTab === "prefixo_sku" && (
          <div className="space-y-4 max-w-5xl">
            <h3 className="text-sm font-bold text-[#1E3A8A]">Prefixo SKU</h3>
            <p className="text-xs text-[#64748B]">O prefixo SKU é usado para certificar quem é o fornecedor dos produtos numa venda...</p>
            <div className="flex items-center gap-3">
              <span className="text-xs font-semibold">Prefixo SKU:</span>
              <input type="text" value={skuPrefix} onChange={(e) => setSkuPrefix(e.target.value)} className="bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs w-32 font-mono" />
              <button className="bg-[#2563EB] text-white px-4 py-1 rounded text-xs font-bold">Salvar</button>
            </div>
          </div>
        )}

        {/* 6. CATEGORIAS I */}
        {activeTab === "categorias_i" && (
          <div className="space-y-6 max-w-5xl">
            <div>
              <h3 className="text-sm font-bold text-[#1E3A8A]">Mapeamento e Classificação de Categorias (Categorias I)</h3>
              <p className="text-xs text-[#64748B] mt-1">Crie categorias pai para agrupar as categorias do fornecedor por palavra-chave ou regras Map 1, 2 e 3.</p>
            </div>
            <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-4">
              <h4 className="text-xs font-bold text-[#1E3A8A]">Categorias Pai</h4>
              <div className="flex gap-2">
                <input type="text" value={newCatParent} onChange={(e) => setNewCatParent(e.target.value)} placeholder="Nova categoria pai..." className="flex-1 bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs" />
                <button onClick={() => { if (newCatParent) { setCatRules([...catRules, newCatParent]); setNewCatParent(""); } }} className="bg-[#2563EB] text-white px-4 py-1 rounded text-xs font-bold">Adicionar</button>
                <button onClick={() => setCatRules([])} className="bg-[#2563EB] text-white px-4 py-1 rounded text-xs font-bold">Remover</button>
              </div>
              <div className="bg-white border border-[#CBD5E1] rounded p-2 h-36 overflow-y-auto space-y-1 text-xs">
                {catRules.map((c, i) => <div key={i} className="p-1 hover:bg-[#EFF6FF] rounded">{c}</div>)}
              </div>
              <button className="bg-[#2563EB] text-white px-4 py-1.5 rounded text-xs font-bold">Guardar todas as configurações de categorias</button>
            </div>
          </div>
        )}

        {/* 7. CATEGORIAS M */}
        {activeTab === "categorias_m" && (
          <div className="space-y-6 max-w-5xl">
            <h3 className="text-sm font-bold text-[#1E3A8A]">Adicionar Lista de Categorias Únicas (Mapeamento Massivo)</h3>
            <p className="text-xs text-[#64748B]">Cole a lista de categorias únicas e identifique as que deseja agrupar em cada categoria pai.</p>
            <textarea className="w-full h-36 bg-white border border-[#CBD5E1] rounded p-2 text-xs" placeholder="Insira as listas obtidas na vertical ou separadas por vírgulas..."></textarea>
            <div className="flex gap-3">
              <button className="bg-[#2563EB] text-white px-4 py-1.5 rounded text-xs font-bold">Adicionar Lista</button>
              <button className="bg-[#2563EB] text-white px-4 py-1.5 rounded text-xs font-bold">Mapa de Categorias</button>
            </div>
          </div>
        )}

        {/* 8. DESTAQUES */}
        {activeTab === "destaques" && (
          <div className="space-y-6 max-w-5xl">
            <h3 className="text-sm font-bold text-[#1E3A8A]">Mapeamento de Destaques</h3>
            <p className="text-xs text-[#64748B]">Crie categorias pai para Destaques e associe produtos automaticamente.</p>
          </div>
        )}

        {/* 9. MARCAS */}
        {activeTab === "marcas" && (
          <div className="space-y-6 max-w-5xl">
            <h3 className="text-sm font-bold text-[#1E3A8A]">Mapeamento de Marcas e Produtos</h3>
            <p className="text-xs text-[#64748B]">Associe automaticamente produtos a uma categoria pai com base na Marca, Categoria e Subcategoria originais.</p>
          </div>
        )}

        {/* 10. DEFINIÇÕES */}
        {activeTab === "definicoes" && (
          <div className="space-y-6 max-w-5xl">
            <h3 className="text-sm font-bold text-[#1E3A8A]">Definições Gerais</h3>
            <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-4 text-xs">
              <div className="flex items-center gap-4">
                <span>Idioma da interface:</span>
                <select value={interfaceLang} onChange={(e) => setInterfaceLang(e.target.value)} className="bg-white border border-[#CBD5E1] rounded px-3 py-1">
                  <option>Português europeu</option>
                  <option>Português (Brasil)</option>
                  <option>English</option>
                </select>
                <button className="bg-[#2563EB] text-white px-3 py-1 rounded font-bold">Guardar idioma</button>
              </div>
              <label className="flex items-center space-x-2">
                <input type="checkbox" checked={autoUpdate} onChange={(e) => setAutoUpdate(e.target.checked)} />
                <span>Verificar atualizações automaticamente ao iniciar</span>
              </label>
            </div>
          </div>
        )}

        {/* 11. SOBRE */}
        {activeTab === "sobre" && (
          <div className="space-y-6 max-w-5xl text-xs text-[#1E293B]">
            <div>
              <h3 className="text-md font-bold text-[#1E3A8A]">Conversor Jumpseller</h3>
              <p className="text-[#64748B]">Versão v0.6.18 (Rust + Tauri v2 / Python Replicated)</p>
            </div>
            <div className="flex gap-3">
              <button className="bg-[#2563EB] text-white px-4 py-1.5 rounded font-bold">Verificar Atualizações</button>
              <button className="bg-[#2563EB] text-white px-4 py-1.5 rounded font-bold">Gerenciar Licença</button>
            </div>
            <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-2">
              <h4 className="font-bold text-[#1E3A8A]">Notas de versão</h4>
              <p className="text-[#64748B] leading-relaxed">
                v0.6.18 (2026-12-01) - Propagação em tempo real de preços/lucros/IVA e reescrita de alta performance em Rust + Tauri v2.
              </p>
            </div>
            <div className="space-y-1">
              <p><strong>Desenvolvedor:</strong> Alexsander Fernandes</p>
              <p><strong>Email:</strong> afgouveia90@gmail.com</p>
              <p><strong>WhatsApp:</strong> +351 923 337 992</p>
            </div>
          </div>
        )}
      </main>

      {/* Footer / Destination Path Bar */}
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
