"use client";

import { useState } from "react";

/**
 * A number field that lets you type naturally ("0.", "0.7", an empty box) and only settles the value
 * when you leave it: clamped to min/max and, when `integer`, rounded. `onChange` receives a valid number
 * as soon as the text parses, so the form is always current.
 */
export default function NumberInput({ value, onChange, min, max, integer = false, className = "", ...rest }) {
    const [text, setText] = useState(null); // null = show the stored value
    const clamp = (n) => {
        let out = integer ? Math.round(n) : n;
        if (min !== undefined) out = Math.max(min, out);
        if (max !== undefined) out = Math.min(max, out);
        return out;
    };
    return (
        <input
            type="text"
            inputMode={integer ? "numeric" : "decimal"}
            className={className}
            value={text ?? String(value ?? 0)}
            onChange={(e) => {
                const raw = e.target.value.replace(",", ".");
                if (!/^-?\d*\.?\d*$/.test(raw)) return; // ignore anything that is not part of a number
                setText(raw);
                const n = Number(raw);
                if (raw !== "" && raw !== "-" && raw !== "." && Number.isFinite(n)) onChange(clamp(n));
            }}
            onBlur={() => {
                const n = Number(text);
                const settled = text === null ? value : text === "" || !Number.isFinite(n) ? clamp(min ?? 0) : clamp(n);
                setText(null);
                if (settled !== value) onChange(settled);
            }}
            {...rest}
        />
    );
}
