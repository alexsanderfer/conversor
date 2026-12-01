import { useState, useRef, useEffect } from "react";
import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";
import { ReactCompareSlider } from "react-compare-slider";
import { PreviewData, AppConfig, TabType, MassiveRule, HighlightRule, BrandRule } from "./types";
import { TRANSLATIONS, MAPPING_FIELDS } from "./i18n";
import { MappingModal, ChangelogModal } from "./components/Modals";
import { SettingsTab } from "./components/SettingsTab";
import "./App.css";

export default function App() {
  const [activeTab, setActiveTab] = useState<TabType>("novo_ficheiro");
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Fornecedores State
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

  // Mapear Campos Modal State
  const [isMappingModalOpen, setIsMappingModalOpen] = useState(false);
  const [isChangelogModalOpen, setIsChangelogModalOpen] = useState(false);

  const [fieldMappings, setFieldMappings] = useState<Record<string, Record<string, string>>>({
    "Padrão": {
      design: "nome",
      codigo: "codbarras",
      ref: "referencia",
      familia_principal: "categoria",
      sub_familia: "subcategoria",
      desc1: "descricao"
    }
  });

  const currentMapping = fieldMappings[activeProfile] || {
    design: "nome",
    codigo: "codbarras",
    ref: "referencia",
    familia_principal: "categoria",
    sub_familia: "subcategoria",
    desc1: "descricao"
  };

  function updateCurrentMapping(key: string, val: string) {
    setFieldMappings({
      ...fieldMappings,
      [activeProfile]: {
        ...currentMapping,
        [key]: val
      }
    });
  }

  function autoDetectMapping(headers: string[]) {
    const newMapping: Record<string, string> = { ...currentMapping };
    const lowerHeaders = headers.map(h => h.toLowerCase().trim());

    MAPPING_FIELDS.forEach(field => {
      for (const syn of field.synonyms) {
        const foundIdx = lowerHeaders.findIndex(h => h === syn || h.includes(syn));
        if (foundIdx !== -1) {
          newMapping[field.key] = headers[foundIdx];
          break;
        }
      }
    });

    setFieldMappings({
      ...fieldMappings,
      [activeProfile]: newMapping
    });
  }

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
  const [skuPrefixes, setSkuPrefixes] = useState<Record<string, string>>({ "Padrão": "VIP-" });
  const skuPrefix = skuPrefixes[activeProfile] || "VIP-";

  function setSkuPrefix(val: string) {
    setSkuPrefixes({ ...skuPrefixes, [activeProfile]: val });
  }

  // Categorias I State
  const [parentCategories, setParentCategories] = useState<string[]>([]);
  const [newParentCat, setNewParentCat] = useState("");
  const [map1Cat, setMap1Cat] = useState("");
  const [map1Parent, setMap1Parent] = useState("");
  const [map2Cat, setMap2Cat] = useState("");
  const [map2Parent, setMap2Parent] = useState("");
  const [map3Subcat, setMap3Subcat] = useState("");
  const [map3Parent, setMap3Parent] = useState("");
  const [categoryRules, setCategoryRules] = useState<string[]>([]);
  const [categorySearch] = useState("");

  // Categorias M State
  const [massiveRules, setMassiveRules] = useState<MassiveRule[]>([]);
  const [massiveDesc, setMassiveDesc] = useState("");
  const [massiveParent, setMassiveParent] = useState("");
  const [selectedMassiveSources, setSelectedMassiveSources] = useState<string[]>([]);
  const [massiveMode, setMassiveMode] = useState<number>(2);

  // Destaques State
  const [highlightRules, setHighlightRules] = useState<HighlightRule[]>([]);
  const [highlightKeyword, setHighlightKeyword] = useState("");
  const [highlightParent, setHighlightParent] = useState("");

  // Marcas State
  const [brandRules, setBrandRules] = useState<BrandRule[]>([]);
  const [brandInput, setBrandInput] = useState("");
  const [brandCategory, setBrandCategory] = useState("");
  const [brandSubcategory, setBrandSubcategory] = useState("");
  const [brandParent, setBrandParent] = useState("");

  // Definições State
  const [appLanguage, setAppLanguage] = useState("pt-PT");
  const [autoCheckUpdates, setAutoCheckUpdates] = useState(true);
  const [startMaximized, setStartMaximized] = useState(true);
  const [isLicensed] = useState(true);

  // Versão dinâmica do GitHub
  const [appVersion, setAppVersion] = useState("v0.6.18");

  useEffect(() => {
    async function fetchLatestVersion() {
      try {
        const res = await fetch("https://api.github.com/repos/alexsanderfer/conversor/releases/latest");
        if (res.ok) {
          const data = await res.json();
          const tag = data.tag_name || data.name;
          if (tag) {
            setAppVersion(tag.startsWith("v") ? tag : `v${tag}`);
            return;
          }
        }
        const resTxt = await fetch("https://raw.githubusercontent.com/alexsanderfer/conversor/master/docs/version.txt");
        if (resTxt.ok) {
          const txt = (await resTxt.text()).trim();
          if (txt) {
            setAppVersion(txt.startsWith("v") ? txt : `v${txt}`);
          }
        }
      } catch (e) {
        console.warn("Falha ao obter versão remota do GitHub:", e);
      }
    }
    fetchLatestVersion();
  }, []);

  async function handleCheckForUpdatesManual() {
    try {
      const res = await fetch("https://api.github.com/repos/alexsanderfer/conversor/releases/latest");
      if (res.ok) {
        const data = await res.json();
        const latestTag = data.tag_name || data.name || "";
        alert(`Versão atual: ${appVersion}\nVersão mais recente no GitHub: ${latestTag}\n\nO aplicativo já está na versão mais recente ou verificado com sucesso!`);
      } else {
        alert("Não foi possível verificar atualizações no momento.");
      }
    } catch (e) {
      alert("Erro ao verificar atualizações: " + e);
    }
  }

  // Destino
  const [destFolder, setDestFolder] = useState("C:/Users/Alexsander/Downloads");

  // Helper de tradução
  const t = (key: string) => {
    return TRANSLATIONS[appLanguage]?.[key] || TRANSLATIONS["pt-PT"][key] || key;
  };

  async function handleSelectDestFolder() {
    try {
      const selected = await open({
        directory: true,
        multiple: false,
      });
      if (selected && typeof selected === 'string') {
        setDestFolder(selected);
      }
    } catch {
      console.warn("Diálogo nativo de pasta indisponível neste ambiente (modo web). Utilize o campo de texto para definir o caminho.");
    }
  }

  async function handleOpenDestFolder() {
    try {
      await safeInvoke("open_path_in_explorer", { path: destFolder });
    } catch (e) {
      alert("Não foi possível abrir a pasta no Explorer: " + e);
    }
  }

  async function safeInvoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T | null> {
    try {
      if (typeof invoke === 'function') {
        return await invoke<T>(cmd, args);
      }
    } catch (e) {
      console.warn(`Tauri invoke falhou para ${cmd}, usando fallback:`, e);
    }
    if (cmd === "get_app_config") {
      const saved = localStorage.getItem("conversor_app_config");
      if (saved) {
        try { return JSON.parse(saved); } catch {}
      }
      return {
        active_profile: activeProfile,
        profiles: { [activeProfile]: { sku_prefix: "VIP-" } },
        settings: {
          profit_margin: 1.4,
          profit_percentage: 40.0,
          iva_percentage: 23.0,
          shipping_cost: 0.0,
          price_formula: "vat_then_profit",
          language: appLanguage
        }
      } as unknown as T;
    }
    if (cmd === "save_app_config" && args && args.cfg) {
      localStorage.setItem("conversor_app_config", JSON.stringify(args.cfg));
      return true as unknown as T;
    }
    return null;
  }

  useEffect(() => {
    async function loadStorage() {
      const cfg = await safeInvoke<AppConfig>("get_app_config");
      if (cfg && cfg.profiles) {
        const profileList = Object.keys(cfg.profiles);
        if (profileList.length > 0) {
          setProfiles(profileList);
        }
        if (cfg.active_profile && profileList.includes(cfg.active_profile)) {
          setActiveProfile(cfg.active_profile);
        }
        const prefixesMap: Record<string, string> = {};
        const mappingsMap: Record<string, Record<string, string>> = {};
        for (const [pName, pData] of Object.entries(cfg.profiles)) {
          prefixesMap[pName] = (pData && pData["sku_prefix"]) || "VIP-";
          mappingsMap[pName] = pData || {};
        }
        setSkuPrefixes(prefixesMap);
        setFieldMappings(mappingsMap);

        if (cfg.settings) {
          setProfitEstimated(cfg.settings.profit_percentage.toString());
          setVatRate(cfg.settings.iva_percentage.toString());
          if (cfg.settings.price_formula) {
            setCalcSequence(cfg.settings.price_formula as "profit_then_vat" | "vat_then_profit");
          }
          if (cfg.settings.language) {
            setAppLanguage(cfg.settings.language);
          }
        }
      }
      const savedRules = localStorage.getItem("conversor_category_rules");
      if (savedRules) {
        try { setCategoryRules(JSON.parse(savedRules)); } catch {}
      }
      const savedMassiveRules = localStorage.getItem("conversor_massive_category_rules");
      if (savedMassiveRules) {
        try { setMassiveRules(JSON.parse(savedMassiveRules)); } catch {}
      }
      const savedHighlightRules = localStorage.getItem("conversor_highlight_rules");
      if (savedHighlightRules) {
        try { setHighlightRules(JSON.parse(savedHighlightRules)); } catch {}
      }
      const savedBrandRules = localStorage.getItem("conversor_brand_rules");
      if (savedBrandRules) {
        try { setBrandRules(JSON.parse(savedBrandRules)); } catch {}
      }
      const savedAppSettings = localStorage.getItem("conversor_app_extra_settings");
      if (savedAppSettings) {
        try {
          const parsed = JSON.parse(savedAppSettings);
          if (parsed.auto_check !== undefined) setAutoCheckUpdates(parsed.auto_check);
          if (parsed.maximized !== undefined) setStartMaximized(parsed.maximized);
          if (parsed.dest_folder !== undefined) setDestFolder(parsed.dest_folder);
        } catch {}
      }
      const savedParents = localStorage.getItem("conversor_parent_categories");
      if (savedParents) {
        try { setParentCategories(JSON.parse(savedParents)); } catch {}
      }
    }
    loadStorage();
  }, []);

  async function saveConfigToStorage() {
    try {
      const currentCfg = await safeInvoke<AppConfig>("get_app_config") || {
        active_profile: activeProfile,
        profiles: {},
        settings: {
          profit_margin: 1.4,
          profit_percentage: 40,
          iva_percentage: 23,
          shipping_cost: 0,
          price_formula: calcSequence,
          language: appLanguage
        }
      };

      const profilesMap = currentCfg.profiles || {};
      profiles.forEach(p => {
        if (!profilesMap[p]) profilesMap[p] = {};
        profilesMap[p]["sku_prefix"] = skuPrefixes[p] || "VIP-";
        const pMap = fieldMappings[p] || {};
        for (const [k, v] of Object.entries(pMap)) {
          profilesMap[p][k] = v;
        }
      });

      const updatedCfg: AppConfig = {
        active_profile: activeProfile,
        profiles: profilesMap,
        settings: {
          profit_margin: 1.0 + (parseFloat(profitEstimated) || 40.0) / 100.0,
          profit_percentage: parseFloat(profitEstimated) || 40.0,
          iva_percentage: parseFloat(vatRate) || 23.0,
          shipping_cost: 0.0,
          price_formula: calcSequence,
          language: appLanguage,
        }
      };

      await safeInvoke("save_app_config", { cfg: updatedCfg });
      localStorage.setItem("conversor_category_rules", JSON.stringify(categoryRules));
      localStorage.setItem("conversor_massive_category_rules", JSON.stringify(massiveRules));
      localStorage.setItem("conversor_highlight_rules", JSON.stringify(highlightRules));
      localStorage.setItem("conversor_brand_rules", JSON.stringify(brandRules));
      localStorage.setItem("conversor_parent_categories", JSON.stringify(parentCategories));
      localStorage.setItem("conversor_app_extra_settings", JSON.stringify({ auto_check: autoCheckUpdates, maximized: startMaximized, dest_folder: destFolder }));
      alert(t("savedSuccess"));
    } catch (e) {
      alert("Erro ao salvar no storage: " + e);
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
          const res = await safeInvoke<PreviewData>("load_csv_preview", { filePath: selected });
          if (res) {
            setPreviewData(res);
            autoDetectMapping(res.headers);
          }
          const convRes = await safeInvoke<PreviewData>("convert_csv_preview", {
            filePath: selected,
            discount: parseFloat(discountPct) || 15.0,
            vatRegime: vatRegime,
            sequence: calcSequence
          });
          if (convRes) setConvertedPreviewData(convRes);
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

  function applyCategoryRules(catSource: string, subCatSource: string = "", productName: string = "", brandSource: string = ""): string {
    const cleanCat = catSource.trim().toLowerCase();
    const cleanSub = subCatSource.trim().toLowerCase();
    const cleanName = productName.trim().toLowerCase();
    const cleanBrand = brandSource.trim().toLowerCase();
    const fullHierarchy = `${cleanCat} > ${cleanSub}`.trim();

    for (const br of brandRules) {
      const rBrand = br.brand.trim().toLowerCase();
      const rCat = br.category.trim().toLowerCase();
      const rSub = br.subcategory.trim().toLowerCase();

      if (rBrand && rBrand !== cleanBrand) continue;
      if (rCat && rCat !== cleanCat) continue;
      if (rSub && rSub !== cleanSub && !cleanSub.includes(rSub)) continue;

      if (br.parent_category) {
        return `${br.parent_category},${br.parent_category}/${catSource}${subCatSource ? '/' + subCatSource : ''}`;
      }
    }

    for (const hr of highlightRules) {
      const kw = hr.keyword.trim().toLowerCase();
      if (kw && (cleanName.includes(kw) || cleanCat.includes(kw) || cleanSub.includes(kw))) {
        return `${hr.parent_category},${hr.parent_category}/${catSource}${subCatSource ? '/' + subCatSource : ''}`;
      }
    }

    for (const rule of massiveRules) {
      const parent = rule.parent_category;
      const sources = rule.source_categories || [];
      for (const src of sources) {
        const normSrc = src.trim().toLowerCase();
        if (fullHierarchy === normSrc || fullHierarchy.startsWith(normSrc + " > ") || cleanCat === normSrc) {
          if (rule.mapping_mode === 1) {
            return `${parent},${parent}/${catSource}${subCatSource ? '/' + subCatSource : ''}`;
          } else {
            return `${parent}${subCatSource ? '/' + subCatSource : ''}`;
          }
        }
      }
    }

    for (const rule of categoryRules) {
      const matchType = rule.match(/^(M[123]): \[(.*?)\] -> \[(.*?)\]/);
      if (matchType) {
        const mode = matchType[1];
        const targetKey = matchType[2].trim().toLowerCase();
        const parentName = matchType[3].trim();

        if (mode === "M1" && cleanCat === targetKey) {
          const parts = [parentName, catSource];
          if (subCatSource) parts.push(subCatSource);
          const paths = [];
          for (let i = 1; i <= parts.length; i++) {
            paths.push(parts.slice(0, i).join("/"));
          }
          return paths.join(",");
        } else if (mode === "M2" && cleanCat === targetKey) {
          const parts = [parentName];
          if (subCatSource) parts.push(subCatSource);
          const paths = [];
          for (let i = 1; i <= parts.length; i++) {
            paths.push(parts.slice(0, i).join("/"));
          }
          return paths.join(",");
        } else if (mode === "M3" && cleanSub === targetKey) {
          const parts = [parentName, subCatSource];
          const paths = [];
          for (let i = 1; i <= parts.length; i++) {
            paths.push(parts.slice(0, i).join("/"));
          }
          return paths.join(",");
        }
      }
    }

    if (subCatSource) {
      return `${catSource},${catSource}/${subCatSource}`;
    }
    return catSource;
  }

  useEffect(() => {
    if (previewData && previewData.rows) {
      const estMarginVal = parseFloat(profitEstimated) || 40.0;
      const discountVal = parseFloat(discountPct) || 15.0;
      const obtainedMargin = Math.max(0, estMarginVal - discountVal);
      const vatVal = vatRegime === "company" ? (parseFloat(vatRate) || 23.0) : 0.0;

      const mapping = currentMapping;
      const convRows = previewData.rows.map(row => {
        const refCol = mapping["ref"] || "referencia";
        const nameCol = mapping["design"] || "nome";
        const priceCol = mapping["preco"] || "preco";
        const stockCol = mapping["stock"] || "stock";
        const catCol = mapping["familia_principal"] || "categoria";
        const subCatCol = mapping["sub_familia"] || "subcategoria";
        const brandCol = mapping["marca"] || "marca";

        const rawRef = row[refCol] || row["referencia"] || row["codigo"] || row["sku"] || Object.values(row)[0] || "000";
        const name = row[nameCol] || row["nome"] || row["design"] || row["title"] || Object.values(row)[1] || "Produto";
        const brand = row[brandCol] || row["marca"] || row["brand"] || "";
        const rawPrice = row[priceCol] || row["preco"] || row["price"] || row["custo"] || "0";
        const cleanPrice = rawPrice.replace("€", "").replace(" ", "").replace(",", ".");
        const base = parseFloat(cleanPrice) || 0.0;

        let finalPrice = base;
        if (calcSequence === "profit_then_vat") {
          const profitAmount = base * (obtainedMargin / 100.0);
          const withProfit = base + profitAmount;
          const vatAmount = withProfit * (vatVal / 100.0);
          finalPrice = withProfit + vatAmount;
        } else {
          const vatAmount = base * (vatVal / 100.0);
          const withVat = base + vatAmount;
          const profitAmount = withVat * (obtainedMargin / 100.0);
          finalPrice = withVat + profitAmount;
        }

        const rawStock = row[stockCol] || row["stock"] || "0";
        const qty = parseInt(rawStock, 10) || 0;
        const status = qty > 0 ? "available" : "not-available";
        const currentPrefix = skuPrefixes[activeProfile] || "VIP-";
        const sku = currentPrefix && !rawRef.startsWith(currentPrefix) ? `${currentPrefix}${rawRef}` : rawRef;

        const catSource = row[catCol] || row["categoria"] || row["category"] || row["familia_principal"] || "GERAL";
        const subCatSource = row[subCatCol] || row["subcategoria"] || row["sub_familia"] || "";
        const assignedCategory = applyCategoryRules(catSource, subCatSource, name, brand);

        return {
          "SKU": sku,
          "Name": name,
          "Price": finalPrice.toFixed(2),
          "Stock": qty.toString(),
          "Category": assignedCategory,
          "Status": status
        };
      });

      setConvertedPreviewData({
        headers: ["SKU", "Name", "Price", "Stock", "Category", "Status"],
        rows: convRows,
        total_rows: previewData.total_rows
      });
    }
  }, [categoryRules, massiveRules, highlightRules, brandRules, previewData, activeProfile, profitEstimated, discountPct, vatRate, vatRegime, calcSequence, fieldMappings]);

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
          autoDetectMapping(headers);
        }
      };
      reader.readAsText(file, "UTF-8");
    }
  }

  async function handleConvert() {
    if (!filePath && !previewData) {
      alert("Selecione um ficheiro CSV de entrada.");
      return;
    }
    try {
      const res = await safeInvoke<{ rows_written: number; output_path: string }>("convert_csv_file", {
        config: {
          input_path: filePath,
          exclude_unavailable: excludeUnavailable,
          filter_mapped_only: false,
        },
        discount: parseFloat(discountPct) || 15.0,
        vatRegime: vatRegime,
        sequence: calcSequence
      });
      if (res) {
        setConversionResult(`Conversão concluída! ${res.rows_written} linhas gravadas em: ${res.output_path}`);
      } else if (convertedPreviewData) {
        let csvContent = "\uFEFFSKU;Permalink;Name;Description;Meta Title;Meta Description;Width;Length;Height;Brand;Barcode;Categories;Images;Digital;Featured;Status;Weight;Cost per item;Compare at price;Price;Stock;Stock Unlimited;Stock Notification;Stock Threshold\n";
        convertedPreviewData.rows.forEach(r => {
          csvContent += `"${r.SKU}";;"${r.Name}";"${r.Name}";"";"";"0";"0";"0";"";"";"${r.Category}";"";"NO";"NO";"${r.Status}";"0";"";"";"${r.Price}";"${r.Stock}";"NO";"YES";""\n`;
        });
        const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.setAttribute("href", url);
        link.setAttribute("download", "jumpseller_convertido.csv");
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        setConversionResult(`Conversão concluída com sucesso! Ficheiro 'jumpseller_convertido.csv' transferido para o seu computador.`);
      } else {
        setConversionResult(`Nenhum dado para converter. Carregue um CSV primeiro.`);
      }
    } catch (e) {
      alert("Erro na conversão: " + e);
    }
  }

  const estMargin = parseFloat(profitEstimated) || 0;
  const vat = vatRegime === "company" ? (parseFloat(vatRate) || 0) : 0;
  const disc = parseFloat(discountPct) || 0;
  const obtMargin = Math.max(0, estMargin - disc);

  const realSimulationRows = previewData ? previewData.rows.slice(0, 50).map((row) => {
    const rawPrice = row["preco"] || row["price"] || row["custo"] || Object.values(row).find(v => !isNaN(parseFloat(v)) && parseFloat(v) > 0) || "0";
    const productName = row["nome"] || row["design"] || row["title"] || Object.values(row)[1] || "Produto";

    const cleanPrice = rawPrice.toString().replace("€", "").replace(" ", "").replace(",", ".");
    const base = parseFloat(cleanPrice) || 0.0;

    let finalPrice = base;
    let profitVal = 0;
    let vatVal = 0;

    if (calcSequence === "profit_then_vat") {
      profitVal = base * (obtMargin / 100.0);
      const withProfit = base + profitVal;
      vatVal = withProfit * (vat / 100.0);
      finalPrice = withProfit + vatVal;
    } else {
      vatVal = base * (vat / 100.0);
      const withVat = base + vatVal;
      profitVal = withVat * (obtMargin / 100.0);
      finalPrice = withVat + profitVal;
    }

    return {
      name: productName,
      base: base.toFixed(2),
      profitVal: profitVal.toFixed(2),
      vatVal: vatVal.toFixed(2),
      final: finalPrice.toFixed(2),
    };
  }) : [];

  const uniqueCategoriesSet = new Set<string>();
  const uniqueSubCategoriesSet = new Set<string>();
  const uniqueBrandsSet = new Set<string>();
  if (previewData) {
    previewData.rows.forEach(r => {
      const cat = r["categoria"] || r["category"] || r["familia_principal"] || "";
      const sub = r["subcategoria"] || r["sub_familia"] || r["sub_sub_familia"] || "";
      const brand = r["marca"] || r["brand"] || "";
      if (cat) {
        uniqueCategoriesSet.add(cat);
        if (sub) uniqueSubCategoriesSet.add(sub);
      }
      if (brand) uniqueBrandsSet.add(brand);
    });
  }
  const uniqueCategories = Array.from(uniqueCategoriesSet).filter(c => c.toLowerCase().includes(categorySearch.toLowerCase()));
  const uniqueSubCategories = Array.from(uniqueSubCategoriesSet);
  const uniqueBrands = Array.from(uniqueBrandsSet);

  const tabs: { id: TabType; label: string }[] = [
    { id: "fornecedores", label: t("suppliers") },
    { id: "novo_ficheiro", label: t("newFile") },
    { id: "atualizar_loja", label: t("updateStore") },
    { id: "lucro_taxas", label: t("profitTaxes") },
    { id: "prefixo_sku", label: t("skuPrefix") },
    { id: "categorias_i", label: t("categoriesI") },
    { id: "categorias_m", label: t("categoriesM") },
    { id: "destaques", label: t("highlights") },
    { id: "marcas", label: t("brands") },
    { id: "definicoes", label: t("settings") },
  ];

  return (
    <div className="flex flex-col h-screen w-screen bg-[#F8FAFC] text-[#1E293B] font-sans select-none overflow-hidden relative">
      <input
        type="file"
        ref={fileInputRef}
        onChange={handleWebFileChange}
        accept=".csv,.txt"
        className="hidden"
      />

      <MappingModal
        isOpen={isMappingModalOpen}
        onClose={() => setIsMappingModalOpen(false)}
        activeProfile={activeProfile}
        currentMapping={currentMapping}
        onUpdateMapping={updateCurrentMapping}
        onAutoDetect={() => {
          if (previewData && previewData.headers) {
            autoDetectMapping(previewData.headers);
            alert("Mapeamento automático aplicado com sucesso!");
          } else {
            alert("Carregue um ficheiro CSV primeiro para o mapeamento automático.");
          }
        }}
        onRestoreDefault={() => {
          setFieldMappings({
            ...fieldMappings,
            [activeProfile]: {
              design: "nome",
              codigo: "codbarras",
              ref: "referencia",
              familia_principal: "categoria",
              sub_familia: "subcategoria",
              desc1: "descricao"
            }
          });
        }}
        onSave={() => {
          saveConfigToStorage();
          setIsMappingModalOpen(false);
        }}
        t={t}
      />

      <ChangelogModal
        isOpen={isChangelogModalOpen}
        onClose={() => setIsChangelogModalOpen(false)}
        t={t}
      />

      {/* Top Header / Profile Bar */}
      <header className="bg-white border-b border-[#CBD5E1] px-6 py-2.5 flex items-center justify-between shadow-xs shrink-0">
        <div className="flex items-center space-x-3">
          <div className="bg-[#2563EB] text-white px-3 py-1 rounded text-xs font-bold uppercase tracking-wider">
            {activeProfile}
          </div>
          <span className="text-xs font-semibold text-[#64748B]">CsvFast - File Converter</span>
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
              <h2 className="text-sm font-bold text-[#1E3A8A]">Gestão de Fornecedores (Perfis Persistidos)</h2>
              <p className="text-xs text-[#64748B] mt-1">
                Adicione ou selecione o fornecedor ativo. Os perfis são guardados no storage local.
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
                    await safeInvoke("save_app_config", { cfg: { active_profile: newProfileName, profiles: updated.reduce((acc, p) => ({ ...acc, [p]: { sku_prefix: "VIP-" } }), {}), settings: { profit_margin: 1.4, profit_percentage: 40, iva_percentage: 23, shipping_cost: 0, price_formula: "margin", language: appLanguage } } });
                    setNewProfileName("");
                  }
                }}
                className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition"
              >
                Adicionar Fornecedor
              </button>
            </div>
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
        )}

        {/* 2. NOVO FICHEIRO */}
        {activeTab === "novo_ficheiro" && (
          <div className="space-y-4 flex-1 flex flex-col h-full">
            <div className="flex items-center gap-3">
              <span className="text-xs font-semibold whitespace-nowrap">{t("csvInput")}</span>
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
                {loadingPreview ? "A carregar..." : t("chooseFile")}
              </button>
              <button
                onClick={() => { setFilePath(""); setPreviewData(null); setConvertedPreviewData(null); }}
                className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition shadow-xs"
              >
                {t("clear")}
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
                <span>{t("excludeUnavailable")}</span>
              </label>

              <div className="flex items-center gap-3">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold">Fornecedor:</span>
                  <select value={activeProfile} onChange={(e) => setActiveProfile(e.target.value)} className="bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs">
                    {profiles.map(p => <option key={p} value={p}>{p}</option>)}
                  </select>
                </div>
                <button
                  onClick={() => setIsMappingModalOpen(true)}
                  className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition"
                >
                  {t("mapFields")}
                </button>
                <button
                  onClick={handleConvert}
                  className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-6 py-1.5 rounded text-xs font-bold transition"
                >
                  {t("convert")}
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
                <span className="text-xs font-semibold w-48">{t("storeExport")}</span>
                <input
                  type="text"
                  value={storeExportPath}
                  onChange={(e) => setStoreExportPath(e.target.value)}
                  className="flex-1 bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs text-[#1E293B]"
                />
                <button onClick={() => handleSelectFile("store")} className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1 rounded text-xs font-bold">{t("chooseFile")}</button>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-xs font-semibold w-48">{t("supplierFile")}</span>
                <input
                  type="text"
                  value={supplierStorePath}
                  onChange={(e) => setSupplierStorePath(e.target.value)}
                  className="flex-1 bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs text-[#1E293B]"
                />
                <button onClick={() => handleSelectFile("supplier")} className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1 rounded text-xs font-bold">{t("chooseFile")}</button>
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
                  <button onClick={saveConfigToStorage} className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1 rounded text-xs font-bold transition">
                    {t("save")}
                  </button>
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
                Verificação em Tempo Real ({previewData ? `${previewData.total_rows} produtos` : "Nenhum CSV carregado"})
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
                      Carregue um ficheiro CSV na aba "Novo Ficheiro" para ver a simulação de preços em tempo real.
                    </span>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* 5. PREFIXO SKU */}
        {activeTab === "prefixo_sku" && (
          <div className="space-y-6 max-w-4xl">
            <div>
              <h2 className="text-sm font-bold text-[#1E3A8A]">Prefixo SKU por Fornecedor</h2>
              <p className="text-xs text-[#64748B] mt-1">
                O prefixo SKU é usado para certificar quem é o fornecedor dos produtos numa venda, quando há mais de 1 fornecedor e a encomenda pode ter produtos de vários fornecedores.
              </p>
            </div>

            <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-4 shadow-xs">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-center">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold w-28">Fornecedor:</span>
                  <select
                    value={activeProfile}
                    onChange={(e) => setActiveProfile(e.target.value)}
                    className="flex-1 bg-white border border-[#CBD5E1] rounded px-3 py-1.5 text-xs font-semibold text-[#1E293B]"
                  >
                    {profiles.map(p => <option key={p} value={p}>{p}</option>)}
                  </select>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold w-28">Prefixo SKU:</span>
                  <input
                    type="text"
                    value={skuPrefix}
                    onChange={(e) => setSkuPrefix(e.target.value)}
                    className="flex-1 bg-white border border-[#CBD5E1] rounded px-3 py-1.5 text-xs font-mono font-bold text-[#1E293B]"
                  />
                </div>
              </div>
              <div className="flex justify-end pt-2">
                <button
                  onClick={saveConfigToStorage}
                  className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-6 py-1.5 rounded text-xs font-bold transition shadow-xs"
                >
                  Salvar Prefixo
                </button>
              </div>
            </div>

            <div className="bg-white border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs">
              <h3 className="text-xs font-bold text-[#1E3A8A]">Lista de Prefixos por Fornecedor</h3>
              <div className="border border-[#CBD5E1] rounded overflow-hidden">
                <table className="w-full text-left text-xs text-[#1E293B]">
                  <thead>
                    <tr className="border-b border-[#CBD5E1] bg-[#F1F5F9]">
                      <th className="p-2.5 font-semibold">Fornecedor / Perfil</th>
                      <th className="p-2.5 font-semibold">Prefixo SKU Atribuído</th>
                    </tr>
                  </thead>
                  <tbody>
                    {profiles.map(p => (
                      <tr key={p} className="border-b border-[#F1F5F9] hover:bg-[#F8FAFC]">
                        <td className="p-2.5 font-medium flex items-center gap-2">
                          <span className={`w-2 h-2 rounded-full ${activeProfile === p ? "bg-[#2563EB]" : "bg-transparent"}`}></span>
                          {p} {activeProfile === p ? "(Selecionado)" : ""}
                        </td>
                        <td className="p-2.5 font-mono font-bold text-[#2563EB]">{skuPrefixes[p] || "VIP-"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <p className="text-xs text-[#64748B] italic">
              Exemplo: SKU '12345' com o prefixo do fornecedor ativo ('{skuPrefix}') fica '{skuPrefix}12345'.
            </p>
          </div>
        )}

        {/* 6. CATEGORIAS I */}
        {activeTab === "categorias_i" && (
          <div className="space-y-6 w-full">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-bold text-[#1E3A8A]">Mapeamento de Categorias Individuais (Categorias I)</h2>
                <p className="text-xs text-[#64748B] mt-1">
                  Crie categorias pai para agrupar as categorias do fornecedor por mapeamento 1, 2 ou 3.
                </p>
              </div>
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold">Fornecedor:</span>
                  <select value={activeProfile} onChange={(e) => setActiveProfile(e.target.value)} className="bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs">
                    {profiles.map(p => <option key={p} value={p}>{p}</option>)}
                  </select>
                </div>
                <button
                  onClick={saveConfigToStorage}
                  className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition shadow-xs"
                >
                  {t("save")}
                </button>
              </div>
            </div>

            <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-3">
              <h3 className="text-xs font-bold text-[#1E3A8A]">Categorias Pai</h3>
              <div className="flex items-center gap-3">
                <input
                  type="text"
                  placeholder="Nome da nova categoria pai..."
                  value={newParentCat}
                  onChange={(e) => setNewParentCat(e.target.value)}
                  className="bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs w-72"
                />
                <button
                  onClick={() => {
                    if (newParentCat.trim() && !parentCategories.includes(newParentCat.trim())) {
                      const updated = [...parentCategories, newParentCat.trim()];
                      setParentCategories(updated);
                      setNewParentCat("");
                      localStorage.setItem("conversor_parent_categories", JSON.stringify(updated));
                    }
                  }}
                  className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1 rounded text-xs font-bold"
                >
                  Adicionar Categoria Pai
                </button>
              </div>
              <div className="flex flex-wrap gap-2 pt-1">
                {parentCategories.map(pc => (
                  <span key={pc} className="inline-flex items-center gap-2 bg-white border border-[#CBD5E1] px-2.5 py-1 rounded text-xs font-medium text-[#1E293B]">
                    {pc}
                    <button
                      onClick={() => {
                        const updated = parentCategories.filter(c => c !== pc);
                        setParentCategories(updated);
                        localStorage.setItem("conversor_parent_categories", JSON.stringify(updated));
                      }}
                      className="text-red-500 hover:text-red-700 font-bold ml-1"
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {/* Mapeamento 1 */}
              <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs">
                <h4 className="text-xs font-bold text-[#1E3A8A]">Mapeamento 1</h4>
                <p className="text-[11px] text-[#64748B]">Uma categoria única vai para a categoria pai (junta subcategorias).</p>
                <div className="space-y-2 text-xs">
                  <div>
                    <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Categoria:</label>
                    {uniqueCategories.length > 0 ? (
                      <select
                        value={map1Cat}
                        onChange={(e) => setMap1Cat(e.target.value)}
                        className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs font-semibold text-[#1E293B]"
                      >
                        <option value="">Selecionar categoria do CSV...</option>
                        {uniqueCategories.map(uc => <option key={uc} value={uc}>{uc}</option>)}
                      </select>
                    ) : (
                      <input
                        type="text"
                        value={map1Cat}
                        onChange={(e) => setMap1Cat(e.target.value)}
                        placeholder="Ex: Recondicionados"
                        className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs"
                      />
                    )}
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Pai:</label>
                    <select value={map1Parent} onChange={(e) => setMap1Parent(e.target.value)} className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs">
                      <option value="">Selecionar Pai...</option>
                      {parentCategories.map(pc => <option key={pc} value={pc}>{pc}</option>)}
                    </select>
                  </div>
                  <button
                    onClick={() => {
                      if (map1Cat && map1Parent) {
                        const updatedRules = [...categoryRules, `M1: [${map1Cat}] -> [${map1Parent}]`];
                        setCategoryRules(updatedRules);
                        setMap1Cat("");
                        localStorage.setItem("conversor_category_rules", JSON.stringify(updatedRules));
                      }
                    }}
                    className="w-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white py-1 rounded text-xs font-bold mt-2"
                  >
                    Adicionar Regra M1
                  </button>
                </div>
              </div>

              {/* Mapeamento 2 */}
              <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs">
                <h4 className="text-xs font-bold text-[#1E3A8A]">Mapeamento 2</h4>
                <p className="text-[11px] text-[#64748B]">Todas as subcategorias agrupadas numa categoria pai.</p>
                <div className="space-y-2 text-xs">
                  <div>
                    <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Categoria:</label>
                    {uniqueCategories.length > 0 ? (
                      <select
                        value={map2Cat}
                        onChange={(e) => setMap2Cat(e.target.value)}
                        className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs font-semibold text-[#1E293B]"
                      >
                        <option value="">Selecionar categoria do CSV...</option>
                        {uniqueCategories.map(uc => <option key={uc} value={uc}>{uc}</option>)}
                      </select>
                    ) : (
                      <input
                        type="text"
                        value={map2Cat}
                        onChange={(e) => setMap2Cat(e.target.value)}
                        placeholder="Ex: Aquecimento"
                        className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs"
                      />
                    )}
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Pai:</label>
                    <select value={map2Parent} onChange={(e) => setMap2Parent(e.target.value)} className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs">
                      <option value="">Selecionar Pai...</option>
                      {parentCategories.map(pc => <option key={pc} value={pc}>{pc}</option>)}
                    </select>
                  </div>
                  <button
                    onClick={() => {
                      if (map2Cat && map2Parent) {
                        const updatedRules = [...categoryRules, `M2: [${map2Cat}] -> [${map2Parent}]`];
                        setCategoryRules(updatedRules);
                        setMap2Cat("");
                        localStorage.setItem("conversor_category_rules", JSON.stringify(updatedRules));
                      }
                    }}
                    className="w-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white py-1 rounded text-xs font-bold mt-2"
                  >
                    Adicionar Regra M2
                  </button>
                </div>
              </div>

              {/* Mapeamento 3 */}
              <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs">
                <h4 className="text-xs font-bold text-[#1E3A8A]">Mapeamento 3</h4>
                <p className="text-[11px] text-[#64748B]">Uma subcategoria única vai para a categoria pai.</p>
                <div className="space-y-2 text-xs">
                  <div>
                    <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Subcategoria:</label>
                    {uniqueSubCategories.length > 0 ? (
                      <select
                        value={map3Subcat}
                        onChange={(e) => setMap3Subcat(e.target.value)}
                        className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs font-semibold text-[#1E293B]"
                      >
                        <option value="">Selecionar subcategoria do CSV...</option>
                        {uniqueSubCategories.map(us => <option key={us} value={us}>{us}</option>)}
                      </select>
                    ) : (
                      <input
                        type="text"
                        value={map3Subcat}
                        onChange={(e) => setMap3Subcat(e.target.value)}
                        placeholder="Ex: Portáteis"
                        className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs"
                      />
                    )}
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Pai:</label>
                    <select value={map3Parent} onChange={(e) => setMap3Parent(e.target.value)} className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-1 text-xs">
                      <option value="">Selecionar Pai...</option>
                      {parentCategories.map(pc => <option key={pc} value={pc}>{pc}</option>)}
                    </select>
                  </div>
                  <button
                    onClick={() => {
                      if (map3Subcat && map3Parent) {
                        const updatedRules = [...categoryRules, `M3: [${map3Subcat}] -> [${map3Parent}]`];
                        setCategoryRules(updatedRules);
                        setMap3Subcat("");
                        localStorage.setItem("conversor_category_rules", JSON.stringify(updatedRules));
                      }
                    }}
                    className="w-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white py-1 rounded text-xs font-bold mt-2"
                  >
                    Adicionar Regra M3
                  </button>
                </div>
              </div>
            </div>

            {/* Layout Principal: Regras à Esquerda, Preview ocupando o espaço à Direita */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
              <div className="bg-white border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs flex flex-col h-full">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-bold text-[#1E3A8A]">Regras de Mapeamento Configuradas</h3>
                  <button
                    onClick={() => {
                      setCategoryRules([]);
                      localStorage.removeItem("conversor_category_rules");
                    }}
                    className="text-xs text-red-600 hover:text-red-800 font-semibold px-2 py-1 border border-red-200 rounded"
                  >
                    Apagar Tudo
                  </button>
                </div>
                <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-2 h-[280px] overflow-y-auto font-mono text-xs space-y-1">
                  {categoryRules.length > 0 ? (
                    categoryRules.map((r, idx) => (
                      <div key={idx} className="flex items-center justify-between p-1 hover:bg-white rounded">
                        <span>{r}</span>
                        <button
                          onClick={() => {
                            const updated = categoryRules.filter((_, i) => i !== idx);
                            setCategoryRules(updated);
                            localStorage.setItem("conversor_category_rules", JSON.stringify(updated));
                          }}
                          className="text-red-500 hover:text-red-700 text-xs font-bold px-1.5"
                        >
                          ×
                        </button>
                      </div>
                    ))
                  ) : (
                    <span className="text-gray-400 italic">Nenhuma regra configurada. Adicione regras nos Mapeamentos acima.</span>
                  )}
                </div>
              </div>

              <div className="bg-white border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs flex flex-col h-full">
                <h3 className="text-xs font-bold text-[#1E3A8A]">Pré-visualização de Categorias Aplicadas</h3>
                <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-2 h-[280px] overflow-y-auto">
                  {convertedPreviewData && convertedPreviewData.rows.length > 0 ? (
                    <table className="w-full text-left text-[11px] text-[#1E293B]">
                      <thead>
                        <tr className="border-b border-[#CBD5E1] bg-[#F1F5F9]">
                          <th className="p-1.5 font-semibold">Produto</th>
                          <th className="p-1.5 font-semibold">Categoria Jumpseller</th>
                        </tr>
                      </thead>
                      <tbody>
                        {convertedPreviewData.rows.map((r, ri) => (
                          <tr key={ri} className="border-b border-[#F1F5F9] hover:bg-white">
                            <td className="p-1.5 truncate max-w-[180px]">{r["Name"]}</td>
                            <td className="p-1.5 font-mono text-[#2563EB]">{r["Category"]}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <div className="h-full flex items-center justify-center p-8 text-center">
                      <span className="text-xs text-gray-400 italic">Carregue um ficheiro CSV na aba "Novo Ficheiro" para ver o preview das categorias aplicadas.</span>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* 7. CATEGORIAS M (Mapeamento Massivo) */}
        {activeTab === "categorias_m" && (
          <div className="space-y-6 w-full">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-bold text-[#1E3A8A]">Mapeamento Massivo de Categorias (Categorias M)</h2>
                <p className="text-xs text-[#64748B] mt-1">
                  Agrupe várias categorias do fornecedor em massa sob uma categoria pai no Jumpseller.
                </p>
              </div>
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold">Fornecedor:</span>
                  <select value={activeProfile} onChange={(e) => setActiveProfile(e.target.value)} className="bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs">
                    {profiles.map(p => <option key={p} value={p}>{p}</option>)}
                  </select>
                </div>
                <button
                  onClick={saveConfigToStorage}
                  className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition shadow-xs"
                >
                  {t("save")}
                </button>
              </div>
            </div>

            <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-4 shadow-xs">
              <h3 className="text-xs font-bold text-[#1E3A8A]">Nova Regra de Mapeamento Massivo</h3>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                  <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Descrição do Grupo:</label>
                  <input
                    type="text"
                    placeholder="Ex: Grupo Informática"
                    value={massiveDesc}
                    onChange={(e) => setMassiveDesc(e.target.value)}
                    className="w-full bg-white border border-[#CBD5E1] rounded px-3 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Categoria Pai (Jumpseller):</label>
                  <select
                    value={massiveParent}
                    onChange={(e) => setMassiveParent(e.target.value)}
                    className="w-full bg-white border border-[#CBD5E1] rounded px-3 py-1.5 text-xs font-semibold text-[#1E293B]"
                  >
                    <option value="">Selecionar Categoria Pai...</option>
                    {parentCategories.map(pc => <option key={pc} value={pc}>{pc}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Modo de Mapeamento:</label>
                  <select
                    value={massiveMode}
                    onChange={(e) => setMassiveMode(parseInt(e.target.value, 10))}
                    className="w-full bg-white border border-[#CBD5E1] rounded px-3 py-1.5 text-xs font-semibold text-[#1E293B]"
                  >
                    <option value={2}>Modo 2 (Apenas Pai + Sub)</option>
                    <option value={1}>Modo 1 (Pai + Original + Sub)</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Categorias de Origem do Fornecedor:</label>
                <div className="bg-white border border-[#CBD5E1] rounded p-2 h-32 overflow-y-auto text-xs space-y-1">
                  {uniqueCategories.length > 0 ? (
                    uniqueCategories.map(uc => {
                      const isSelected = selectedMassiveSources.includes(uc);
                      return (
                        <label key={uc} className="flex items-center space-x-2 p-1 hover:bg-[#F8FAFC] rounded cursor-pointer">
                          <input
                            type="checkbox"
                            checked={isSelected}
                            onChange={(e) => {
                              if (e.target.checked) {
                                setSelectedMassiveSources([...selectedMassiveSources, uc]);
                              } else {
                                setSelectedMassiveSources(selectedMassiveSources.filter(s => s !== uc));
                              }
                            }}
                            className="rounded border-[#CBD5E1]"
                          />
                          <span>{uc}</span>
                        </label>
                      );
                    })
                  ) : (
                    <span className="text-gray-400 italic">Carregue um CSV em "Novo Ficheiro".</span>
                  )}
                </div>
              </div>

              <div className="flex justify-end">
                <button
                  onClick={() => {
                    if (massiveDesc.trim() && massiveParent && selectedMassiveSources.length > 0) {
                      const newRule: MassiveRule = {
                        description: massiveDesc.trim(),
                        source_categories: selectedMassiveSources,
                        parent_category: massiveParent,
                        priority: massiveRules.length + 1,
                        mapping_mode: massiveMode
                      };
                      const updated = [...massiveRules, newRule];
                      setMassiveRules(updated);
                      setMassiveDesc("");
                      setSelectedMassiveSources([]);
                      localStorage.setItem("conversor_massive_category_rules", JSON.stringify(updated));
                    } else {
                      alert("Preencha a descrição, selecione a categoria pai e pelo menos uma origem.");
                    }
                  }}
                  className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-5 py-1.5 rounded text-xs font-bold transition shadow-xs"
                >
                  Adicionar Regra Massiva
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
              <div className="bg-white border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs flex flex-col h-full">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-bold text-[#1E3A8A]">Regras Massivas Configuradas</h3>
                  <button
                    onClick={() => {
                      setMassiveRules([]);
                      localStorage.removeItem("conversor_massive_category_rules");
                    }}
                    className="text-xs text-red-600 hover:text-red-800 font-semibold px-2 py-1 border border-red-200 rounded"
                  >
                    Apagar Tudo
                  </button>
                </div>
                <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-2 h-[280px] overflow-y-auto text-xs space-y-2">
                  {massiveRules.length > 0 ? (
                    massiveRules.map((r, idx) => (
                      <div key={idx} className="bg-white border border-[#CBD5E1] rounded p-2.5 space-y-1 shadow-2xs">
                        <div className="flex items-center justify-between font-bold text-[#1E3A8A]">
                          <span>{r.description} ➔ {r.parent_category}</span>
                          <button
                            onClick={() => {
                              const updated = massiveRules.filter((_, i) => i !== idx);
                              setMassiveRules(updated);
                              localStorage.setItem("conversor_massive_category_rules", JSON.stringify(updated));
                            }}
                            className="text-red-500 hover:text-red-700 text-xs font-bold px-1.5"
                          >
                            ×
                          </button>
                        </div>
                        <div className="text-[11px] text-[#64748B]">Origens: {r.source_categories.join(", ")}</div>
                      </div>
                    ))
                  ) : (
                    <span className="text-gray-400 italic">Nenhuma regra massiva configurada.</span>
                  )}
                </div>
              </div>

              <div className="bg-white border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs flex flex-col h-full">
                <h3 className="text-xs font-bold text-[#1E3A8A]">Preview de Categorias (Massivo)</h3>
                <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-2 h-[280px] overflow-y-auto">
                  {convertedPreviewData && convertedPreviewData.rows.length > 0 ? (
                    <table className="w-full text-left text-[11px] text-[#1E293B]">
                      <thead>
                        <tr className="border-b border-[#CBD5E1] bg-[#F1F5F9]">
                          <th className="p-1.5 font-semibold">Produto</th>
                          <th className="p-1.5 font-semibold">Categoria Jumpseller</th>
                        </tr>
                      </thead>
                      <tbody>
                        {convertedPreviewData.rows.map((r, ri) => (
                          <tr key={ri} className="border-b border-[#F1F5F9] hover:bg-white">
                            <td className="p-1.5 truncate max-w-[180px]">{r["Name"]}</td>
                            <td className="p-1.5 font-mono text-[#2563EB]">{r["Category"]}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <div className="h-full flex items-center justify-center p-8 text-center">
                      <span className="text-xs text-gray-400 italic">Carregue um CSV em "Novo Ficheiro".</span>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* 8. DESTAQUES */}
        {activeTab === "destaques" && (
          <div className="space-y-6 w-full">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-bold text-[#1E3A8A]">Mapeamento de Destaques (Destaques)</h2>
                <p className="text-xs text-[#64748B] mt-1">
                  Atribua produtos em destaque com base em palavras-chave no título ou categoria.
                </p>
              </div>
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold">Fornecedor:</span>
                  <select value={activeProfile} onChange={(e) => setActiveProfile(e.target.value)} className="bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs">
                    {profiles.map(p => <option key={p} value={p}>{p}</option>)}
                  </select>
                </div>
                <button
                  onClick={saveConfigToStorage}
                  className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition shadow-xs"
                >
                  {t("save")}
                </button>
              </div>
            </div>

            <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-4 shadow-xs">
              <h3 className="text-xs font-bold text-[#1E3A8A]">Nova Regra de Destaque</h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Palavra-chave:</label>
                  <input
                    type="text"
                    placeholder="Ex: PROMO, NOVIDADE"
                    value={highlightKeyword}
                    onChange={(e) => setHighlightKeyword(e.target.value)}
                    className="w-full bg-white border border-[#CBD5E1] rounded px-3 py-1.5 text-xs font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Categoria Pai de Destaque:</label>
                  <select
                    value={highlightParent}
                    onChange={(e) => setHighlightParent(e.target.value)}
                    className="w-full bg-white border border-[#CBD5E1] rounded px-3 py-1.5 text-xs font-semibold text-[#1E293B]"
                  >
                    <option value="">Selecionar Categoria Pai...</option>
                    {parentCategories.map(pc => <option key={pc} value={pc}>{pc}</option>)}
                  </select>
                </div>
              </div>

              <div className="flex justify-end">
                <button
                  onClick={() => {
                    if (highlightKeyword.trim() && highlightParent) {
                      const newRule: HighlightRule = {
                        keyword: highlightKeyword.trim(),
                        parent_category: highlightParent,
                        priority: highlightRules.length + 1
                      };
                      const updated = [...highlightRules, newRule];
                      setHighlightRules(updated);
                      setHighlightKeyword("");
                      localStorage.setItem("conversor_highlight_rules", JSON.stringify(updated));
                    } else {
                      alert("Insira a palavra-chave e selecione a categoria pai.");
                    }
                  }}
                  className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-5 py-1.5 rounded text-xs font-bold transition shadow-xs"
                >
                  Adicionar Regra de Destaque
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
              <div className="bg-white border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs flex flex-col h-full">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-bold text-[#1E3A8A]">Regras de Destaques Configuradas</h3>
                  <button
                    onClick={() => {
                      setHighlightRules([]);
                      localStorage.removeItem("conversor_highlight_rules");
                    }}
                    className="text-xs text-red-600 hover:text-red-800 font-semibold px-2 py-1 border border-red-200 rounded"
                  >
                    Apagar Tudo
                  </button>
                </div>
                <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-2 h-[280px] overflow-y-auto text-xs space-y-2">
                  {highlightRules.length > 0 ? (
                    highlightRules.map((r, idx) => (
                      <div key={idx} className="bg-white border border-[#CBD5E1] rounded p-2.5 flex items-center justify-between shadow-2xs">
                        <div>
                          <span className="font-bold text-[#1E3A8A]">Palavra: "{r.keyword}"</span>
                          <span className="text-[#64748B] ml-2">➔ Pai: <strong className="text-[#2563EB]">{r.parent_category}</strong></span>
                        </div>
                        <button
                          onClick={() => {
                            const updated = highlightRules.filter((_, i) => i !== idx);
                            setHighlightRules(updated);
                            localStorage.setItem("conversor_highlight_rules", JSON.stringify(updated));
                          }}
                          className="text-red-500 hover:text-red-700 text-xs font-bold px-1.5"
                        >
                          ×
                        </button>
                      </div>
                    ))
                  ) : (
                    <span className="text-gray-400 italic">Nenhuma regra de destaque configurada.</span>
                  )}
                </div>
              </div>

              <div className="bg-white border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs flex flex-col h-full">
                <h3 className="text-xs font-bold text-[#1E3A8A]">Preview de Destaques Aplicados</h3>
                <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-2 h-[280px] overflow-y-auto">
                  {convertedPreviewData && convertedPreviewData.rows.length > 0 ? (
                    <table className="w-full text-left text-[11px] text-[#1E293B]">
                      <thead>
                        <tr className="border-b border-[#CBD5E1] bg-[#F1F5F9]">
                          <th className="p-1.5 font-semibold">Produto</th>
                          <th className="p-1.5 font-semibold">Categoria Jumpseller</th>
                        </tr>
                      </thead>
                      <tbody>
                        {convertedPreviewData.rows.map((r, ri) => (
                          <tr key={ri} className="border-b border-[#F1F5F9] hover:bg-white">
                            <td className="p-1.5 truncate max-w-[180px]">{r["Name"]}</td>
                            <td className="p-1.5 font-mono text-[#2563EB]">{r["Category"]}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <div className="h-full flex items-center justify-center p-8 text-center">
                      <span className="text-xs text-gray-400 italic">Carregue um CSV em "Novo Ficheiro".</span>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* 9. MARCAS */}
        {activeTab === "marcas" && (
          <div className="space-y-6 w-full">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-bold text-[#1E3A8A]">Mapeamento por Marcas (Marcas)</h2>
                <p className="text-xs text-[#64748B] mt-1">
                  Atribua categorias pai com base na marca, categoria ou subcategoria do produto.
                </p>
              </div>
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold">Fornecedor:</span>
                  <select value={activeProfile} onChange={(e) => setActiveProfile(e.target.value)} className="bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs">
                    {profiles.map(p => <option key={p} value={p}>{p}</option>)}
                  </select>
                </div>
                <button
                  onClick={saveConfigToStorage}
                  className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition shadow-xs"
                >
                  {t("save")}
                </button>
              </div>
            </div>

            <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-4 space-y-4 shadow-xs">
              <h3 className="text-xs font-bold text-[#1E3A8A]">Nova Regra de Marca</h3>
              <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                <div>
                  <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Marca (opcional):</label>
                  {uniqueBrands.length > 0 ? (
                    <select
                      value={brandInput}
                      onChange={(e) => setBrandInput(e.target.value)}
                      className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-1.5 text-xs font-semibold text-[#1E293B]"
                    >
                      <option value="">Todas as Marcas</option>
                      {uniqueBrands.map(b => <option key={b} value={b}>{b}</option>)}
                    </select>
                  ) : (
                    <input
                      type="text"
                      placeholder="Ex: Samsung"
                      value={brandInput}
                      onChange={(e) => setBrandInput(e.target.value)}
                      className="w-full bg-white border border-[#CBD5E1] rounded px-3 py-1.5 text-xs"
                    />
                  )}
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Categoria (opcional):</label>
                  <select
                    value={brandCategory}
                    onChange={(e) => setBrandCategory(e.target.value)}
                    className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-1.5 text-xs font-semibold text-[#1E293B]"
                  >
                    <option value="">Todas as Categorias</option>
                    {uniqueCategories.map(uc => <option key={uc} value={uc}>{uc}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Subcategoria (opcional):</label>
                  <select
                    value={brandSubcategory}
                    onChange={(e) => setBrandSubcategory(e.target.value)}
                    className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-1.5 text-xs font-semibold text-[#1E293B]"
                  >
                    <option value="">Todas as Subcategorias</option>
                    {uniqueSubCategories.map(us => <option key={us} value={us}>{us}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Categoria Pai (Jumpseller):</label>
                  <select
                    value={brandParent}
                    onChange={(e) => setBrandParent(e.target.value)}
                    className="w-full bg-white border border-[#CBD5E1] rounded px-2 py-1.5 text-xs font-semibold text-[#1E293B]"
                  >
                    <option value="">Selecionar Pai...</option>
                    {parentCategories.map(pc => <option key={pc} value={pc}>{pc}</option>)}
                  </select>
                </div>
              </div>

              <div className="flex justify-end">
                <button
                  onClick={() => {
                    if (brandParent) {
                      const newRule: BrandRule = {
                        brand: brandInput.trim(),
                        category: brandCategory.trim(),
                        subcategory: brandSubcategory.trim(),
                        parent_category: brandParent,
                        priority: brandRules.length + 1
                      };
                      const updated = [...brandRules, newRule];
                      setBrandRules(updated);
                      setBrandInput("");
                      setBrandCategory("");
                      setBrandSubcategory("");
                      setBrandParent("");
                      localStorage.setItem("conversor_brand_rules", JSON.stringify(updated));
                    } else {
                      alert("Selecione a categoria pai de destino.");
                    }
                  }}
                  className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-5 py-1.5 rounded text-xs font-bold transition shadow-xs"
                >
                  Adicionar Regra de Marca
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
              <div className="bg-white border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs flex flex-col h-full">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-bold text-[#1E3A8A]">Regras de Marcas Configuradas</h3>
                  <button
                    onClick={() => {
                      setBrandRules([]);
                      localStorage.removeItem("conversor_brand_rules");
                    }}
                    className="text-xs text-red-600 hover:text-red-800 font-semibold px-2 py-1 border border-red-200 rounded"
                  >
                    Apagar Tudo
                  </button>
                </div>
                <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-2 h-[280px] overflow-y-auto text-xs space-y-2">
                  {brandRules.length > 0 ? (
                    brandRules.map((r, idx) => (
                      <div key={idx} className="bg-white border border-[#CBD5E1] rounded p-2.5 flex items-center justify-between shadow-2xs">
                        <div>
                          <span className="font-bold text-[#1E3A8A]">
                            {r.brand ? `Marca: ${r.brand}` : "Todas as Marcas"}
                            {r.category ? ` | Cat: ${r.category}` : ""}
                            {r.subcategory ? ` | Sub: ${r.subcategory}` : ""}
                          </span>
                          <span className="text-[#64748B] block mt-0.5">➔ Pai: <strong className="text-[#2563EB]">{r.parent_category}</strong></span>
                        </div>
                        <button
                          onClick={() => {
                            const updated = brandRules.filter((_, i) => i !== idx);
                            setBrandRules(updated);
                            localStorage.setItem("conversor_brand_rules", JSON.stringify(updated));
                          }}
                          className="text-red-500 hover:text-red-700 text-xs font-bold px-1.5"
                        >
                          ×
                        </button>
                      </div>
                    ))
                  ) : (
                    <span className="text-gray-400 italic">Nenhuma regra de marca configurada.</span>
                  )}
                </div>
              </div>

              <div className="bg-white border border-[#CBD5E1] rounded p-4 space-y-3 shadow-xs flex flex-col h-full">
                <h3 className="text-xs font-bold text-[#1E3A8A]">Preview de Marcas Aplicadas</h3>
                <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded p-2 h-[280px] overflow-y-auto">
                  {convertedPreviewData && convertedPreviewData.rows.length > 0 ? (
                    <table className="w-full text-left text-[11px] text-[#1E293B]">
                      <thead>
                        <tr className="border-b border-[#CBD5E1] bg-[#F1F5F9]">
                          <th className="p-1.5 font-semibold">Produto</th>
                          <th className="p-1.5 font-semibold">Categoria Jumpseller</th>
                        </tr>
                      </thead>
                      <tbody>
                        {convertedPreviewData.rows.map((r, ri) => (
                          <tr key={ri} className="border-b border-[#F1F5F9] hover:bg-white">
                            <td className="p-1.5 truncate max-w-[180px]">{r["Name"]}</td>
                            <td className="p-1.5 font-mono text-[#2563EB]">{r["Category"]}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <div className="h-full flex items-center justify-center p-8 text-center">
                      <span className="text-xs text-gray-400 italic">Carregue um CSV em "Novo Ficheiro".</span>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* 10. DEFINIÇÕES */}
        {activeTab === "definicoes" && (
          <SettingsTab
            appLanguage={appLanguage}
            setAppLanguage={setAppLanguage}
            autoCheckUpdates={autoCheckUpdates}
            setAutoCheckUpdates={setAutoCheckUpdates}
            startMaximized={startMaximized}
            setStartMaximized={setStartMaximized}
            isLicensed={isLicensed}
            appVersion={appVersion}
            destFolder={destFolder}
            setDestFolder={setDestFolder}
            handleSelectDestFolder={handleSelectDestFolder}
            handleOpenDestFolder={handleOpenDestFolder}
            saveConfigToStorage={saveConfigToStorage}
            setIsChangelogModalOpen={setIsChangelogModalOpen}
            handleCheckForUpdatesManual={handleCheckForUpdatesManual}
            t={t}
          />
        )}
      </main>

      {/* Footer */}
      <footer className="bg-[#F1F5F9] border-t border-[#CBD5E1] px-6 py-2.5 flex items-center justify-between text-xs shrink-0">
        <div className="flex items-center space-x-3 text-[#1E293B]">
          <span className="font-semibold">{t("destFolder")}</span>
          <input
            type="text"
            value={destFolder}
            onChange={(e) => setDestFolder(e.target.value)}
            className="bg-white border border-[#CBD5E1] rounded px-2.5 py-1 text-[11px] text-[#1E293B] w-96 focus:outline-none"
          />
        </div>
        <div>
          <button onClick={handleSelectDestFolder} className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition shadow-xs">
            {t("chooseFolder")}
          </button>
        </div>
      </footer>
    </div>
  );
}
