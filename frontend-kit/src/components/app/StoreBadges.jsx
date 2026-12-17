"use client";

import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { appLinksFrom } from "@/lib/appLinks";
import { apiRequest } from "@/lib/api";
import qrcode from "qrcode-generator";

/* App download links, set once in Site tools -> Site settings -> "App download links" and shown everywhere
   the app is offered: the app pages, every download button, and the footer (with QR codes).
   A store is shown only when it is switched on AND has a link, so a single-platform launch just works. */

const AppLinksContext = createContext({ ios: "", android: "" });

const CACHE_KEY = "cms-app-links";
const CACHE_MS = 2 * 60 * 1000;

/* The server passes the links it knew when the page was built or last refreshed. Pages are cached, so a link
   saved a moment ago can be missing from them: the browser asks for the current links (cached for two minutes)
   and swaps them in, so a saved link shows up without waiting for the page cache. */
export function AppLinksProvider({ value, children }) {
  const [links, setLinks] = useState(value);
  useEffect(() => {
    let live = true;
    try {
      const cached = JSON.parse(sessionStorage.getItem(CACHE_KEY) || "null");
      if (cached && Date.now() - cached.at < CACHE_MS) {
        setLinks(cached.links);
        return undefined;
      }
    } catch { /* storage blocked: just ask */ }
    apiRequest("settings/site/")
      .then((settings) => {
        const fresh = appLinksFrom(settings);
        if (!live) return;
        setLinks(fresh);
        try { sessionStorage.setItem(CACHE_KEY, JSON.stringify({ at: Date.now(), links: fresh })); } catch { /* ignore */ }
      })
      .catch(() => {}); // keep what the server rendered
    return () => { live = false; };
  }, []);
  return <AppLinksContext.Provider value={links}>{children}</AppLinksContext.Provider>;
}

export function useAppLinks() {
  const { ios, android } = useContext(AppLinksContext);
  return { ios, android, any: Boolean(ios || android), stores: [ios && { platform: "apple", url: ios, name: "App Store" }, android && { platform: "google", url: android, name: "Google Play" }].filter(Boolean) };
}

function StoreIcon({ platform }) {
  if (platform === "apple") {
    return (
      <svg
        aria-hidden="true"
        viewBox="0 0 24 24"
        fill="currentColor"
        className="h-7 w-7 shrink-0"
      >
        <path
          d="M17.05 12.54c-.03-3.13 2.55-4.65 2.67-4.73-1.45-2.12-3.69-2.41-4.49-2.43-1.91-.2-3.76 1.14-4.73 1.14-.99 0-2.47-1.12-4.09-1.09C4.34 5.47 2.43 6.67 1.36 8.56c-2.15 3.72-.55 9.23 1.54 12.25 1.04 1.48 2.27 3.14 3.88 3.08 1.56-.06 2.15-1.01 4.03-1.01s2.41 1.01 4.06.98c1.68-.03 2.74-1.51 3.77-3a12.3 12.3 0 0 0 1.7-3.48c-3.76-1.45-3.8-5.23-3.85-5.34ZM14.31 3.53A6.7 6.7 0 0 0 15.85 0a6.8 6.8 0 0 0-4.4 2.1 6.4 6.4 0 0 0-1.57 3.48c1.66.13 3.35-.85 4.43-2.05Z"
          transform="translate(1.7 1.1) scale(.86)"
        />
      </svg>
    );
  }

  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 36 40"
      className="h-7 w-7 shrink-0"
    >
      <path fill="#31C77A" d="M2 2v36l18-18Z" />
      <path fill="#4299F4" d="M2 2 24.6 15.4 20 20Z" />
      <path fill="#FBC544" d="m20 20 4.6 4.6L2 38Z" />
      <path fill="#F34D5B" d="m24.6 15.4 9.4 5.2-9.4 4L20 20Z" />
    </svg>
  );
}

// ======================================================
// STORE BADGE
// ======================================================

