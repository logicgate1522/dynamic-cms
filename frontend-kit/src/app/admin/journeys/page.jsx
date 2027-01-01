"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import JourneysPanel from "@/components/admin/journeys/JourneysPanel";

// The panel brings its own header (title, tabs, filters) and, on a laptop, fits the window (R37).
function Panel() {
    const params = useSearchParams();
    return <JourneysPanel initialTab={params.get("tab") || "overview"} />;
}

export default function JourneysPage() {
    return (
        <Suspense fallback={null}>
            <Panel />
        </Suspense>
    );
}
