import React from "react";
import { MAPPING_FIELDS } from "../i18n";

interface MappingModalProps {
  isOpen: boolean;
  onClose: () => void;
  activeProfile: string;
  currentMapping: Record<string, string>;
  onUpdateMapping: (key: string, val: string) => void;
  onAutoDetect: () => void;
  onRestoreDefault: () => void;
  onSave: () => void;
  t: (key: string) => string;
}

export const MappingModal: React.FC<MappingModalProps> = ({
  isOpen,
  onClose,
  activeProfile,
  currentMapping,
  onUpdateMapping,
  onAutoDetect,
  onRestoreDefault,
  onSave,
  t,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-2xl flex flex-col max-h-[90vh]">
        <div className="bg-[#1E3A8A] text-white px-6 py-3 flex items-center justify-between rounded-t-lg">
          <h3 className="text-sm font-bold">Mapear Campos — {activeProfile}</h3>
          <button onClick={onClose} className="text-white hover:text-gray-200 font-bold text-base">×</button>
        </div>
        <div className="p-6 overflow-y-auto space-y-4 flex-1 text-xs">
          <p className="text-[#64748B]">
            Associe as colunas do seu CSV aos campos esperados.<br />
            Os campos foram preenchidos automaticamente com base no ficheiro selecionado.<br />
            Deixe em branco para usar o nome esperado tal como está. Digite '-' para ignorar um campo.
          </p>
          <div className="flex justify-end">
            <button
              onClick={onAutoDetect}
              className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-3 py-1 rounded text-xs font-bold transition"
            >
              {t("autoDetect")}
            </button>
          </div>
          <div className="border border-[#CBD5E1] rounded divide-y divide-[#CBD5E1] bg-[#F8FAFC]">
            {MAPPING_FIELDS.map(f => (
              <div key={f.key} className="flex items-center justify-between p-2.5">
                <span className="font-semibold w-72">{f.label}</span>
                <span className="text-[#64748B] font-mono">&lt;-</span>
                <input
                  type="text"
                  value={currentMapping[f.key] || ""}
                  onChange={(e) => onUpdateMapping(f.key, e.target.value)}
                  className="bg-white border border-[#CBD5E1] rounded px-3 py-1 text-xs w-64 font-mono"
                />
              </div>
            ))}
          </div>
        </div>
        <div className="bg-[#F1F5F9] border-t border-[#CBD5E1] px-6 py-3 flex items-center justify-end gap-3 rounded-b-lg">
          <button
            onClick={onRestoreDefault}
            className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition"
          >
            {t("restoreDefault")}
          </button>
          <button
            onClick={onClose}
            className="bg-[#64748B] hover:bg-[#475569] text-white px-4 py-1.5 rounded text-xs font-bold transition"
          >
            {t("cancel")}
          </button>
          <button
            onClick={onSave}
            className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-6 py-1.5 rounded text-xs font-bold transition"
          >
            {t("save")}
          </button>
        </div>
      </div>
    </div>
  );
};

interface ChangelogModalProps {
  isOpen: boolean;
  onClose: () => void;
  t: (key: string) => string;
}

export const ChangelogModal: React.FC<ChangelogModalProps> = ({ isOpen, onClose, t }) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4">
      <div className="bg-[#121419] text-[#E2E8F0] border border-[#2A2E39] rounded-xl shadow-2xl w-full max-w-xl flex flex-col max-h-[85vh] overflow-hidden">
        <div className="px-6 py-4 flex items-center justify-between border-b border-[#2A2E39]">
          <h3 className="text-base font-bold text-white">{t("changelogTitle")}</h3>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-white font-bold text-lg w-8 h-8 flex items-center justify-center rounded-lg hover:bg-[#1E222B] transition"
          >
            ✕
          </button>
        </div>
        <div className="p-6 overflow-y-auto space-y-6 flex-1 text-xs">
          <div className="space-y-2 border-b border-[#2A2E39] pb-5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="text-red-500 font-bold text-sm">v0.6.18</span>
                <span className="bg-[#166534] text-[#22C55E] text-[10px] font-bold px-2 py-0.5 rounded-full uppercase tracking-wider">{t("latest")}</span>
              </div>
              <span className="text-gray-400 text-[11px]">2026-12-01</span>
            </div>
            <ul className="list-disc pl-5 space-y-1.5 text-gray-300">
              <li>Migração completa e de alta performance da aplicação para Rust nativo e Tauri v2 com interface React 19.</li>
              <li>Suporte a múltiplos perfis de fornecedores com armazenamento em storage local persistente.</li>
              <li>Mapeamento de categorias e prefixo SKU dinâmicos por fornecedor.</li>
            </ul>
          </div>
        </div>
        <div className="p-4 bg-[#181B22] border-t border-[#2A2E39] flex justify-center">
          <button
            onClick={() => alert("Não há atualizações anteriores no momento.")}
            className="w-full bg-[#1E222B] hover:bg-[#2A2E39] text-gray-200 py-2.5 rounded-lg text-xs font-semibold transition border border-[#2A2E39]"
          >
            {t("showOlder")}
          </button>
        </div>
      </div>
    </div>
  );
};
