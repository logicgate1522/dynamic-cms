import { CmsDataProvider } from "@/components/cms/CmsDataProvider";
import { getContents } from "@/lib/cms";
import { langOf, SOURCE } from "@/lib/languages";
import { forVisitors } from "@/lib/visibility";

// Server wrapper: fetch the named content blobs, then render children
// with that data available to their useCms() hooks.
// On a page in another language each block's own copy ("<block>-<language>") is fetched too (lib/languages.js).
export default async function CmsSection({ names, children, lang = SOURCE }) {
    if (lang !== SOURCE) names = [...names, ...names.map((name) => `${name}-${lang}`)];
    // This data is part of the page source, so hidden words must not be in it. Editors load their draft separately.
    const data = Object.fromEntries(Object.entries(await getContents(names)).map(([name, value]) => [name, forVisitors(value)]));
    // A copy nobody has saved yet is empty, so the block renders its translated words without asking again.
    if (lang !== SOURCE) for (const name of names) if (name.endsWith(`-${lang}`) && !(name in data)) data[name] = {};
    return <CmsDataProvider data={data}>{children}</CmsDataProvider>;
}

// The same for a whole page: `export default withBlocks(Page, ["pricing", "faq"]);`
// List every block the page shows; site-audit fails on one that is missing.
export function withBlocks(Page, names) {
    return async function PageWithBlocks(props) {
        const locale = (await props.params)?.locale;
        return (
            <CmsSection names={names} lang={langOf(locale)}>
                <Page {...props} />
            </CmsSection>
        );
    };
}
