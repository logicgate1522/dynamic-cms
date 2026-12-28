/* =========================================
   Where consent is opt-in, whatever the site's own mode: the EEA, the UK and
   Switzerland. Add a country (ISO 3166-1 alpha-2) here to treat it the same.
   - Google tags get it as a region-specific Consent Mode default (Google
     applies it by the visitor's IP).
   - The cookie banner and the non-Google tags (Meta, TikTok, LinkedIn,
     Clarity, Hotjar) can't see the IP, so they go by the browser's time zone.
========================================= */

export const DENIED_REGIONS = [
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV", "LT", "LU",
    "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE", // EU
    "IS", "LI", "NO", // rest of the EEA
    "GB", "CH",
];

// European time zones outside the EEA, the UK and Switzerland.
export const OUTSIDE = ["Europe/Istanbul", "Europe/Moscow", "Europe/Kyiv", "Europe/Kiev", "Europe/Minsk", "Europe/Belgrade",
    "Europe/Sarajevo", "Europe/Skopje", "Europe/Podgorica", "Europe/Tirane", "Europe/Chisinau", "Europe/Simferopol",
    "Europe/Volgograd", "Europe/Kaliningrad", "Europe/Samara", "Europe/Ulyanovsk", "Europe/Saratov", "Europe/Astrakhan",
    "Europe/Kirov", "Europe/Uzhgorod", "Europe/Zaporozhye"];
// The same countries' time zones that don't start with "Europe/" (islands, Cyprus, Ceuta, overseas France).
export const ELSEWHERE = ["Atlantic/Reykjavik", "Atlantic/Canary", "Atlantic/Madeira", "Atlantic/Azores", "Atlantic/Faroe",
    "Asia/Nicosia", "Asia/Famagusta", "Africa/Ceuta", "Arctic/Longyearbyen", "America/Martinique", "America/Guadeloupe",
    "America/Cayenne", "America/Marigot", "Indian/Reunion", "Indian/Mayotte"];

/** The browser's time zone ("" when it is not known). */
export function timeZone() {
    try {
        return Intl.DateTimeFormat().resolvedOptions().timeZone || "";
    } catch {
        return "";
    }
}

/* What a visitor has agreed to. The ONE place this is decided: lib/consent.js calls it, and
   <HeadTags> writes its source into the page's first script (toString), so tags in <head>
   and the rest of the site can never disagree. Keep it self-contained: arguments only, no
   imports, no helpers, nothing from this module.
     cfg   { region, fallback, version, outside, elsewhere }
     saved the parsed cms_consent cookie, or null
     gpc   Global Privacy Control is on
     zone  the browser's time zone                                                            */
export function decideConsent(cfg, saved, gpc, zone) {
    const near = (zone.indexOf("Europe/") === 0 && cfg.outside.indexOf(zone) < 0) || cfg.elsewhere.indexOf(zone) >= 0;
    const optIn = cfg.region === "uk_eu" || (cfg.region === "other" && cfg.fallback !== "granted") || near;
    if (saved && saved.v === cfg.version) {
        return { analytics: !!saved.analytics, marketing: !!saved.marketing && !(cfg.region === "us" && gpc), decided: true, optIn: optIn };
    }
    return { analytics: !optIn, marketing: !optIn && !gpc, decided: false, optIn: optIn };
}
