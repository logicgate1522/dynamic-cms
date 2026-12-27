// Runs inside the page and only reads. Every function is called with fixed arguments by look.py.
(() => {
  const squash = (t) => String(t).toLowerCase().replaceAll("’", "'").replace(/[“”]/g, '"').replace(/\s+/g, "");
  const box = (r) => ({ x: Math.round(r.left + scrollX), y: Math.round(r.top + scrollY), width: Math.round(r.width), height: Math.round(r.height) });
  const height = () => Math.max(document.documentElement.scrollHeight, document.body?.scrollHeight || 0);
  // The same rule as the tracking scan: a <span data-track-block> marks its parent, any other element marks itself.
  const roots = () => {
    const map = new Map();
    for (const m of document.querySelectorAll("[data-track-block]")) {
      const root = m.tagName === "SPAN" ? m.parentElement : m;
      if (root) map.set(root, [...(map.get(root) || []), m.getAttribute("data-track-block")]);
    }
    return map;
  };
  const seen = (el) => el.checkVisibility({ opacityProperty: true, visibilityProperty: true, contentVisibilityAuto: true });
  const hex = (c) => {
    const m = c.match(/[\d.]+/g);
    if (!m || !c.startsWith("rgb")) return c.slice(0, 40);
    return m[3] === "0" ? "" : "#" + m.slice(0, 3).map((n) => Math.round(+n).toString(16).padStart(2, "0")).join("");
  };
  const behind = (el) => {
    for (let e = el; e; e = e.parentElement) {
      const s = getComputedStyle(e);
      if (s.backgroundImage !== "none") return "a picture or gradient";
      if (hex(s.backgroundColor)) return hex(s.backgroundColor);
    }
    return "#ffffff";
  };
  const INLINE = /^(inline|contents)$/;

  window.__eyes = {
    async scroll(steps, wait) {           // pictures that load only when they come into view
      const most = Math.min(steps, Math.ceil(height() / innerHeight));
      for (let n = 1; n <= most; n++) { scrollTo(0, n * innerHeight); await new Promise((r) => setTimeout(r, 70)); }
      scrollTo(0, 0);
      const end = Date.now() + wait;      // a website that shrinks its pictures on demand needs seconds for the first visitor
      while (Date.now() < end && [...document.images].some((i) => !i.complete && i.getClientRects().length)) await new Promise((r) => setTimeout(r, 80));
    },
    hideNotice() {
      const all = [...document.querySelectorAll("[data-cms-consent-banner]")].filter(seen);
      for (const el of all) el.style.setProperty("display", "none", "important");
      return all.length > 0;
    },
    overview() {
      const blocks = [];
      for (const [root, names] of roots()) {
        const r = root.getBoundingClientRect();
        if (seen(root) && r.width > 0 && r.height > 0) for (const name of names) blocks.push({ name, ...box(r) });
      }
      return { title: document.title, description: document.querySelector('meta[name="description"]')?.content || "", width: innerWidth, height: height(), blocks: blocks.slice(0, 120) };
    },
    region(block) {
      for (const [root, names] of roots()) if (names.includes(block)) { const r = box(root.getBoundingClientRect()); return seen(root) && r.height > 0 ? r : null; }
      return null;
    },
    text(most) {
      const map = roots(), lines = new Map(), out = [];
      const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let n = walk.nextNode(); n && lines.size < most * 2; n = walk.nextNode()) {
        if (!n.data.trim()) continue;
        const el = n.parentElement;
        if (!el || /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE)$/.test(el.tagName) || !seen(el)) continue;
        let line = el;
        while (line.parentElement && line !== document.body && INLINE.test(getComputedStyle(line).display) && !/^(A|BUTTON)$/.test(line.tagName)) line = line.parentElement;
        const row = lines.get(line) || { el, line, parts: [] };
        row.parts.push(n.data);
        lines.set(line, row);
      }
      for (const { el, line, parts } of lines.values()) {
        const text = parts.join("").replace(/\s+/g, " ").trim(), r = line.getBoundingClientRect(), s = getComputedStyle(el);
        if (!text || r.width < 2 || r.height < 2 || r.right + scrollX <= 0 || r.bottom + scrollY <= 0) continue;   // also text only for screen readers
        const names = [];
        for (let e = line; e; e = e.parentElement) names.push(...(map.get(e) || []));
        const title = line.closest("h1,h2,h3,h4,h5,h6");       // a headline can stand in several lines, and its words in several fields
        const cut = /hidden|clip/.test(getComputedStyle(line).overflowX + getComputedStyle(line).overflowY) && (line.scrollWidth > line.clientWidth + 2 || line.scrollHeight > line.clientHeight + 4);
        out.push({
          text: text.slice(0, 1200), kind: (line.closest("h1,h2,h3,h4,h5,h6,button,a,li,label,p")?.tagName || line.tagName).toLowerCase(), blocks: names,
          ...box(r), size: Math.round(parseFloat(s.fontSize)), weight: s.fontWeight, colour: hex(s.color), on: behind(el), font: s.fontFamily.split(",")[0].replace(/["']/g, ""),
          ...(title ? { headline: [...document.querySelectorAll("h1,h2,h3,h4,h5,h6")].indexOf(title), whole: title.innerText.replace(/\s+/g, " ").trim().slice(0, 600) } : {}),
          ...(cut ? { cut_off: true } : {}), ...(r.right > innerWidth + 2 ? { beyond_screen: true } : {}),
        });
        if (out.length >= most) break;
      }
      return out;
    },
    pictures(most) {
      const map = roots();
      return [...document.images].filter((i) => seen(i) || (i.getClientRects().length && (!i.complete || !i.naturalWidth))).slice(0, most).map((i) => {
        const names = [];
        for (let e = i; e; e = e.parentElement) names.push(...(map.get(e) || []));
        const wanted = i.currentSrc || i.src;
        return { address: wanted.startsWith("data:") ? "(inside the page)" : wanted.slice(0, 500), alt: i.getAttribute("alt"), blocks: names, ...box(i.getBoundingClientRect()),
          state: !wanted ? "no address" : !i.complete ? "not loaded" : i.naturalWidth ? "ok" : "broken" };
      });
    },
    wide() {
      const w = document.documentElement.clientWidth, over = height() && document.documentElement.scrollWidth - w, out = [];
      if (over <= 1) return { over: 0, by: [] };
      const map = roots();
      for (const el of document.body.querySelectorAll("*")) {
        const r = el.getBoundingClientRect();
        if (r.right + scrollX <= w + 1 || r.width < 1 || !seen(el)) continue;
        let clipped = false;
        for (let e = el.parentElement; e && e !== document.body; e = e.parentElement) if (/hidden|clip|auto|scroll/.test(getComputedStyle(e).overflowX)) { clipped = true; break; }
        if (clipped || out.some((o) => o.el.contains(el))) continue;
        const names = [];
        for (let e = el; e; e = e.parentElement) names.push(...(map.get(e) || []));
        out.push({ el, tag: el.tagName.toLowerCase(), text: el.innerText?.replace(/\s+/g, " ").slice(0, 80) || "", blocks: names, ...box(r) });
        if (out.length >= 10) break;
      }
      return { over, by: out.map(({ el, ...o }) => o) };
    },
    async preview(drafts) {              // the page's own components take the drafts; `shown` says which did
      const detail = { ...drafts, shown: [] };
      dispatchEvent(new CustomEvent("cms:preview", { detail }));
      await new Promise((r) => setTimeout(r, 400));
      return detail.shown;
    },
    facts() {
      const ids = (h) => document.getElementById(h) || document.getElementsByName(h)[0];
      const anchors = [...document.querySelectorAll("a[href]")];
      return {
        links: [...new Set(anchors.map((a) => a.href))].slice(0, 400),
        dead_anchors: [...new Set(anchors.filter((a) => a.hash.length > 1 && a.pathname === location.pathname && a.host === location.host && !ids(decodeURIComponent(a.hash.slice(1)))).map((a) => a.hash))].slice(0, 20),
        h1: [...document.querySelectorAll("h1")].map((h) => h.innerText.replace(/\s+/g, " ").trim().slice(0, 200)),
        language: document.documentElement.lang, noindex: /noindex/i.test(document.querySelector('meta[name="robots"]')?.content || ""),
      };
    },
    find(words) {
      const needle = squash(words), map = roots();
      const names = (el) => { const out = []; for (let e = el; e; e = e.parentElement) out.push(...(map.get(e) || [])); return out; };
      const shown = squash(document.body?.innerText || "").includes(needle);
      const text = (e) => shown ? e.innerText || "" : e.textContent;
      if (!shown) {
        const copy = document.body?.cloneNode(true);
        for (const e of copy?.querySelectorAll("script,style,noscript,template") || []) e.remove();
        if (!squash(copy?.textContent || "").includes(needle)) return { found: "no", blocks: [] };
      }
      let el = document.body;
      for (let next = el; next; next = [...el.children].find((c) => !/^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE)$/.test(c.tagName) && squash(text(c)).includes(needle))) el = next;
      return { found: shown ? "visible" : "hidden", blocks: names(el) };
    },
  };
})();
