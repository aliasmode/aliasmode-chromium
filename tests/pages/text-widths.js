// Text widths of common and generic families, and three drawn texts, for test_text_widths.py.
const read = () => {
  const hash = (bytes) => { let x = 2166136261; for (const b of bytes) x = Math.imul(x ^ b, 16777619); return x >>> 0; };
  const families = ["Arial", "Segoe UI", "Times New Roman", "Courier New", "Calibri", "Liberation Sans", "DejaVu Sans",
                    "Noto Sans", "serif", "sans-serif", "monospace", "system-ui"];
  const text = "mmmmmmmmmmlli 0123 Quartz \u{1F600}";
  const c = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  c.canvas.width = 200;
  c.canvas.height = 40;
  const widths = {};
  for (const family of families) for (const size of [11, 13.5, 16, 72]) {
    c.font = `${size}px "${family}"`;
    if (/^(serif|sans-serif|monospace|system-ui)$/.test(family)) c.font = `${size}px ${family}`;
    const m = c.measureText(text);
    const span = document.createElement("span");
    span.style.font = c.font;
    span.textContent = text;
    document.body.append(span);
    const box = span.getBoundingClientRect();
    span.remove();
    widths[`${family} ${size}`] = [m.width, m.actualBoundingBoxLeft, m.actualBoundingBoxRight,
      m.fontBoundingBoxAscent, m.fontBoundingBoxDescent, box.width, box.height];
  }
  const draw = (font, words) => { c.clearRect(0, 0, 200, 40); c.font = font; c.fillText(words, 2, 25); return hash(c.getImageData(0, 0, 200, 40).data); };
  return { widths, drawn: [draw("12px sans-serif", "Hello, world"), draw("16px monospace", "Hello"), draw("14px Arial", "Cwm fjord")] };
};
addEventListener("load", () => fetch(`/result${location.search}`, { method: "POST", body: JSON.stringify(read()) }));
