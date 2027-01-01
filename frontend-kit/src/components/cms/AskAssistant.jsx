"use client";

import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";

import { useAdmin } from "@/components/cms/AdminProvider";
import Drawer, { buttonStyles } from "@/components/cms/Drawer";
import { Notice } from "@/components/cms/ai";
import { apiRequest } from "@/lib/api";

/* =========================================
   "Ask ChatGPT / Claude" (R35): opens a chat in
   the app the admin has connected, with a first
   message that says where they are and what they
   are looking at. The backend writes the message
   (ai/assistants/); it names things by id and
   holds no content and no personal details,
   because it travels in a web address.

   In the editor: openPanel("assistant", { about })
   Anywhere else in the admin:
     <AskAssistantButton about={[{ type: "product", id: 12, label: "Desk lamp" }]} />
========================================= */

export default function AskAssistant() {
    const { panel, closePanel, drafts } = useAdmin();
    if (panel?.type !== "assistant") return null;
    return <AssistantDrawer about={panel.about} drafts={drafts.total} onClose={closePanel} />;
}

export function AskAssistantButton({ about, className = buttonStyles.secondary, children = "Ask ChatGPT / Claude" }) {
    const [open, setOpen] = useState(false);
    return (
        <>
            <button type="button" className={className} aria-haspopup="dialog" onClick={() => setOpen(true)}>{children}</button>
            {open ? <AssistantDrawer about={about} onClose={() => setOpen(false)} /> : null}
        </>
    );
}

function AssistantDrawer({ about = [], drafts = 0, onClose }) {
    const path = usePathname();
    const [state, setState] = useState(null);
    const [error, setError] = useState("");
    const [request, setRequest] = useState("");
    const [opened, setOpened] = useState("");
    const subject = JSON.stringify(about);

    useEffect(() => {
        let gone = false;
        const load = () =>
            apiRequest("/ai/assistants/", { method: "POST", body: { path, about: JSON.parse(subject), drafts } })
                .then((data) => { if (!gone) { setState(data); setError(""); } })
                .catch((err) => !gone && setError(err.message));
        load();
        // Back from the connect page in another tab: show the new connection.
        window.addEventListener("focus", load);
        return () => { gone = true; window.removeEventListener("focus", load); };
    }, [path, subject, drafts]);

    const message = state?.prompt ? state.prompt.replace(state.marker, () => request.trim() || state.no_request) : "";
    const connected = (state?.assistants || []).filter((a) => a.connected);
    const others = (state?.assistants || []).filter((a) => !a.connected);
    // Copied as well: if the app opens an empty chat, the message only needs pasting.
    const onOpen = (name) => {
        navigator.clipboard?.writeText(message).catch(() => {});
        setOpened(name);
    };

    return (
        <Drawer open title="Ask ChatGPT / Claude" subtitle="Opens a chat that already knows where you are" onClose={onClose}>
            <div className="space-y-4" data-cms-assistant>
                <Notice tone="error">{error}</Notice>
                {!state && !error ? <p className="text-[13px] text-[var(--cms-muted)]">Checking your connections…</p> : null}
                {state && !state.enabled ? (
                    <Notice>AI access is switched off on this site. A site owner can switch it on.</Notice>
                ) : null}
                {state?.enabled ? (
                    <>
                        <label className="block text-[13px] font-semibold text-[var(--cms-text)]">
                            What do you want to do?
                            <textarea
                                rows={4}
                                maxLength={1500}
                                value={request}
                                onChange={(e) => setRequest(e.target.value)}
                                placeholder={about[0]?.type === "product" ? "Make new pictures of this product from other angles and set them" : "Make this section shorter and friendlier"}
                                className="mt-1 w-full rounded-lg border border-[var(--cms-line-strong)] p-2.5 text-[13px] font-normal text-[var(--cms-text)]"
                            />
                        </label>
                        {about.length ? (
                            <p className="text-[12px] text-[var(--cms-muted)]">About: {about.map((a) => a.label || a.id).join(", ")}</p>
                        ) : null}
                        {connected.length ? (
                            <div className="flex flex-wrap gap-2">
                                {connected.map((a) => (
                                    <a key={a.id} href={a.link + encodeURIComponent(message)} target="_blank" rel="noopener noreferrer" data-cms-open-assistant={a.id} onClick={() => onOpen(a.name)} className={buttonStyles.primary}>
                                        Open in {a.name}
                                    </a>
                                ))}
                            </div>
                        ) : (
                            <Notice>Nothing is connected to your account yet. Connecting takes about two minutes, once.</Notice>
                        )}
                        {opened ? <p role="status" className="text-[12px] text-[var(--cms-text-2)]">{opened} is open in a new tab. If the chat is empty, paste: the message is copied.</p> : null}
                        {others.map((a) => (
                            <a key={a.id} href={state.connect_url} target="_blank" rel="noopener noreferrer" className={`${buttonStyles.link} block`}>Connect {a.name} →</a>
                        ))}
                        <details className="text-[12px] text-[var(--cms-text-2)]">
                            <summary className="cursor-pointer font-semibold">See the message</summary>
                            <pre className="mt-2 max-h-72 overflow-y-auto whitespace-pre-wrap rounded-lg border border-[var(--cms-line)] bg-[var(--cms-subtle)] p-2.5 text-[11px] leading-4">{message}</pre>
                        </details>
                    </>
                ) : null}
            </div>
        </Drawer>
    );
}
