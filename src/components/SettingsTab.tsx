import React from "react";

interface SettingsTabProps {
  appLanguage: string;
  setAppLanguage: (lang: string) => void;
  autoCheckUpdates: boolean;
  setAutoCheckUpdates: (val: boolean) => void;
  startMaximized: boolean;
  setStartMaximized: (val: boolean) => void;
  isLicensed: boolean;
  appVersion: string;
  destFolder: string;
  setDestFolder: (path: string) => void;
  handleSelectDestFolder: () => void;
  handleOpenDestFolder: () => void;
  saveConfigToStorage: () => void;
  setIsChangelogModalOpen: (val: boolean) => void;
  handleCheckForUpdatesManual: () => void;
  t: (key: string) => string;
}

export const SettingsTab: React.FC<SettingsTabProps> = ({
  appLanguage,
  setAppLanguage,
  autoCheckUpdates,
  setAutoCheckUpdates,
  startMaximized,
  setStartMaximized,
  isLicensed,
  appVersion,
  destFolder,
  setDestFolder,
  handleSelectDestFolder,
  handleOpenDestFolder,
  saveConfigToStorage,
  setIsChangelogModalOpen,
  handleCheckForUpdatesManual,
  t,
}) => {
  return (
    <div className="space-y-6 max-w-5xl pb-10">
      <div>
        <h2 className="text-sm font-bold text-[#1E3A8A]">{t("settingsTitle")}</h2>
        <p className="text-xs text-[#64748B] mt-1">{t("settingsSubtitle")}</p>
      </div>

      {/* Account Card */}
      <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded-lg p-5 space-y-4 shadow-xs">
        <div>
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#1E3A8A]">{t("account")}</h3>
          <p className="text-[11px] text-[#64748B] mt-0.5">{t("accountDesc")}</p>
        </div>
        <div className="flex items-center gap-3 pt-1">
          <button
            onClick={() => alert(isLicensed ? "Conta ativa e licenciada!" : "Por favor insira a sua chave de licença.")}
            className={`px-4 py-1.5 rounded text-xs font-bold transition flex items-center gap-1.5 ${
              isLicensed ? "bg-[#16A34A] hover:bg-[#15803D] text-white" : "bg-[#DC2626] hover:bg-[#B91C1C] text-white"
            }`}
          >
            <span>{isLicensed ? "✓" : "→]"}</span> {isLicensed ? "Connected / Licensed" : t("signInLicense")}
          </button>
          <button
            onClick={() => alert("Redirecionando para o portal de licenciamento / Stripe...")}
            className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition flex items-center gap-1.5"
          >
            <span>⚡</span> {t("upgradePro")}
          </button>
          <button
            onClick={() => alert("Abrindo diálogo de renovação de licença...")}
            className="bg-[#64748B] hover:bg-[#475569] text-white px-4 py-1.5 rounded text-xs font-bold transition"
          >
            {t("renewLicense")}
          </button>
        </div>
      </div>

      {/* Download Location Card */}
      <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded-lg p-5 space-y-3 shadow-xs">
        <div>
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#1E3A8A]">{t("downloadLocation")}</h3>
          <p className="text-[11px] text-[#64748B] mt-0.5">{t("downloadLocationDesc")}</p>
        </div>
        <div className="flex items-center gap-2 pt-1">
          <input
            type="text"
            value={destFolder}
            onChange={(e) => setDestFolder(e.target.value)}
            className="flex-1 bg-white border border-[#CBD5E1] rounded px-3 py-1.5 text-xs font-mono text-[#1E293B] focus:outline-none"
          />
          <button
            onClick={handleSelectDestFolder}
            className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-4 py-1.5 rounded text-xs font-bold transition"
          >
            {t("change")}
          </button>
          <button
            onClick={handleOpenDestFolder}
            className="bg-[#64748B] hover:bg-[#475569] text-white px-4 py-1.5 rounded text-xs font-bold transition"
          >
            {t("open")}
          </button>
        </div>
      </div>

      {/* General Settings */}
      <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded-lg p-5 space-y-5 shadow-xs">
        <h3 className="text-xs font-bold text-[#1E3A8A] uppercase tracking-wider">{t("generalPrefs")}</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-center">
          <div>
            <label className="block text-xs font-semibold text-[#1E293B] mb-2">{t("interfaceLanguage")}</label>
            <select
              value={appLanguage}
              onChange={(e) => setAppLanguage(e.target.value)}
              className="w-full bg-white border border-[#CBD5E1] rounded px-3 py-1.5 text-xs font-semibold text-[#1E293B]"
            >
              <option value="pt-PT">Português (Portugal) — pt-PT</option>
              <option value="pt-BR">Português (Brasil) — pt-BR</option>
              <option value="en">English — en</option>
            </select>
          </div>
        </div>

        <div className="space-y-3 pt-2 border-t border-[#CBD5E1]">
          <label className="flex items-center space-x-3 text-xs font-semibold cursor-pointer">
            <input
              type="checkbox"
              checked={autoCheckUpdates}
              onChange={(e) => setAutoCheckUpdates(e.target.checked)}
              className="rounded border-[#CBD5E1] w-4 h-4 text-[#2563EB]"
            />
            <span>{t("autoUpdate")}</span>
          </label>
          <label className="flex items-center space-x-3 text-xs font-semibold cursor-pointer">
            <input
              type="checkbox"
              checked={startMaximized}
              onChange={(e) => setStartMaximized(e.target.checked)}
              className="rounded border-[#CBD5E1] w-4 h-4 text-[#2563EB]"
            />
            <span>{t("startMaximized")}</span>
          </label>
        </div>
      </div>

      {/* About Card */}
      <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded-lg p-5 space-y-4 shadow-xs">
        <div>
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#1E3A8A]">{t("about")}</h3>
          <p className="text-sm font-bold text-[#1E293B] mt-1">Conversor Jumpseller {appVersion}</p>
          <p className="text-[11px] text-[#64748B]">Powered by UploadHaven & Jumpseller Engine</p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-2 border-t border-[#CBD5E1] text-xs">
          <div>
            <h4 className="font-bold text-[#1E3A8A]">{t("developer")}</h4>
            <p className="font-semibold text-[#1E293B] mt-0.5">Alexsander Fernandes</p>
            <p className="text-[#2563EB] hover:underline cursor-pointer">afgouveia90@gmail.com</p>
            <p className="text-[#64748B]">WhatsApp: +351 923 337 992</p>
          </div>
          <div>
            <h4 className="font-bold text-[#1E3A8A]">{t("authorizedReseller")}</h4>
            <p className="font-semibold text-[#1E293B] mt-0.5">Miguel Meireles</p>
            <p className="text-[#2563EB] hover:underline cursor-pointer">inforgreen.recondicionados@gmail.com</p>
            <p className="text-[#64748B]">WhatsApp: +351 914 321 860</p>
          </div>
          <div>
            <h4 className="font-bold text-[#1E3A8A]">{t("contact")}</h4>
            <p className="text-[#1E293B] mt-0.5"><strong>{t("supportEmail")}</strong> afgouveia90@gmail.com</p>
            <p className="text-[#1E293B]"><strong>{t("salesEmail")}</strong> inforgreen.recondicionados@gmail.com</p>
          </div>
        </div>

        <div className="pt-3 border-t border-[#CBD5E1] flex items-center justify-between">
          <div className="flex items-center gap-4">
            <button
              onClick={() => setIsChangelogModalOpen(true)}
              className="text-[#2563EB] hover:text-[#1D4ED8] text-xs font-bold flex items-center gap-1 transition"
            >
              {t("viewChangelog")}
            </button>
            <button
              onClick={handleCheckForUpdatesManual}
              className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-3 py-1 rounded text-xs font-bold transition shadow-xs"
            >
              {t("checkUpdates")}
            </button>
          </div>
          <span className="text-[10px] text-[#64748B]">Build 2026-12-01</span>
        </div>
      </div>

      <div className="flex justify-end pt-2">
        <button
          onClick={saveConfigToStorage}
          className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white px-6 py-2 rounded text-xs font-bold transition shadow-xs"
        >
          {t("save")}
        </button>
      </div>
    </div>
  );
};