export function StoreBadge({ platform, href, compact = false }) {
  const isApple = platform === "apple";

  const label = isApple
    ? "Download on the App Store"
    : "Get it on Google Play";

  const content = (
    <>
      <StoreIcon platform={platform} />

      <span className="flex flex-col items-start leading-none">
        <span className="mb-1 text-[11px] font-medium text-white">
          {isApple ? "Download on the" : "GET IT ON"}
        </span>

        <span className="text-[17px] font-semibold text-white sm:text-[19px]">
          {isApple ? "App Store" : "Google Play"}
        </span>
      </span>
    </>
  );

  const baseClass =
    compact
      ? "inline-flex h-12 min-w-[170px] shrink-0 items-center justify-center gap-2.5 whitespace-nowrap rounded-xl border border-gold bg-[#020911]/90 px-4"
      : "inline-flex h-14 w-full shrink-0 items-center justify-center gap-3 whitespace-nowrap rounded-xl border border-gold bg-[#020911]/90 px-5 sm:w-auto sm:min-w-[200px]";

  if (href) {
    return (
      <a
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        aria-label={label}
        className={`${baseClass} transition hover:border-gold-light hover:bg-navy-light focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-gold-light`}
      >
        {content}
      </a>
    );
  }

  return (
    <button
      type="button"
      disabled
      aria-label={`${label} - link not available yet`}
      title={`${label} - awaiting verified store URL`}
      className={`${baseClass} cursor-not-allowed`}
    >
      {content}
    </button>
  );
}

/** The store buttons for whichever stores are available. Renders nothing when none is set up. */
export function StoreBadges({ className = "", compact = false }) {
  const { stores } = useAppLinks();
  if (!stores.length) return null;
  return (
    <div className={`flex flex-wrap gap-3 ${className}`}>
      {stores.map((store) => <StoreBadge key={store.platform} platform={store.platform} href={store.url} compact={compact} />)}
    </div>
  );
}

function Qr({ url }) {
  const path = useMemo(() => {
    const qr = qrcode(0, "M");
    qr.addData(url);
    qr.make();
    const n = qr.getModuleCount();
    let d = "";
    for (let y = 0; y < n; y += 1) for (let x = 0; x < n; x += 1) if (qr.isDark(y, x)) d += `M${x} ${y}h1v1h-1z`;
    return { d, n };
  }, [url]);
  return (
    <svg viewBox={`-2 -2 ${path.n + 4} ${path.n + 4}`} className="h-28 w-28 rounded-lg bg-white" shapeRendering="crispEdges" role="img" aria-hidden="true">
      <path d={path.d} fill="#00102E" />
    </svg>
  );
}

/** Scan-to-download QR codes with a link under each, for the footer. Renders nothing without links. */
export function StoreQrCodes({ className = "", heading = "Get the app" }) {
  const { stores } = useAppLinks();
  if (!stores.length) return null;
  return (
    <div className={className}>
      <p className="text-xs font-bold uppercase tracking-[0.2em] text-gold-light">{heading}</p>
      <div className="mt-3 flex flex-wrap gap-5">
        {stores.map((store) => (
          <div key={store.platform} className="flex w-[7.5rem] flex-col items-center gap-2 text-center">
            <a href={store.url} target="_blank" rel="noopener noreferrer" aria-label={`${store.name}: scan or tap to download`}><Qr url={store.url} /></a>
            <a href={store.url} target="_blank" rel="noopener noreferrer" className="text-xs font-semibold text-text-muted hover:text-white">{store.name}</a>
          </div>
        ))}
      </div>
    </div>
  );
}

/** Wraps a "Download the App" button: once store links exist it shows the store buttons instead. */
export function withStoreLinks(Component) {
  function WithStoreLinks(props) {
    const { any } = useAppLinks();
    return any ? <StoreBadges compact /> : <Component {...props} />;
  }
  WithStoreLinks.displayName = `WithStoreLinks(${Component.displayName || Component.name})`;
  return WithStoreLinks;
}

/** Shows the store buttons when store links exist, otherwise what is inside (the "Download the App" link). */
export function StoreOr({ children }) {
  const { any } = useAppLinks();
  return any ? <StoreBadges compact /> : children;
}
