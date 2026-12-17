// Safe to import from server and client code.
// Settings blob -> the links that may be shown ("" = hidden).
export function appLinksFrom(settings) {
  const pick = (store) => {
    const url = String(store?.url || "").trim();
    return store?.enabled !== false && /^https?:\/\//i.test(url) ? url : "";
  };
  return { ios: pick(settings?.appLinks?.ios), android: pick(settings?.appLinks?.android) };
}
