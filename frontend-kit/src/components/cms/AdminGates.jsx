"use client";

import dynamic from "next/dynamic";
import { usePathname } from "next/navigation";

import { useAdmin } from "@/components/cms/AdminProvider";

/* The editing tools (admin bar, SEO and AI panels, site tools) are large, and only signed-in staff use
   them. Loading them lazily keeps them out of every visitor's JavaScript: the code is fetched only once
   the session says the visitor is an admin. */
const AdminBarLazy = dynamic(() => import("@/components/cms/AdminBar"), { ssr: false });
const SeoEditPanelLazy = dynamic(() => import("@/components/cms/SeoEditPanel"), { ssr: false });

// hideOn: parts of the site that are not edited here, such as the project's own dashboard ("/dashboard").
// There the bar would only cover their buttons.
export function AdminBarGate({ hideOn = [] }) {
    const { isAdmin } = useAdmin();
    const path = usePathname() || "/";
    const hidden = hideOn.some((area) => path === area || path.startsWith(`${area}/`));
    return isAdmin && !hidden ? <AdminBarLazy /> : null;
}

export function SeoPanelGate({ path }) {
    const { isAdmin } = useAdmin();
    return isAdmin ? <SeoEditPanelLazy path={path} /> : null;
}
