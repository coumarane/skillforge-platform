const SAFE_PROTOCOLS = new Set(["http:", "https:", "mailto:"]);

export function safeMarkdownUrl(url: string): string {
  const value = url.trim();
  if (!value) return "";
  if (value.startsWith("#") || value.startsWith("/") || value.startsWith("./") || value.startsWith("../")) {
    return value;
  }
  try {
    const parsed = new URL(value, "https://skillforge.invalid");
    if (SAFE_PROTOCOLS.has(parsed.protocol)) return value;
  } catch {
    return "";
  }
  return "";
}
