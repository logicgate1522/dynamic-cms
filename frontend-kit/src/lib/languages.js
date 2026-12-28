/* =========================================
   Pages in more than one language (ADAPT). As it is: one language, nothing changes.

   Every block keeps the site's own language under its name ("hero"). A page whose
   URL has a [locale] of another language shows and edits a copy of its own,
   "hero-ms", which starts as the published words put through translateDeep.
   So nobody has to fill in a block twice, and each language can be corrected in place.

     SOURCE                        the language the site is written in
     langOf(locale)                "ms-my" → "ms"; SOURCE for everything else, also undefined
     translateDeep(lang, content)  a copy of a block's content with its words translated; words without
                                   a translation stay; addresses, ids and icon names are left alone
     localizeLinks(content, locale) links to pages that exist per locale, for this locale
   Used on the server and in the browser: no "use client", no hooks.
========================================= */

export const SOURCE = "en";

export const langOf = () => SOURCE;

export const translateDeep = (lang, content) => content;

export const localizeLinks = (content) => content;
