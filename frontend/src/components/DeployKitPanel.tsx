import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Eye,
  Loader2,
  Package,
  RefreshCw,
  Trash2,
} from "lucide-react";
import { api } from "../api";
import type {
  AgentArchitecture,
  HarnessType,
  InstalledKitSummary,
  KitCompilationResult,
  KitDeployResponse,
  KitDeployTarget,
  KitHarnessType,
  KitTelemetryMode,
} from "../types";

interface DeployKitPanelProps {
  blueprint: AgentArchitecture;
  previewHarness: HarnessType;
  skipGlobalMcpDuplicates: boolean;
  onFlushPendingSave?: () => Promise<AgentArchitecture | null>;
  onStatus?: (type: "ok" | "err", text: string) => void;
}

const KIT_HARNESS_OPTIONS: { value: KitHarnessType; label: string }[] = [
  { value: "antigravity", label: "Antigravity (global plugin / package)" },
  { value: "opencode", label: "OpenCode v1 (global merge / package)" },
  { value: "opencode_v2", label: "OpenCode v2 (global merge / package)" },
];

export function DeployKitPanel({
  blueprint,
  previewHarness,
  skipGlobalMcpDuplicates,
  onFlushPendingSave,
  onStatus,
}: DeployKitPanelProps) {
  const defaultHarness: KitHarnessType =
    previewHarness === "claude_code" ? "antigravity" : previewHarness;
  const [kitHarness, setKitHarness] = useState<KitHarnessType>(defaultHarness);
  const [deployTarget, setDeployTarget] = useState<KitDeployTarget>("global");
  const [telemetryMode, setTelemetryMode] = useState<KitTelemetryMode>("local_telemetry");
  const [kitId, setKitId] = useState<string>(blueprint.metadata.id);
  const [outputDir, setOutputDir] = useState<string>("");
  const [startDisabled, setStartDisabled] = useState<boolean>(false);
  const [preserveMemory, setPreserveMemory] = useState<boolean>(true);
  const [setDefaultAgent, setSetDefaultAgent] = useState<boolean>(false);
  const [busy, setBusy] = useState<boolean>(false);
  const [preview, setPreview] = useState<KitCompilationResult | null>(null);
  const [receipt, setReceipt] = useState<KitDeployResponse | null>(null);
  const [installedKits, setInstalledKits] = useState<InstalledKitSummary[]>([]);
  const [loadingInstalled, setLoadingInstalled] = useState<boolean>(false);
  const [confirmUninstallKey, setConfirmUninstallKey] = useState<string | null>(null);
  const [errorText, setErrorText] = useState<string>("");

  useEffect(() => {
    setKitId(blueprint.metadata.id);
  }, [blueprint.metadata.id]);

  useEffect(() => {
    if (previewHarness !== "claude_code") {
      setKitHarness(previewHarness);
    }
  }, [previewHarness]);

  const refreshInstalled = useCallback(async () => {
    setLoadingInstalled(true);
    setConfirmUninstallKey(null);
    try {
      const list = await api.listInstalledKits();
      setInstalledKits(list);
    } catch {
      // Non-fatal in preview/offline state
    } finally {
      setLoadingInstalled(false);
    }
  }, []);

  useEffect(() => {
    void refreshInstalled();
  }, [refreshInstalled]);

  useEffect(() => {
    if (!confirmUninstallKey) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setConfirmUninstallKey(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [confirmUninstallKey]);

  const buildPayload = (effectiveBlueprintId: string) => ({
    harness: kitHarness,
    deploy_target: deployTarget,
    telemetry_mode: telemetryMode,
    kit_id: kitId.trim() || effectiveBlueprintId,
    output_dir: deployTarget === "package_dir" ? outputDir.trim() || null : null,
    start_disabled: startDisabled,
    preserve_existing_memory: preserveMemory,
    skip_global_mcp_duplicates: skipGlobalMcpDuplicates,
    set_default_agent: setDefaultAgent,
  });

  const handlePreview = async () => {
    setBusy(true);
    setErrorText("");
    try {
      const savedBp = (await onFlushPendingSave?.()) || blueprint;
      const res = await api.previewKit(savedBp.metadata.id, buildPayload(savedBp.metadata.id));
      setPreview(res);
      onStatus?.("ok", `Previewed kit '${res.kit_id}' (${res.files.length} files).`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setErrorText(msg);
      onStatus?.("err", msg);
    } finally {
      setBusy(false);
    }
  };

  const handleDeploy = async () => {
    setBusy(true);
    setErrorText("");
    try {
      const savedBp = (await onFlushPendingSave?.()) || blueprint;
      const payload = buildPayload(savedBp.metadata.id);
      if (deployTarget === "package_zip") {
        const blob = await api.downloadKitZip(savedBp.metadata.id, payload);
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${payload.kit_id}-${kitHarness}-kit.zip`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        onStatus?.("ok", `Downloaded portable ZIP kit for '${payload.kit_id}'.`);
        return;
      }
      const res = await api.deployKit(savedBp.metadata.id, payload);
      setReceipt(res);
      onStatus?.(
        "ok",
        `Deployed kit '${res.kit_id}' (${res.harness}, ${res.deploy_target}, ${res.files_written.length} files).`
      );
      if (deployTarget === "global") {
        await refreshInstalled();
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setErrorText(msg);
      onStatus?.("err", msg);
    } finally {
      setBusy(false);
    }
  };

  const handleUninstall = async (kit: InstalledKitSummary) => {
    setBusy(true);
    setErrorText("");
    try {
      await api.uninstallInstalledKit(kit.harness, kit.kit_id);
      setConfirmUninstallKey(null);
      onStatus?.("ok", `Uninstalled kit '${kit.kit_id}' (${kit.harness}).`);
      await refreshInstalled();
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setErrorText(msg);
      onStatus?.("err", msg);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex-1 flex flex-col min-h-0 p-3 overflow-y-auto space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-200">
          <Package className="w-3.5 h-3.5 text-amber-400" />
          <span>Deploy Standalone Kit</span>
        </div>
        <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-950/60 text-amber-200 border border-amber-700/50">
          {telemetryMode}
        </span>
      </div>

      {previewHarness === "claude_code" && (
        <div className="p-2 rounded-lg bg-amber-950/40 border border-amber-700/50 text-[10px] text-amber-200 flex items-start gap-1.5">
          <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
          <span>
            Standalone kits target Antigravity and OpenCode (v1/v2). Claude Code uses workspace
            Deploy &amp; Evaluate instead.
          </span>
        </div>
      )}

      <div className="space-y-2">
        <div>
          <label className="block text-[10px] text-slate-400 mb-0.5" htmlFor="kit-harness-select">
            Target Harness
          </label>
          <select
            id="kit-harness-select"
            value={kitHarness}
            onChange={(e) => setKitHarness(e.target.value as KitHarnessType)}
            className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs text-slate-100"
          >
            {KIT_HARNESS_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="block text-[10px] text-slate-400 mb-0.5" htmlFor="kit-target-select">
              Deploy Target
            </label>
            <select
              id="kit-target-select"
              value={deployTarget}
              onChange={(e) => setDeployTarget(e.target.value as KitDeployTarget)}
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-1.5 text-xs text-slate-100"
            >
              <option value="global">Global Install</option>
              <option value="package_dir">Package Folder</option>
              <option value="package_zip">Download ZIP</option>
            </select>
          </div>
          <div>
            <label className="block text-[10px] text-slate-400 mb-0.5" htmlFor="kit-telemetry-select">
              Telemetry Mode
            </label>
            <select
              id="kit-telemetry-select"
              value={telemetryMode}
              onChange={(e) => setTelemetryMode(e.target.value as KitTelemetryMode)}
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-1.5 text-xs text-slate-100"
            >
              <option value="local_telemetry">local_telemetry (default)</option>
              <option value="none">none (zero hooks)</option>
              <option value="full_harness_eval">full_harness_eval</option>
            </select>
          </div>
        </div>

        <div>
          <label className="block text-[10px] text-slate-400 mb-0.5" htmlFor="kit-id-input">
            Kit ID (slug)
          </label>
          <input
            id="kit-id-input"
            value={kitId}
            onChange={(e) => setKitId(e.target.value)}
            className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs font-mono text-slate-100"
            placeholder={blueprint.metadata.id}
          />
        </div>

        {deployTarget === "package_dir" && (
          <div>
            <label className="block text-[10px] text-slate-400 mb-0.5" htmlFor="kit-output-dir">
              Package Output Folder
            </label>
            <input
              id="kit-output-dir"
              value={outputDir}
              onChange={(e) => setOutputDir(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs font-mono text-slate-100"
              placeholder="e.g. D:\\Kits\\my-kit"
            />
          </div>
        )}

        <div className="space-y-1 pt-0.5">
          <label className="flex items-center gap-2 text-[11px] text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={preserveMemory}
              onChange={(e) => setPreserveMemory(e.target.checked)}
              className="rounded border-slate-700 bg-slate-900 text-amber-500 focus:ring-amber-500"
            />
            <span>Preserve existing persistent memory files on reinstall</span>
          </label>
          {kitHarness === "antigravity" && (
            <label className="flex items-center gap-2 text-[11px] text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={startDisabled}
                onChange={(e) => setStartDisabled(e.target.checked)}
                className="rounded border-slate-700 bg-slate-900 text-amber-500 focus:ring-amber-500"
              />
              <span>Start Antigravity plugin disabled (&quot;disabled&quot;: true)</span>
            </label>
          )}
          {kitHarness === "opencode_v2" && deployTarget === "global" && (
            <label className="flex items-center gap-2 text-[11px] text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={setDefaultAgent}
                onChange={(e) => setSetDefaultAgent(e.target.checked)}
                className="rounded border-slate-700 bg-slate-900 text-amber-500 focus:ring-amber-500"
              />
              <span>Set as OpenCode v2 default_agent</span>
            </label>
          )}
        </div>

        <div className="grid grid-cols-2 gap-2 pt-1">
          <button
            type="button"
            disabled={busy}
            onClick={() => void handlePreview()}
            className="flex items-center justify-center gap-1.5 py-1.5 px-2.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-semibold text-slate-100 disabled:opacity-50 cursor-pointer"
          >
            {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Eye className="w-3.5 h-3.5" />}
            <span>Preview Kit</span>
          </button>
          <button
            type="button"
            disabled={busy || (deployTarget === "package_dir" && !outputDir.trim())}
            onClick={() => void handleDeploy()}
            className="flex items-center justify-center gap-1.5 py-1.5 px-2.5 rounded-lg bg-amber-600/80 hover:bg-amber-500 border border-amber-400/50 text-xs font-semibold text-white disabled:opacity-50 cursor-pointer"
          >
            {busy ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : deployTarget === "package_zip" ? (
              <Download className="w-3.5 h-3.5" />
            ) : (
              <Package className="w-3.5 h-3.5" />
            )}
            <span>{deployTarget === "package_zip" ? "Download ZIP" : "Deploy Kit"}</span>
          </button>
        </div>
      </div>

      {errorText && (
        <div className="p-2 rounded-lg bg-red-950/50 border border-red-700/60 text-[11px] text-red-200">
          {errorText}
        </div>
      )}

      {receipt && (
        <div className="p-2.5 rounded-lg bg-emerald-950/40 border border-emerald-700/60 space-y-1 text-[11px] text-emerald-100">
          <div className="flex items-center gap-1.5 font-semibold">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
            <span>
              Kit `{receipt.kit_id}` deployed ({receipt.harness})
            </span>
          </div>
          {receipt.install_path && (
            <div className="font-mono text-[10px] text-emerald-200/90 break-all">
              {receipt.install_path}
            </div>
          )}
          <div className="text-[10px] text-slate-300">
            Written: {receipt.files_written.length} | Preserved memory:{" "}
            {receipt.preserved_memory_files.length}
          </div>
          {receipt.warnings.length > 0 && (
            <ul className="list-disc list-inside text-[10px] text-amber-300">
              {receipt.warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {preview && (
        <div className="p-2.5 rounded-lg bg-slate-950 border border-slate-800 space-y-1 text-[10px]">
          <div className="font-semibold text-cyan-300">
            Preview: {preview.kit_id} ({preview.files.length} files, {preview.telemetry_mode})
          </div>
          <div className="max-h-36 overflow-y-auto font-mono text-slate-400 space-y-0.5">
            {preview.files.map((f) => (
              <div key={f.relative_path} className="truncate" title={f.relative_path}>
                {f.relative_path}
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="pt-2 border-t border-slate-800 space-y-2">
        <div className="flex items-center justify-between">
          <div className="text-[10px] uppercase font-bold tracking-wider text-slate-400">
            Installed Global Kits ({installedKits.length})
          </div>
          <button
            type="button"
            onClick={() => void refreshInstalled()}
            className="p-1 rounded hover:bg-slate-800 text-slate-400 hover:text-slate-200 cursor-pointer"
            title="Refresh installed kits"
            aria-label="Refresh installed kits"
          >
            <RefreshCw className={`w-3 h-3 ${loadingInstalled ? "animate-spin" : ""}`} />
          </button>
        </div>

        {installedKits.length === 0 ? (
          <div className="text-[11px] text-slate-500">No global kits installed yet.</div>
        ) : (
          <div className="space-y-1.5">
            {installedKits.map((kit) => {
              const kitKey = `${kit.harness}:${kit.kit_id}`;
              const isConfirming = confirmUninstallKey === kitKey;
              return (
                <div
                  key={kitKey}
                  className="p-2 rounded-lg bg-slate-950 border border-slate-800 flex items-start justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="text-[11px] font-semibold text-slate-100 truncate">
                      {kit.kit_id}{" "}
                      <span className="font-mono text-[9px] px-1.5 py-0.5 rounded bg-slate-800 text-cyan-300">
                        {kit.harness}
                      </span>
                    </div>
                    <div className="text-[10px] text-slate-400 truncate" title={kit.install_path}>
                      {kit.telemetry_mode} &bull; {kit.owned_files_count} files
                      {!kit.enabled ? " • disabled" : ""}
                      {kit.has_telemetry ? " • telemetry" : ""}
                    </div>
                  </div>
                  {isConfirming ? (
                    <div className="flex items-center gap-1 shrink-0">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleUninstall(kit)}
                        className="px-2 py-0.5 rounded bg-red-600 hover:bg-red-500 border border-red-400/60 text-[10px] font-semibold text-white cursor-pointer disabled:opacity-50"
                        aria-label={`Confirm uninstall ${kit.kit_id}`}
                      >
                        Confirm
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => setConfirmUninstallKey(null)}
                        className="px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-600 text-[10px] font-semibold text-slate-200 cursor-pointer disabled:opacity-50"
                        aria-label={`Cancel uninstall ${kit.kit_id}`}
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => setConfirmUninstallKey(kitKey)}
                      className="p-1 rounded bg-red-950/50 hover:bg-red-900/70 border border-red-800/60 text-red-300 shrink-0 cursor-pointer disabled:opacity-50"
                      title={`Uninstall ${kit.kit_id}`}
                      aria-label={`Uninstall ${kit.kit_id}`}
                    >
                      <Trash2 className="w-3 h-3" />
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
