"use client";

import { useEffect, useState } from "react";

import { useAdmin } from "@/components/cms/AdminProvider";
import { useCmsInitial } from "@/components/cms/CmsDataProvider";
import { apiRequest } from "@/lib/api";
import { LOOK, lookCss } from "@/lib/look";
import { usePreview } from "@/lib/preview";

// The colours, fonts and spacing chosen by staff (lib/look.js). Once in the root layout, inside
// <CmsSection names={["site-look"]}> and <AdminProvider>. Prints nothing while the look is the design's own.
export default function SiteLook() {
    const published = useCmsInitial(LOOK);
    const preview = usePreview("blocks", LOOK);
    const { isAdmin, publishEpoch, discardEpoch } = useAdmin();
    const [draft, setDraft] = useState(null);

    useEffect(() => {
        if (!isAdmin) {
            setDraft(null);
            return;
        }
        apiRequest(`home/${LOOK}/?mode=draft`).then(setDraft).catch(() => {});
    }, [isAdmin, publishEpoch, discardEpoch]);

    const css = lookCss(preview ?? draft ?? published);
    return css ? <style data-site-look="">{css}</style> : null;
}
