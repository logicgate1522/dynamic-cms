/* How much of the machine the gates may use. Same RESOURCE_PROFILE as the
   backend (api/resource_profiles.py): local (default) | workstation | ci.
   A profile changes how fast the gates run, never what they check. A gate's
   own variable (AUDIT_WORKERS, INLINE_WORKERS, VISUAL_WORKERS) still wins. */

import { cpus } from "node:os";

const cores = Math.max(1, cpus().length);
export const PROFILES = {
    local: { browsers: 1, requests: 2 },
    workstation: { browsers: Math.min(4, Math.max(1, Math.floor(cores / 2))), requests: 8 },
    ci: { browsers: Math.min(4, cores), requests: 8 },
};

export function profileName(env = process.env) {
    const name = (env.RESOURCE_PROFILE || "").trim().toLowerCase();
    if (!name) return ["1", "true"].includes((env.CI || "").toLowerCase()) ? "ci" : "local";
    if (!PROFILES[name]) throw new Error(`RESOURCE_PROFILE must be one of: ${Object.keys(PROFILES).join(", ")} (got "${name}")`);
    return name;
}

/** kind: "browsers" (Playwright contexts) or "requests" (plain page fetches). */
export function workers(kind, override) {
    const n = Number(override);
    return Number.isInteger(n) && n > 0 ? n : PROFILES[profileName()][kind];
}
