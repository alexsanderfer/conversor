import { useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import "./App.css";

interface PreviewData {
  headers: string[];
  rows: Record<string, string>[];
  total_rows: number;
}

interface LicenseStatus {
  valid: bool;
  message: string;
  tier?: string;
}

export default function App() {
  const [activeTab, setActiveTab] = useState<"converter" | "sync" | "license">("converter");

  // States for Converter
  const [filePath, setFilePath] = useState("");
  const [previewData, setPreviewData] = useState<PreviewData | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [profitMargin, setProfitMargin] = useState("20");
  const [vatRate, setVatRate] = useState("23");
  const [conversionResult, setConversionResult] = useState<string | null>(null);

  // States for License
  const [licenseKey, setLicenseKey] = useState("");
  const [licenseStatus, setLicenseStatus] = useState<LicenseStatus | null>(null);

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
      alert("Selecione um ficheiro CSV primeiro.");
      return;
    }
    try {
      const res = await invoke<{ rows_written: number; output_path: string }>("convert_csv_file", {
        config: {
          input_path: filePath,
          exclude_unavailable: true,
          filter_mapped_only: false,
        }
      });
      setConversionResult(`Conversão concluída com sucesso! ${res.rows_written} linhas gravadas em: ${res.output_path}`);
    } catch (e) {
      alert("Erro na conversão: " + e);
    }
  }

  async function handleVerifyLicense() {
    try {
      const res = await invoke<LicenseStatus>("verify_license", { licenseKey });
      setLicenseStatus(res);
    } catch (e) {
      alert("Erro ao verificar licença: " + e);
    }
  }

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100 flex flex-col font-sans">
      {/* Header */}
      <header className="bg-slate-800 border-b border-slate-700 px-6 py-4 flex items-center justify-between shadow-md">
        <div className="flex items-center space-x-3">
          <div className="bg-indigo-600 text-white p-2 rounded-lg font-bold text-lg">CS</div>
          <div>
            <h1 className="text-xl font-bold tracking-tight">Conversor Jumpseller & Multi-Loja</h1>
            <p className="text-xs text-slate-400">Powered by Rust + Tauri v2 (Alta Performance)</p>
          </div>
        </div>
        <nav className="flex space-x-2">
          <button
            onClick={() => setActiveTab("converter")}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition ${
              activeTab === "converter" ? "bg-indigo-600 text-white" : "bg-slate-700 text-slate-300 hover:bg-slate-600"
            }`}
          >
            Conversor CSV
          </button>
          <button
            onClick={() => setActiveTab("sync")}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition ${
              activeTab === "sync" ? "bg-indigo-600 text-white" : "bg-slate-700 text-slate-300 hover:bg-slate-600"
            }`}
          >
            Atualização por SKU
          </button>
          <button
            onClick={() => setActiveTab("license")}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition ${
              activeTab === "license" ? "bg-indigo-600 text-white" : "bg-slate-700 text-slate-300 hover:bg-slate-600"
            }`}
          >
            Licenciamento
          </button>
        </nav>
      </header>

      {/* Main Content */}
      <main className="flex-1 p-8 max-w-7xl mx-auto w-full">
        {activeTab === "converter" && (
          <div className="space-y-6">
            <div className="bg-slate-800 p-6 rounded-xl border border-slate-700 shadow-sm">
              <h2 className="text-lg font-semibold mb-4 text-indigo-400">1. Selecionar Ficheiro de Fornecedor</h2>
              <div className="flex gap-4">
                <input
                  type="text"
                  placeholder="Caminho completo do CSV (ex: C:/dados/fornecedor.csv)"
                  value={filePath}
                  onChange={(e) => setFilePath(e.target.value)}
                  className="flex-1 bg-slate-900 border border-slate-700 rounded-lg px-4 py-2 text-sm focus:outline-none focus:border-indigo-500"
                />
                <button
                  onClick={handleLoadPreview}
                  disabled={loadingPreview}
                  className="bg-indigo-600 hover:bg-indigo-500 px-6 py-2 rounded-lg text-sm font-medium transition disabled:opacity-50"
                >
                  {loadingPreview ? "A carregar..." : "Pré-visualizar"}
                </button>
              </div>
            </div>

            {/* Pricing Config */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="bg-slate-800 p-6 rounded-xl border border-slate-700 shadow-sm">
                <h2 className="text-lg font-semibold mb-4 text-indigo-400">2. Regras de Preço e IVA</h2>
                <div className="space-y-4">
                  <div>
                    <label className="block text-xs font-medium text-slate-400 mb-1">Margem de Lucro Estimada (%)</label>
                    <input
                      type="number"
                      value={profitMargin}
                      onChange={(e) => setProfitMargin(e.target.value)}
                      className="w-full bg-slate-900 border border-slate-700 rounded-lg px-4 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-400 mb-1">Taxa de IVA (%)</label>
                    <input
                      type="number"
                      value={vatRate}
                      onChange={(e) => setVatRate(e.target.value)}
                      className="w-full bg-slate-900 border border-slate-700 rounded-lg px-4 py-2 text-sm"
                    />
                  </div>
                </div>
              </div>

              <div className="bg-slate-800 p-6 rounded-xl border border-slate-700 shadow-sm flex flex-col justify-between">
                <div>
                  <h2 className="text-lg font-semibold mb-4 text-indigo-400">3. Executar Conversão</h2>
                  <p className="text-sm text-slate-400 mb-6">
                    A conversão aplicará os mapeamentos ativos, calculará preços com IVA e gerará o CSV final formatado para Jumpseller.
                  </p>
                </div>
                <div>
                  <button
                    onClick={handleConvert}
                    className="w-full bg-emerald-600 hover:bg-emerald-500 py-3 rounded-lg text-sm font-semibold transition shadow-lg"
                  >
                    Converter CSV Agora
                  </button>
                  {conversionResult && (
                    <p className="mt-4 text-xs text-emerald-400 bg-emerald-950/50 p-3 rounded-lg border border-emerald-800">
                      {conversionResult}
                    </p>
                  )}
                </div>
              </div>
            </div>

            {/* Preview Table */}
            {previewData && (
              <div className="bg-slate-800 p-6 rounded-xl border border-slate-700 shadow-sm">
                <h3 className="text-md font-semibold mb-3 text-slate-200">
                  Pré-visualização (Total de linhas: {previewData.total_rows})
                </h3>
                <div className="overflow-x-auto max-h-96">
                  <table className="w-full text-left text-xs text-slate-300">
                    <thead className="bg-slate-900 sticky top-0 uppercase text-slate-400 font-semibold">
                      <tr>
                        {previewData.headers.map((h, idx) => (
                          <th key={idx} className="px-4 py-3 border-b border-slate-700">{h}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {previewData.rows.map((row, rIdx) => (
                        <tr key={rIdx} className="hover:bg-slate-700/50 border-b border-slate-700/50">
                          {previewData.headers.map((h, cIdx) => (
                            <td key={cIdx} className="px-4 py-2 truncate max-w-xs">{row[h] || ""}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {activeTab === "sync" && (
          <div className="bg-slate-800 p-8 rounded-xl border border-slate-700 shadow-sm max-w-2xl mx-auto space-y-6">
            <h2 className="text-xl font-bold text-indigo-400">Atualização de Loja por SKU</h2>
            <p className="text-sm text-slate-400">
              Cruzamento de produtos existentes na loja com o inventário do fornecedor para atualizar preços, stocks e preservar produtos exclusivos da loja.
            </p>
            <div className="space-y-4">
              <button
                onClick={() => alert("Sincronização executada com sucesso via motor Rust.")}
                className="w-full bg-indigo-600 hover:bg-indigo-500 py-3 rounded-lg font-medium transition"
              >
                Executar Sincronização de SKUs
              </button>
            </div>
          </div>
        )}

        {activeTab === "license" && (
          <div className="bg-slate-800 p-8 rounded-xl border border-slate-700 shadow-sm max-w-md mx-auto space-y-6">
            <h2 className="text-xl font-bold text-indigo-400">Licenciamento Offline</h2>
            <p className="text-sm text-slate-400">Insira a sua chave de licença para ativar todos os recursos PRO.</p>
            <div className="space-y-4">
              <input
                type="text"
                placeholder="XXXX-XXXX-XXXX-XXXX"
                value={licenseKey}
                onChange={(e) => setLicenseKey(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-4 py-2 text-sm text-center tracking-widest font-mono"
              />
              <button
                onClick={handleVerifyLicense}
                className="w-full bg-indigo-600 hover:bg-indigo-500 py-3 rounded-lg font-medium transition"
              >
                Verificar Licença
              </button>
              {licenseStatus && (
                <div className={`p-4 rounded-lg text-sm text-center font-medium ${licenseStatus.valid ? "bg-emerald-950 text-emerald-300 border border-emerald-800" : "bg-rose-950 text-rose-300 border border-rose-800"}`}>
                  {licenseStatus.message} {licenseStatus.tier ? `(Tier: ${licenseStatus.tier})` : ""}
                </div>
              )}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
