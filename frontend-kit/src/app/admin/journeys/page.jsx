"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { PageTitle } from "@/components/admin/AdminShell";
import JourneysPanel from "@/components/admin/journeys/JourneysPanel";

function Panel() {
    const params = useSearchParams();
    return <JourneysPanel initialTab={params.get("tab") || "overview"} />;
}

export default function JourneysPage() {
    return (
        <>
            <PageTitle title="Journeys" description="Every visit from arriving to enquiring: where people come from, how far they get, where they stop and which pages lead them on — from the site's own record, with no personal details." />
            <Suspense fallback={null}>
                <Panel />
            </Suspense>
        </>
    );
}
