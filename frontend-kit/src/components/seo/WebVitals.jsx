"use client";

import { useReportWebVitals } from "next/web-vitals";

import { reportWebVital } from "@/lib/track";

// A stable function reference: a new one each render would report the same metrics again.
const report = (metric) => reportWebVital(metric);

/** Sends LCP, INP, CLS (and FCP, TTFB) from real visitors to the data layer, so GA4 shows real-user speed. */
export default function WebVitals() {
    useReportWebVitals(report);
    return null;
}
