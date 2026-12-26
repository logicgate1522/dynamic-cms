import { CmsDataProvider } from "@/components/cms/CmsDataProvider";
import { getContents } from "@/lib/cms";
import { forVisitors } from "@/lib/visibility";

// Server wrapper: fetch the named content blobs, then render children
// with that data available to their useCms() hooks.
export default async function CmsSection({ names, children }) {
    // This data is part of the page source, so hidden words must not be in it. Editors load their draft separately.
    const data = Object.fromEntries(Object.entries(await getContents(names)).map(([name, value]) => [name, forVisitors(value)]));
    return <CmsDataProvider data={data}>{children}</CmsDataProvider>;
}

// The same for a whole page: `export default withBlocks(Page, ["pricing", "faq"]);`
// List every block the page shows; site-audit fails on one that is missing.
export function withBlocks(Page, names) {
    return async function PageWithBlocks(props) {
        return (
            <CmsSection names={names}>
                <Page {...props} />
            </CmsSection>
        );
    };
}
