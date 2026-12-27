"use client";

import { useEffect, useState } from "react";

/* =========================================
   Drafts shown to the site's own browser (MCP preview_draft).

   The backend hands the draft to the browser service, which opens the page
   as a visitor and sends it to the page as a "cms:preview" event:
     detail = { blocks: { <name>: data }, pages: { "<kind>:<key>": sections }, shown: [] }
   No address, cookie or parameter shows a draft: the site itself never has
   it, so nobody else can ask for it. A person who sends such an event from
   their own console changes only what they see themselves.
   Every component that takes its part adds itself to `shown`.
========================================= */

export const PREVIEW_EVENT = "cms:preview";

export function usePreview(group, key) {
    const [value, setValue] = useState(undefined);
    useEffect(() => {
        const on = (event) => {
            const next = event.detail?.[group]?.[key];
            if (next === undefined) return;
            setValue(next);
            event.detail.shown?.push(`${group}/${key}`);
        };
        window.addEventListener(PREVIEW_EVENT, on);
        return () => window.removeEventListener(PREVIEW_EVENT, on);
    }, [group, key]);
    return value;
}
