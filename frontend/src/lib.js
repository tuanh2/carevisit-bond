export function canonicalJson(value) {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return "[" + value.map(canonicalJson).join(",") + "]";
  const entries = Object.entries(value).sort(([a], [b]) => a.localeCompare(b));
  return "{" + entries.map(([k, v]) => JSON.stringify(k) + ":" + canonicalJson(v)).join(",") + "}";
}
export async function sha256Hex(text) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(digest)).map((b) => b.toString(16).padStart(2, "0")).join("");
}
export function normalizeTxId(result) {
  if (typeof result === "string") return result;
  if (result && typeof result === "object") {
    for (const key of ["txId", "hash", "transactionHash", "txHash"]) {
      if (typeof result[key] === "string") return result[key];
    }
  }
  throw new Error("Wallet returned an unrecognized transaction id shape");
}
export function isHttpsUrl(text) {
  try { return new URL(text).protocol === "https:"; } catch { return false; }
}
export function formatGen(wei) {
  const value = typeof wei === "bigint" ? wei : BigInt(wei || "0");
  const whole = value / 10n ** 18n;
  const frac = (value % 10n ** 18n).toString().padStart(18, "0").slice(0, 4);
  return `${whole.toString()}.${frac} GEN`;
}
