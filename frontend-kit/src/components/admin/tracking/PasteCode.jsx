"use client";

import { useState } from "react";

import { buttonStyles } from "@/components/cms/Drawer";
import { apiRequest } from "@/lib/api";
import { parseTrackingCode } from "@/lib/trackingSnippet";

/**
 * Paste the code the tools give you (Tag Manager's head and body snippets, the GA4 gtag, the Meta pixel,
 * a search-console meta tag…) and everything recognised is saved straight away: the site loads each tool
 * itself, and each one shows as connected below. Nothing is injected a second time.
 */
export default function PasteCode({ onApplied }) {
    const [text, setText] = useState("");
    const [state, setState] = useState({ busy: false, error: "", done: [], unknown: false });
    const preview = text.trim() ? parseTrackingCode(text) : null;

    async function apply() {
        const { analytics, verification, found } = parseTrackingCode(text);
        if (!found.length) {
            setState({ busy: false, error: "No tracking IDs found in that code. Paste the full snippet exactly as the tool shows it.", done: [], unknown: false });
            return;
        }
        setState({ busy: true, error: "", done: [], unknown: false });
        try {
            const body = {};
            if (Object.keys(analytics).length) body.analytics = analytics;
            if (Object.keys(verification).length) body.verification = verification;
            await apiRequest("settings/site/", { method: "PATCH", body });
            setState({ busy: false, error: "", done: found, unknown: false });
            setText("");
            onApplied?.({ analytics, verification });
        } catch (err) {
            setState({ busy: false, error: err.message, done: [], unknown: false });
        }
    }

    return (
        <div className="rounded-xl border border-[var(--cms-line)] p-3" data-cms-settings="paste-tracking-code">
            <h3 className="text-[13px] font-bold text-[var(--cms-ink)]">Paste your tracking code</h3>
            <p className="mt-0.5 text-[12px] text-[var(--cms-text-2)]">
                Paste the head and/or body snippets from Tag Manager, Analytics, Meta, TikTok and the rest, all at once. The IDs are found and saved,
                and each tool shows as connected. The site adds the tags itself, so don&apos;t paste them anywhere else.
            </p>
            <textarea
                className="mt-2 h-32 w-full rounded-lg border border-[var(--cms-line-strong)] bg-[var(--cms-surface)] px-3 py-2 font-mono text-[12px] outline-none focus:border-[var(--cms-accent)]"
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder={"<!-- Google Tag Manager -->\n<script>(function(w,d,s,l,i){…})(window,document,'script','dataLayer','GTM-XXXXXXX');</script>\n…"}
                spellCheck={false}
                data-cms-field="paste-tracking-code"
            />
            {preview ? (
                <p className="mt-1 text-[12px] text-[var(--cms-text)]">
                    {preview.found.length ? <>Found: {preview.found.map((f) => `${f.label} (${f.value})`).join(", ")}</> : "Nothing recognised yet."}
                </p>
            ) : null}
            <div className="mt-2 flex flex-wrap items-center gap-3">
                <button type="button" className={buttonStyles.primary} disabled={!text.trim() || state.busy} onClick={apply}>{state.busy ? "Saving…" : "Save & connect"}</button>
                {state.done.length ? <span className="text-[12px] font-semibold text-[#067647]">Connected: {state.done.map((f) => f.label).join(", ")}.</span> : null}
                {state.error ? <span className="text-[12px] text-[#B42318]">{state.error}</span> : null}
            </div>
        </div>
    );
}
