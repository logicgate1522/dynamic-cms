import { middleware as cmsRedirect } from "@/lib/cms-middleware";

/* The one request hook Next.js allows per site. Add the site's own rules here
   and end with cmsRedirect(request), so redirects saved in the CMS keep
   working. Next 15 and older: name this file middleware.js and the function
   `middleware`. Never have both files. */
export async function proxy(request) {
    return cmsRedirect(request);
}

// Next reads this at build time, so it must be written out here.
export const config = {
    // Pages only: skip Next internals, API routes, the admin and static files.
    matcher: ["/((?!_next/|api/|cms/|admin|images/|favicon|robots\\.txt|sitemap\\.xml|.*\\.[\\w]+$).*)"],
};
