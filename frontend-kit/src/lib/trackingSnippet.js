/* Reads pasted tracking code (the <head> / <body> snippets the tools give you) and returns the IDs in it,
   so the owner pastes the code once instead of copying each ID by hand. The site adds the tags itself from
   these IDs (consent-aware), so the pasted code is never injected a second time. */

const FIND = [
    ["gtmId", "Google Tag Manager", /\bGTM-[A-Z0-9]{4,12}\b/],
    ["ga4Id", "Google Analytics 4", /\bG-[A-Z0-9]{6,16}\b/],
    ["googleAdsId", "Google Ads", /\bAW-\d{6,14}\b/],
    ["googleAdsLeadLabel", "Google Ads conversion label", /\bAW-\d{6,14}\/([A-Za-z0-9_-]{4,40})/],
    ["metaPixelId", "Meta Pixel", /fbq\(\s*['"]init['"]\s*,\s*['"](\d{10,20})['"]/, /facebook\.com\/tr\?id=(\d{10,20})/],
    ["tiktokPixelId", "TikTok Pixel", /ttq\.load\(\s*['"]([A-Z0-9]{15,30})['"]/],
    ["linkedinPartnerId", "LinkedIn Insight", /_linkedin_partner_id\s*=\s*['"]?(\d{4,12})/, /px\.ads\.linkedin\.com\/collect\/?\?pid=(\d{4,12})/],
    ["clarityId", "Microsoft Clarity", /["']clarity["']\s*,\s*["']script["']\s*,\s*["']([a-z0-9]{8,16})["']/, /clarity\.ms\/tag\/([a-z0-9]{8,16})/],
    ["hotjarId", "Hotjar", /hjid\s*:\s*(\d{5,12})/, /static\.hotjar\.com\/c\/hotjar-(\d{5,12})\.js/],
];
const VERIFY = [
    ["google", "Google Search Console", "google-site-verification"],
    ["bing", "Bing Webmaster Tools", "msvalidate.01"],
    ["yandex", "Yandex Webmaster", "yandex-verification"],
    ["pinterest", "Pinterest", "p:domain_verify"],
    ["facebookDomain", "Meta domain", "facebook-domain-verification"],
];

export function parseTrackingCode(text) {
    const code = String(text || "");
    const analytics = {};
    const verification = {};
    const found = [];
    for (const [key, label, ...patterns] of FIND) {
        for (const pattern of patterns) {
            const m = code.match(pattern);
            if (m) {
                analytics[key] = m[1] || m[0];
                found.push({ label, value: analytics[key] });
                break;
            }
        }
    }
    for (const [key, label, name] of VERIFY) {
        const m = code.match(new RegExp(`<meta[^>]*name=["']${name.replace(/[.:]/g, "\\$&")}["'][^>]*content=["']([^"']+)["']`, "i"))
            || code.match(new RegExp(`<meta[^>]*content=["']([^"']+)["'][^>]*name=["']${name.replace(/[.:]/g, "\\$&")}["']`, "i"));
        if (m) {
            verification[key] = m[1].trim();
            found.push({ label: `${label} verification`, value: verification[key] });
        }
    }
    // A GA4 id inside a GTM snippet is not present, but a gtag snippet carries both GA4 and Ads ids: both are kept.
    return { analytics, verification, found };
}
