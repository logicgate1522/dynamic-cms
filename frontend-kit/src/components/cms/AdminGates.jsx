"use client";

import dynamic from "next/dynamic";

import { useAdmin } from "@/components/cms/AdminProvider";

/* The editing tools (admin bar, SEO and AI panels, site tools) are large, and only signed-in staff use
   them. Loading them lazily keeps them out of every visitor's JavaScript: the code is fetched only once
   the session says the visitor is an admin. */
const AdminBarLazy = dynamic(() => import("@/components/cms/AdminBar"), { ssr: false });
const SeoEditPanelLazy = dynamic(() => import("@/components/cms/SeoEditPanel"), { ssr: false });

export function AdminBarGate() {
    const { isAdmin } = useAdmin();
    return isAdmin ? <AdminBarLazy /> : null;
}

export function SeoPanelGate({ path }) {
    const { isAdmin } = useAdmin();
    return isAdmin ? <SeoEditPanelLazy path={path} /> : null;
}
