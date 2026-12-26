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
const OUTSIDE = new Set(["Europe/Istanbul", "Europe/Moscow", "Europe/Kyiv", "Europe/Kiev", "Europe/Minsk", "Europe/Belgrade",
    "Europe/Sarajevo", "Europe/Skopje", "Europe/Podgorica", "Europe/Tirane", "Europe/Chisinau", "Europe/Simferopol",
    "Europe/Volgograd", "Europe/Kaliningrad", "Europe/Samara", "Europe/Ulyanovsk", "Europe/Saratov", "Europe/Astrakhan",
    "Europe/Kirov", "Europe/Uzhgorod", "Europe/Zaporozhye"]);
// The same countries' time zones that don't start with "Europe/" (islands, Cyprus, Ceuta, overseas France).
const ELSEWHERE = new Set(["Atlantic/Reykjavik", "Atlantic/Canary", "Atlantic/Madeira", "Atlantic/Azores", "Atlantic/Faroe",
    "Asia/Nicosia", "Asia/Famagusta", "Africa/Ceuta", "Arctic/Longyearbyen", "America/Martinique", "America/Guadeloupe",
    "America/Cayenne", "America/Marigot", "Indian/Reunion", "Indian/Mayotte"]);

/** Best guess, in the browser, that the visitor is in a DENIED_REGIONS country. */
export function visitorInDeniedRegion() {
    try {
        const zone = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
        return (zone.startsWith("Europe/") && !OUTSIDE.has(zone)) || ELSEWHERE.has(zone);
    } catch {
        return false;
    }
}
