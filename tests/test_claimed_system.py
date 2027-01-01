"""What a page can try without a question to the user follows the claimed system on every host.

The values are those of stock Chrome 159 on GitHub's Windows, Linux and macOS computers. Google Chrome runs the
tests as the system it is on when CHROME_BIN names one, or google-chrome is on the PATH.
"""

from __future__ import annotations

import base64
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

import harness

READ = """() => {
  const r = {}, $ = (id) => document.getElementById(id), select = getSelection();
  r.image = "image" in Notification.prototype;
  r.share = "share" in navigator;
  r.thin = $("thin").offsetWidth - $("thin").clientWidth;
  for (const scheme of ["light", "dark"]) {
    $("colour").style.colorScheme = scheme;
    r[scheme] = ["-webkit-focus-ring-color", "SelectedItem", "SelectedItemText"].map((c) => {
      $("colour").style.outline = `1px solid ${c}`; return getComputedStyle($("colour")).outlineColor; });
  }
  r.forms = [getComputedStyle($("list")).backgroundColor, getComputedStyle($("slider")).color];
  const text = $("text").firstChild;  // "one two  three four"
  const at = (...steps) => { select.collapse(text, steps.shift()); for (const s of steps) select.modify(...s); return [select.anchorOffset, select.focusOffset]; };
  r.word = at(0, ["move", "forward", "word"])[1];
  r.backThenForward = at(5, ["extend", "backward", "word"], ["extend", "forward", "word"]);
  r.toTheStart = at(5, ["extend", "forward", "character"], ["extend", "backward", "lineboundary"]);
  $("area").setSelectionRange(1, 3); r.direction = $("area").selectionDirection;
  $("rich").focus(); select.selectAllChildren($("rich")); r.bold = document.queryCommandState("bold");
  $("rich").textContent = "one two three"; select.collapse($("rich").firstChild, 4);
  select.modify("extend", "forward", "word"); document.execCommand("delete");
  r.deleted = $("rich").textContent.replace(/\\u00a0/g, " ");
  return r;
}"""
AAC = """async () => {
  const ok = async (bitrate) => (await AudioEncoder.isConfigSupported({ codec: "mp4a.40.2", sampleRate: 48000, numberOfChannels: 2, bitrate })).supported;
  return [await ok(128000), await ok(100000), MediaRecorder.isTypeSupported("audio/mp4;codecs=mp4a.40.2")];
}"""
# A tone that starts at frame 9600 of 30000. Where a decoder gives it is the silence that the encoder puts before the sound.
AAC_SOUND = """async () => {
  const sound = (from, frames) => new AudioData({ format: "f32", sampleRate: 48000, numberOfChannels: 1, numberOfFrames: frames, timestamp: from / 0.048,
    data: Float32Array.from({ length: frames }, (_, i) => from + i < 9600 ? 0 : Math.sin((from + i - 9600) / 8) / 2) });
  const chunks = [], heard = [];
  let config;
  const encoder = new AudioEncoder({ output: (chunk, { decoderConfig }) => { chunks.push(chunk); config ??= decoderConfig; }, error: () => {} });
  encoder.configure({ codec: "mp4a.40.2", sampleRate: 48000, numberOfChannels: 1, bitrate: 128000 });
  for (let from = 0; from < 30000; from += 1000) encoder.encode(sound(from, 1000));
  await encoder.flush();
  const decoder = new AudioDecoder({ output: (data) => {
    const frames = new Float32Array(data.numberOfFrames);
    data.copyTo(frames, { planeIndex: 0, format: "f32-planar" }); heard.push(...frames); data.close();
  }, error: () => {} });
  decoder.configure(config);
  for (const chunk of chunks) decoder.decode(chunk);
  await decoder.flush();
  const track = new MediaStreamTrackGenerator({ kind: "audio" }), writer = track.writable.getWriter();
  const recorder = new MediaRecorder(new MediaStream([track]), { mimeType: "audio/mp4;codecs=mp4a.40.2" });
  const parts = [], stopped = new Promise((resolve) => { recorder.onstop = resolve; });
  recorder.ondataavailable = ({ data }) => { if (data.size) parts.push(data); };
  recorder.start(100);
  for (let from = 0; parts.length < 3; from += 480) { await writer.write(sound(from, 480)); await new Promise((resolve) => setTimeout(resolve)); }
  recorder.stop(); await stopped;
  const file = await new Blob(parts).arrayBuffer();
  const played = (await new OfflineAudioContext(1, 1, 48000).decodeAudioData(file)).duration;
  return { chunks: chunks.length, times: chunks.slice(0, 3).map((chunk) => chunk.timestamp), description: [...new Uint8Array(config.description)],
    silence: heard.findIndex((value) => Math.abs(value) > 0.2) - 9600, played };
}"""
# Every number of metrics.ttf is another one: hhea 812 -213 37, typo 727 -287 101, win 953 359, x 520 wide and 473 high.
FONT = (Path(__file__).parent / "pages" / "metrics.ttf").read_bytes()
OS2 = {"fsSelection": 62, "usWinAscent": 74, "usWinDescent": 76, "sxHeight": 86}
METRICS = """async (fonts) => {
  const r = {}, text = document.createElement("canvas").getContext("2d");
  for (const [name, data] of Object.entries(fonts)) {
    document.fonts.add(await new FontFace(name, `url(data:font/ttf;base64,${data})`).load());
    const box = document.body.appendChild(document.createElement("div"));
    box.style = `position:absolute;white-space:nowrap;font:1000px ${name}`;
    box.innerHTML = "<p>x</p><p style=width:1ex></p><input style=font:inherit>";
    text.font = box.style.font;
    const [line, ex, input] = box.children;
    r[name] = [text.measureText("x").fontBoundingBoxAscent, line.offsetHeight, ex.offsetWidth, input.offsetWidth];
  }
  const small = document.body.appendChild(document.createElement("span"));
  small.style = "font-family:plain;font-size:.1em"; small.textContent = "xxxxxxxxxx";
  r.smallest = Math.round(small.getBoundingClientRect().width / 5.2);
  return r;
}"""
POWERS = """async () => {
  const powers = new Float64Array(3000);
  for (let n = 0; n < 100; n++) for (let i = 0; i < 3000; i++) powers[i] = Math.pow((i + 1) * 0.000317 + 0.0001, 7.3);
  const hash = await crypto.subtle.digest("SHA-256", powers);
  return [...new Uint8Array(hash, 0, 8)].map((b) => b.toString(16).padStart(2, "0")).join("");
}"""
# The functions of the C library through the interfaces that show their last bits: the start of the row of numbers, how many
# of them, and what is read.
MATHEMATICS = """async () => {
  const all = (1n << 64n) - 1n, one = new Float64Array(1), bits = new BigUint64Array(one.buffer), result = {}; let row;
  const next = () => { row ^= (row << 13n) & all; row ^= row >> 7n; row ^= (row << 17n) & all; return Number(row >> 44n) / 2 ** 20; };
  const at = (low, high) => low + (high - low) * next(), hex = (...values) => values.map((v) => { one[0] = v; return bits[0].toString(16); }).join();
  const box = document.body.appendChild(document.createElement("i")), canvas = document.createElement("canvas").getContext("2d");
  const svg = document.body.appendChild(document.createElementNS("http://www.w3.org/2000/svg", "svg")), matrix = (m) => hex(m.a, m.b, m.c, m.d);
  svg.innerHTML = '<path id="line"/><text font-size="10"><textPath href="#line">i</textPath></text>';
  const [line, text] = svg.children, draw = () => line.setAttribute("d", `M0 0 L${at(-90, 90)} ${at(-90, 90)}`);
  // CSS writes six digits. The rest of a large multiple has the last bits.
  const length = (x) => { box.style.width = `calc(1px * rem(${x}, 4096))`; return parseFloat(box.style.width.slice(5)); };
  const angle = (x) => { box.style.rotate = `calc(rem(${x}, 4096deg))`; return parseFloat(box.style.rotate.slice(5)); };
  const color = (x) => { box.style.color = x; return getComputedStyle(box).color; };
  const read = {
    sin: [1, 200, () => length(`sin(${at(-8, 8)}) * ${2 ** 56}`)],
    cos: [5, 200, () => length(`cos(${at(-4e9, 4e9)}) * ${2 ** 56}`)],
    tan: [6, 50, () => length(`tan(${at(-1.5, 1.5)}) * ${2 ** 53}`)],
    exp: [8, 400, () => length(`exp(${at(-3, 3)}) * ${2 ** 53}`)],
    hypot: [14, 40, () => length(`hypot(${at(-20, 20)}, ${at(-20, 20)}, ${at(-20, 20)}) * ${2 ** 49}`)],
    asin: [16, 40, () => angle(`asin(${at(-1, 1)}) * ${2 ** 48}`)],
    acos: [17, 40, () => angle(`acos(${at(-1, 1)}) * ${2 ** 47}`)],
    atan: [18, 40, () => angle(`atan(${at(-6, 6)}) * ${2 ** 47}`)],
    rotate: [50, 400, () => matrix(new DOMMatrix().rotate(at(-400, 400)))],
    skew: [55, 50, () => hex(new DOMMatrix().skewX(at(-89, 89)).c)],
    canvas: [58, 400, () => { canvas.resetTransform(); canvas.rotate(at(-8, 8)); return matrix(canvas.getTransform()); }],
    svg: [59, 100, () => matrix(svg.createSVGMatrix().rotate(at(-400, 400)))],
    line: [110, 400, () => { draw(); const p = line.getPointAtLength(line.getTotalLength() / 3); return hex(p.x, p.y); }],
    letters: [111, 400, () => { draw(); return hex(text.getRotationOfChar(0)); }],
    arc: [112, 400, () => { const flag = () => Math.round(at(0, 1)); line.setAttribute("d",
        `M0 0 A${at(9, 90)} ${at(9, 90)} ${at(0, 360)} ${flag()} ${flag()} ${at(-90, 90)} ${at(-90, 90)}`);
      const b = line.getBBox(); return hex(b.x, b.y, b.width, b.height); }],
    pointer: [64, 100, () => { const e = new PointerEvent("pointermove", { tiltX: Math.round(at(-89, 89)), tiltY: Math.round(at(-89, 89)) });
      return hex(e.altitudeAngle, e.azimuthAngle); }],
    hue: [75, 150, () => color(`lch(from lab(50 ${at(-90, 90)} ${at(-90, 90)}) l c rem(h * 4096, 1))`)],
    polar: [76, 150, () => color(`lab(from lch(50 ${at(1, 99)} ${at(0, 360)}) l rem(a * 16384, 1) rem(b * 16384, 1))`)],
    spaces: [74, 100, () => { const c = [0, 0, 0].map(() => Math.round(at(0, 255)) / 256).join(" ");
      return ["display-p3", "a98-rgb", "prophoto-rgb", "rec2020"].map((space) =>
        color(`color(from color(${space} ${c}) srgb rem(r * 16384, 1) rem(g * 16384, 1) rem(b * 16384, 1))`)); }],
  };
  for (const [name, [start, count, value]] of Object.entries(read)) {
    row = 88172645463325252n + BigInt(start); for (let i = 0; i < 9; i++) next();
    const text = new TextEncoder().encode(Array.from({ length: count }, value).join("\\n"));
    result[name] = [...new Uint8Array(await crypto.subtle.digest("SHA-256", text), 0, 4)].map((b) => b.toString(16).padStart(2, "0")).join("");
  }
  // Fingerprint Pro reads this one.
  box.style.width = "calc(1px * sin(66911823500 * (36781 / -0.55 * cos(-30780.497322536891))))"; result.known = box.style.width;
  // The power function of Windows does not give the nearest number here.
  result.power = color("color(from rgb(8 48 33) srgb-linear rem(r * 16384, 1) rem(g * 16384, 1) rem(b * 16384, 1))").slice(18, -1);
  result.architecture = (await navigator.userAgentData.getHighEntropyValues(["architecture"])).architecture;
  return result;
}"""
MATHEMATICS_OF = {
    "windows": {"known": "calc(-0.34202px)", "sin": "4e55e9a5", "cos": "fd6c5ec3", "tan": "f007be75", "exp": "1263560c", "hypot": "6aa68e71",
                "asin": "6f0835a9", "acos": "8c10d320", "atan": "41490b76", "rotate": "80166262", "skew": "644fdfe0", "canvas": "b481c7cc",
                "svg": "d75e1f66", "line": "32fbefdf", "letters": "212bb645", "arc": "01c8e6de", "pointer": "7261b51a", "hue": "ee91b516",
                "polar": "4737371e", "spaces": "0bc346d5", "power": "0.783966 0.259064 0.176239"},
    "macos": {"known": "calc(0.207912px)", "sin": "df1e77c1", "cos": "6991e278", "tan": "f7b1843a", "exp": "786c9821", "hypot": "6aa68e71",
              "asin": "f32cbe8b", "acos": "cb3549ed", "atan": "6487094d", "rotate": "ab00ea67", "skew": "902f2d8a", "canvas": "279eccbb",
              "svg": "1788a0d3", "line": "22206c02", "letters": "82a7abb1", "arc": "3a72620b", "pointer": "ea4f5767", "hue": "92075542",
              "polar": "9fbd56e7", "spaces": "fe2bf47b", "power": "0.783958 0.259064 0.17627"},
    "linux": {"known": "calc(0.207912px)", "sin": "a5280b71", "cos": "4d1d7781", "tan": "53b0d0c1", "exp": "786c9821", "hypot": "eb335cd7",
              "asin": "58b0f070", "acos": "c89adcab", "atan": "1c50a821", "rotate": "445ff2ec", "skew": "491f6977", "canvas": "cc10d3e2",
              "svg": "2b092349", "pointer": "1e6034e0", "polar": "ffa4b27a", "spaces": "f79c046a", "power": "0.783958 0.259064 0.17627"},
}
# The bits of a NaN that a page computes in every way it can, and of one that it wrote itself.
NAN = """async () => {
  const one = new Float64Array(1), bits = new BigUint64Array(one.buffer), hex = (v) => BigInt.asUintN(64, v).toString(16);
  const read = (v) => { one[0] = v; return hex(bits[0]); }, [I, zero, low] = ["Infinity", "0", "-1"].map(Number), r = {};
  const f = new Float32Array(1); f[0] = I; f[0] = f[0] - f[0]; r.architecture = new Uint8Array(f.buffer)[3].toString(16);
  Object.assign(r, {sub: read(I - I), div: read(zero / zero), mul: read(zero * I), mod: read(I % 2), sqrt: read(Math.sqrt(low)),
    pow: read(Math.pow(low, 0.5)), max: read(Math.max(NaN, I)), sum: read(I - I + 1), from: hex(new BigUint64Array(Float64Array.of(I - I).buffer)[0])});
  const view = new DataView(new ArrayBuffer(8)); view.setFloat64(0, I - I); r.view = hex(view.getBigUint64(0));
  const hot = new Function("a", "b", "out", "n", "for (let i = 0; i < n; i++) out[0] = a - b");
  for (let i = 0; i < 40; i++) hot(1, 2.5, one, 2e4);
  hot(I, I, one, 1); r.hot = hex(bits[0]);
  const constant = new Function("out", "n", "for (let i = 0; i < n; i++) out[0] = 0 * Infinity");
  for (let i = 0; i < 40; i++) constant(one, 2e4);
  r.constant = hex(bits[0]);
  const {f: wasm, g: negative} = (await WebAssembly.instantiate(new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0, 1, 7, 1, 96, 2, 124, 124, 1, 126, 3, 3, 2, 0, 0,
    7, 9, 2, 1, 102, 0, 0, 1, 103, 0, 1, 10, 20, 2, 8, 0, 32, 0, 32, 1, 161, 189, 11, 9, 0, 32, 0, 32, 1, 161, 154, 189, 11]))).instance.exports;
  r.wasm = hex(wasm(I, I)); for (let i = 0; i < 2e5; i++) wasm(1, i); r.wasmHot = hex(wasm(I, I));
  const other = {negative: read(-(I - I)), negativeWasm: hex(negative(I, I))};
  bits[0] = 0xfff8000000000000n; const own = one[0]; other.own = read(own);
  const {architecture} = await navigator.userAgentData.getHighEntropyValues(["architecture"]);
  return [architecture, r, other];
}"""
# What Chrome says about the hardware of a computer and is the same on every computer of a system.
HARDWARE = """async () => {
  const caps = await PublicKeyCredential.getClientCapabilities();
  return {
    authenticator: [await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable(),
      caps.userVerifyingPlatformAuthenticator, caps.passkeyPlatformAuthenticator],
    phone: caps.hybridTransport, bluetooth: navigator.bluetooth ? await navigator.bluetooth.getAvailability() : null,
    payment: [caps["extension:payment"], await PaymentRequest.securePaymentConfirmationAvailability(),
      await PaymentRequest.getSecurePaymentConfirmationCapabilities().then((c) => c.browserBoundKeyHardware, (e) => e.name)],
    barcodes: window.BarcodeDetector ? (await BarcodeDetector.getSupportedFormats()).join() : null,
    codes: window.BarcodeDetector ? (await new BarcodeDetector().detect(new ImageData(50, 50))).length : null,
  };
}"""
# Vector operations: relaxed ones, whose result WebAssembly leaves to the processor for some inputs, and NaN in vectors.
VECTORS = """async () => {
  const lanes = (T, ...v) => [0xfd, 0x0c, ...new Uint8Array(T.of(...v, ...Array(16 / T.BYTES_PER_ELEMENT - v.length).fill(v.at(-1))).buffer)];
  const F = Float32Array, D = Float64Array, B = Uint8Array, H = Int16Array, W = Uint32Array, op = (n) => [0xfd, n & 127 | 128, n >> 7], I = Infinity;
  const swap = [...lanes(F, 0, -0, NaN, 1), ...lanes(F, -0, 0, 1, NaN)], bytes = [...lanes(B, 128, 128, 127, 127), ...lanes(B, 128, 255, 127, 200)];
  const cases = {
    swizzle: [...lanes(B, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16), ...lanes(B, 0, 15, 16, 130), ...op(0x100)],
    truncate: [...lanes(F, 1e10, -1e10, NaN, 2.5), ...op(0x101)], unsigned: [...lanes(F, 1e10, -1, NaN, 3e9), ...op(0x102)],
    truncate64: [...lanes(D, 1e10, NaN), ...op(0x103)], unsigned64: [...lanes(D, 1e10, -1), ...op(0x104)],
    select8: [...lanes(W, 0xffffffff), ...lanes(W, 0), ...lanes(W, 0x0f8001f0), ...op(0x109)],
    select32: [...lanes(W, 0xffffffff), ...lanes(W, 0), ...lanes(W, 0x0f8001f0, 0x80000000), ...op(0x10b)],
    min: [...swap, ...op(0x10d)], max: [...swap, ...op(0x10e)], multiply: [...lanes(H, -32768), ...lanes(H, -32768), ...op(0x111)],
    dot: [...bytes, ...op(0x112)], dot4: [...bytes, ...lanes(W, 1), ...op(0x113)],
    sub: [...lanes(F, I, 1, -I, 0), ...lanes(F, I, 1, -I, 0), ...op(0xe5)], mul64: [...lanes(D, 0, I), ...lanes(D, I, 0), ...op(0xf2)],
    sqrt: [...lanes(F, -1, 4), ...op(0xe3)], strict: [...lanes(F, NaN, 1), ...lanes(F, 1, NaN), ...op(0xe8)],
  }, names = Object.keys(cases), leb = (n) => n > 127 ? [n & 127 | 128, ...leb(n >> 7)] : [n];
  const section = (id, items) => { const b = [...leb(items.length), ...items.flat()]; return [id, ...leb(b.length), ...b]; };
  const code = names.flatMap((k) => [0, 1, 2, 3].map((lane) => { const b = [0, ...cases[k], 0xfd, 0x1b, lane, 0x0b]; return [...leb(b.length), ...b]; }));
  const exported = code.map((_, i) => { const k = [...names[i >> 2] + (i & 3)]; return [k.length, ...k.map((c) => c.charCodeAt(0)), 0, ...leb(i)]; });
  const {exports} = (await WebAssembly.instantiate(new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0,
    ...section(1, [[96, 0, 1, 127]]), ...section(3, code.map(() => [0])), ...section(7, exported), ...section(10, code)]))).instance;
  const read = () => Object.fromEntries(names.map((k) => [k, [0, 1, 2, 3].map((lane) => (exports[k + lane]() >>> 0).toString(16)).join(" ")]));
  const cold = read(); for (let i = 0; i < 2e4; i++) for (const k in exports) exports[k]();
  const {architecture} = await navigator.userAgentData.getHighEntropyValues(["architecture"]);
  return [architecture, cold, read()];
}"""
# What stock Chrome 160 answers on a Mac with an Apple chip, and on an x86 processor (the dot products differ between those).
VECTOR_ANSWERS = {
    "swizzle": ("1001 0 0 0", "11001 0 0 0"),
    "truncate": ("7fffffff 80000000 0 2", "80000000 80000000 80000000 2"),
    "unsigned": ("ffffffff 0 0 b2d05e00", "ffffffff 0 0 b2d05e00"),
    "truncate64": ("7fffffff 0 0 0", "80000000 80000000 0 0"),
    "unsigned64": ("ffffffff 0 0 0", "ffffffff 0 0 0"),
    "select8": ("f8001f0 f8001f0 f8001f0 f8001f0", "ff00ff ff00ff ff00ff ff00ff"),
    "select32": ("f8001f0 80000000 80000000 80000000", "0 ffffffff ffffffff ffffffff"),
    "min": ("80000000 80000000 7fc00000 7fc00000", "80000000 0 3f800000 7fc00000"),
    "max": ("0 0 7fc00000 7fc00000", "80000000 0 3f800000 7fc00000"),
    "multiply": ("7fff7fff 7fff7fff 7fff7fff 7fff7fff", "80008000 80008000 80008000 80008000"),
    "dot": ("23394080 c870c870 c870c870 c870c870", None),
    "dot4": ("63ba ffff90e1 ffff90e1 ffff90e1", None),
    "sub": ("7fc00000 0 7fc00000 0", "ffc00000 0 ffc00000 0"),
    "mul64": ("0 7ff80000 0 7ff80000", "0 fff80000 0 fff80000"),
    "sqrt": ("7fc00000 40000000 40000000 40000000", "ffc00000 40000000 40000000 40000000"),
    "strict": ("7fc00000 7fc00000 7fc00000 7fc00000", "ffc00000 ffc00000 ffc00000 ffc00000"),
}
PICTURES = """async () => {
  const canvas = (draw, options) => {
    const c = Object.assign(document.createElement("canvas"), {width: 48, height: 32}).getContext("2d", {willReadFrequently: true, ...options});
    const noise = c.createImageData(48, 32);
    for (let i = 0, s = 99; i < noise.data.length; i++) noise.data[i] = (s = s * 48271 % 2147483647) & 255;
    c.putImageData(noise, 0, 0); draw(c); return c;
  };
  const other = canvas((c) => c.clearRect(20, 4, 9, 9)).canvas;
  const jxl = "/woHBwAViAYArAHZVBgAgAqVUcYNXs71fPmhw2LaxnWGttq2sIQx8YyDhQC0BgBYMVKbS8JUAaz/D0IM9nMnQPH/gSep/2E3fwBFHwH+evGlDcPnhG/CugC4GAFrkzCARaMAEP5Xig4MxnLXAGcdlSSGJC8uAA==";
  const file = await createImageBitmap(new Blob([Uint8Array.from(atob(jxl), (c) => c.charCodeAt(0))]), {colorSpaceConversion: "none"});
  const mode = (name) => (c) => { c.globalCompositeOperation = name; c.fillStyle = "rgba(190, 60, 30, 0.55)"; c.fillRect(5, 4, 38, 23); };
  const pictures = {
    image: (c) => c.drawImage(other, 5, 3),
    turned: (c) => { c.translate(24, 16); c.rotate(0.4); c.drawImage(other, -20, -15); },
    multiply: mode("multiply"),
    burn: mode("color-burn"),
    blur: (c) => { c.filter = "blur(2.5px)"; c.drawImage(other, 5, 3); },
    p3: (c) => { c.arc(24, 16, 13, 0, 7); c.fill(); },
    jxl: (c) => c.drawImage(file, 0, 0),
    gradient: (c) => {
      let s = 7; const colour = () => `oklch(${(s = s * 48271 % 2147483647) % 100}% ${s % 97 / 400} ${s % 359})`;
      for (let y = 0; y < 32; y++) {
        c.fillStyle = c.createLinearGradient(0, 0, 48, 0); c.fillStyle.addColorStop(0, colour()); c.fillStyle.addColorStop(1, colour());
        c.fillRect(0, y, 48, 1);
      }
    },
  };
  const {architecture} = await navigator.userAgentData.getHighEntropyValues(["architecture"]);
  return [architecture, Object.fromEntries(Object.entries(pictures).map(([name, draw]) => {
    let sum = -1;
    const options = {p3: {colorSpace: "display-p3"}, gradient: {colorType: "float16"}}[name];
    const {data} = canvas(draw, options).getImageData(0, 0, 48, 32, name === "gradient" ? {pixelFormat: "rgba-float16"} : {});
    for (const byte of new Uint8Array(data.buffer))
      for (let k = 0, x = sum ^= byte; k < 8; k++, x = sum) sum = x & 1 ? x >>> 1 ^ 0xedb88320 : x >>> 1;
    return [name, (~sum >>> 0).toString(16).padStart(8, "0")];
  }))];
}"""
# On ARM and on x86. Behind a color-burn is an estimate that x86 processors do not have in common.
PICTURES_OF = {
    "image": ("6125039d", "826fe85a"),
    "turned": ("ed908e23", "9f1c48ff"),
    "multiply": ("b4f57ccc", "8b6e228d"),
    "burn": ("dbf65493", None),
    "blur": ("b8e2808f", "139d49f3"),
    "p3": ("d2ecdca3", "c5652633"),
}
# These also depend on the C library of the system. That of Linux gives other gradients since glibc 2.41.
PICTURES_OF_SYSTEM = {
    "windows": {"jxl": ("f8a4df3b", "696a03a9"), "gradient": ("81affd8c", "81affd8c")},
    "macos": {"jxl": ("95fc2c53", "0432f0c1"), "gradient": ("097cb0ce", "097cb0ce")},
    "linux": {"jxl": ("95fc2c53", "0432f0c1"), "gradient": (None, None)},
}
WITHOUT_ALPHA = """() => {
  const canvas = Object.assign(document.createElement("canvas"), {width: 1, height: 1});
  const c = canvas.getContext("2d", {alpha: false, willReadFrequently: true});
  c.putImageData(new ImageData(new Uint8ClampedArray([200, 100, 50, 85]), 1, 1), 0, 0);
  return [...c.getImageData(0, 0, 1, 1).data];
}"""
SHADERS = """async () => {
  const hash = async (text) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)), 0, 8)]
    .map((b) => b.toString(16).padStart(2, "0")).join("");
  const gl = document.createElement("canvas").getContext("webgl2");
  if (!gl) return null;
  const read = [gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL)];
  for (const [type, source] of [["VERTEX_SHADER", `uniform mat4 m; in vec4 a; void main() { gl_PointSize = 3.0; gl_Position = m * a; }`],
      ["FRAGMENT_SHADER", `precision highp float; uniform sampler2D s; uniform int n; out vec4 o; void main() {
         o = texelFetchOffset(s, textureSize(s, 1), 0, ivec2(1, -1)); switch (n) { case 0: o.x += 1.0; case 1: o.y = pow(o.y, 2.0); } }`]]) {
    const shader = gl.createShader(gl[type]);
    gl.shaderSource(shader, "#version 300 es\\n" + source); gl.compileShader(shader);
    gl.shaderSource(shader, "not compiled");
    const text = gl.getExtension("WEBGL_debug_shaders").getTranslatedShaderSource(shader);
    read.push(text.startsWith("// INITIAL HLSL BEGIN"), await hash(text), gl.getShaderInfoLog(shader).includes("fall-through"));
  }
  const shader = gl.createShader(gl.FRAGMENT_SHADER);
  gl.shaderSource(shader, `#version 300 es
    precision highp float; uniform sampler2D s[${gl.getParameter(gl.MAX_TEXTURE_IMAGE_UNITS) + 1}]; out vec4 o; void main() { o = texture(s[0], vec2(0)); }`);
  gl.compileShader(shader);
  return [...read, gl.getShaderParameter(shader, gl.COMPILE_STATUS)];
}"""
PAGE = """<!doctype html><meta name="color-scheme" content="light dark"><body>
<p id=text style="font:16px Arial;width:400px;user-select:text">one two  three four</p><i id=colour>x</i>
<select id=list></select><input id=slider type=range>
<textarea id=area>abcdef</textarea><div id=rich contenteditable><b>one</b> two</div>
<div id=thin style="width:100px;height:50px;overflow:scroll;scrollbar-width:thin"></div>
<script>window.log = []; for (const t of ["mousedown", "mouseup", "contextmenu"]) addEventListener(t, (e) => log.push(t));</script>"""

LIGHT, DARK = ["rgb(16, 16, 16)", "rgb(25, 103, 210)", "rgb(255, 255, 255)"], ["rgb(238, 238, 238)", "rgb(153, 200, 255)", "rgb(59, 59, 59)"]
WINDOWS = {
    "image": True, "share": True, "thin": 10, "light": LIGHT, "dark": DARK, "forms": ["rgb(255, 255, 255)", "rgb(16, 16, 16)"], "word": 4, "backThenForward": [5, 8],
    "toTheStart": [5, 0], "direction": "forward", "bold": False, "deleted": "one three",
}
SYSTEMS = {
    "windows": WINDOWS,
    "linux": {**WINDOWS, "share": False, "forms": ["rgb(239, 239, 239)", "rgb(157, 150, 142)"], "word": 3, "backThenForward": [5, 7], "deleted": "one  three"},
    "macos": {
        "image": False, "share": True, "thin": 11, "forms": WINDOWS["forms"],
        "light": ["rgb(0, 95, 204)", "rgb(179, 215, 255)", "rgb(0, 0, 0)"], "dark": ["rgb(153, 200, 255)", *DARK[1:]],
        "word": 3, "backThenForward": [5, 5], "toTheStart": [0, 6], "direction": "none", "bold": True, "deleted": "one  three",
    },
}
# For each font: ascent, height of a line, 1ex and width of an <input>, at 1000 px. Then the smallest text.
NUMBERS = {
    "windows": {"plain": [953, 1312, 451, 11522], "typo": [727, 1115, 451, 11522], "low": [800, 1062, 451, 11522],
                "old": [953, 1312, 473, 11522], "smallest": 6},
    "linux": {"plain": [812, 1062, 451, 8045], "typo": [727, 1115, 451, 8045], "low": [812, 1062, 451, 8045],
              "old": [812, 1062, 485, 8045], "smallest": 6},
    "macos": {**{font: [812, 1062, 473, 10700] for font in ("plain", "typo", "low", "old")}, "smallest": 9},
}
# What a window has beside its page: the border and the toolbars, and the height of a popup's bars. The title bar
# of macOS is 4 px higher since macOS 26.
FRAMES = {"windows": ([16, 95], 74), "linux": ([0, 87], 35), "macos": ([0, 87], 63)}
# The first bytes of the SHA-256 of a vertex and a fragment shader as Chrome 160 translates them, by the family of the card:
# to HLSL, for Apple to Metal's language, and for the OpenGL cards of Linux to GLSL.
TRANSLATED = {
    "windows-d3d11-nvidia": ["1d2035701f11f115", "7cba63d7f4882dde"], "windows-d3d11-intel": ["99940d2e18cc2604", "6fc710be5c2868fa"],
    "windows-d3d11-qualcomm": ["99940d2e18cc2604", "4b9bce337b2572a9"], "macos-metal-apple": ["bb1f9f9000e0f135", "4d28ea38a094c954"],
    "linux-opengl-intel": ["cbf06214fcc9017d", "e79f79794515840b"], "linux-opengl-amd": ["cbf06214fcc9017d", "e79f79794515840b"],
}
# A box of 90 x 80 with both scroll bars in an SVG image: the grey (or red.blue) of the pixels across the upright bar at half
# its height, and down the bar. For a picture of the window, the pixels across its bar at this height.
BARS = """async ([shot, height]) => {
  const pixels = async (url) => {
    const image = new Image(); image.src = url; await image.decode();
    const canvas = document.createElement("canvas"), paint = canvas.getContext("2d");
    canvas.width = 90; canvas.height = 80; paint.imageSmoothingEnabled = false; paint.drawImage(image, 0, 0, 90, 80);
    const {data} = paint.getImageData(0, 0, 90, 80);
    return (x, y) => { const [red, , blue] = data.subarray((y * 90 + x) * 4); return red === blue ? red : `${red}.${blue}`; };
  };
  const run = (values) => values.reduce((runs, value) => {
    if (runs.at(-1)?.[0] === value) runs.at(-1)[1]++; else runs.push([value, 1]); return runs; }, []).map(([value, times]) => `${value}x${times}`).join(" ");
  const row = (at, y, from = 75) => run(Array.from({length: 90 - from}, (_, i) => at(from + i, y)));
  if (shot) return row(await pixels(shot), height);
  const r = {};
  for (const style of ["scrollbar-width:auto", "scrollbar-width:thin", "scrollbar-color:red blue", "color-scheme:dark"]) {
    const box = `<div xmlns="http://www.w3.org/1999/xhtml" style="width:90px;height:80px;overflow:scroll;${style}"><div style="width:200px;height:300px"></div></div>`;
    const at = await pixels("data:image/svg+xml," + encodeURIComponent(
      `<svg xmlns="http://www.w3.org/2000/svg" width="90" height="80"><foreignObject width="100%" height="100%">${box}</foreignObject></svg>`));
    r[style.split(":")[1]] = {across: row(at, 30, style.endsWith("thin") ? 80 : 75), down: run(Array.from({length: 80}, (_, y) => at(82, y)))};
  }
  return r;
}"""
MAC_BARS = {
    "auto": {"across": "232x1 250x13 237x1", "down": "250x1 197x1 193x16 197x1 250x60 237x1"},
    "thin": {"across": "250x9 237x1", "down": "245x1 212x1 197x1 193x10 197x1 212x1 245x1 250x63 237x1"},
    "red blue": {"across": "0.255x15", "down": "0.255x1 239.16x1 255.0x16 239.16x1 0.255x61"},
    "dark": {"across": "61x1 44x13 81x1", "down": "45x1 102x1 107x16 102x1 44x31 43x15 44x14 81x1"},
}
# The rows of the upper arrow: a triangle, or a letter of the font that Windows 11 has for it.
ARROW = lambda bars: sum(int(run.split("x")[1]) for run in bars["auto"]["down"].split("252x")[1].split()[1:])
FLUENT_ACROSS = {"auto": "252x3 139x9 252x3", "thin": "252x10", "red blue": "0.255x3 255.0x9 0.255x3", "dark": "44x3 159x9 44x3"}
HOST = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


@pytest.fixture(params=[*SYSTEMS, "google-chrome"])
def opened(request, binary, server, tmp_path):
    from playwright.sync_api import sync_playwright

    ours = request.param in SYSTEMS
    path = binary if ours else os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chrome")
    if not path:
        pytest.skip("Google Chrome is not installed (set CHROME_BIN)")
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=path, headless=True, no_viewport=True,
            args=harness.switches(harness.Launch(request.param, "42")) if ours else [],
            ignore_default_args=["--hide-scrollbars", "--disable-features"])
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        page.set_content(PAGE)
        yield request.param if ours else HOST, page
        context.close()


def test_a_page_reads_the_claimed_system(opened, record):
    system, page = opened
    record.update(page.evaluate(READ))
    assert record["light"] and {k: record[k] for k in SYSTEMS[system]} == SYSTEMS[system]


def test_a_date_before_1601_is_zeros_only_on_windows(opened, record):
    system, page = opened
    for year in ("1500", "1700"):
        page.route(f"**/{year}.html", lambda route, _, year=year: route.fulfill(
            headers={"last-modified": f"Mon, 01 Jan {year} 12:00:00 GMT"}, content_type="text/html", body="x"))
        page.goto(f"{page.url.rsplit('/', 1)[0]}/{year}.html")
        record[year] = page.evaluate("document.lastModified.slice(0, -9)")
    assert record["1500"] == ("00/00/0000" if system == "windows" else "01/01/1500")
    assert record["1700"] == "01/01/1700"


def test_a_scroll_bar_has_the_picture_of_the_claimed_system(opened, record):
    system, page = opened
    record["bars"] = bars = page.evaluate(BARS, [None, 0])
    page.set_content('<body style="margin:0;background:white"><div style="width:90px;height:80px;overflow:scroll"><p style="width:200px;height:300px;margin:0"></p></div>')
    shot = page.screenshot(clip={"x": 0, "y": 0, "width": 90, "height": 80})
    record["screen"] = page.evaluate(BARS, ["data:image/png;base64," + base64.b64encode(shot).decode(), 10 if system == "macos" else 24])  # in the thumb
    if system == "macos":
        assert bars == MAC_BARS
        assert record["screen"] == "232x1 250x3 193x8 250x2 237x1"
    else:
        assert {style: bar["across"] for style, bar in bars.items()} == FLUENT_ACROSS
        assert record["screen"] == "252x3 139x9 252x3"
        assert ARROW(bars) == 5 or system == "windows"


def test_a_scroll_bar_moves_its_box_as_on_the_claimed_system(opened, record):
    """A click on its last pixels, where only macOS has no arrow, and a drag of the thumb by 50 pixels."""
    system, page = opened
    page.set_content('<body style="margin:0"><div style="width:300px;height:300px;overflow:scroll"><p style="width:2000px;height:2000px;margin:0"></p></div>')

    def moved(*steps):
        for _ in range(20):  # the thread that scrolls knows a new box only after some frames
            for act, *of in steps:
                act(*of)
            end = page.evaluate("""async () => {
                const box = document.querySelector("div"), late = performance.now() + 400; let last, same = 0;
                while (same < 8 || (!last && performance.now() < late)) { same = box.scrollTop === last ? same + 1 : 0; last = box.scrollTop; await new Promise((done) => setTimeout(done, 25)); }
                box.scrollTop = 0; await new Promise((done) => requestAnimationFrame(() => setTimeout(done, 50)));
                return Math.round(last); }""")
            if end:
                return end

    mouse = page.mouse
    record["moves"] = moves = (moved((mouse.click, 292, 279)),
                               moved((mouse.move, 292, 27), (mouse.down,), *((mouse.move, 292, 27 + 10 * n) for n in range(1, 6)), (mouse.up,)))
    click, drag = (265, 349) if system == "macos" else (40, 401)
    assert moves[0] == click and abs(moves[1] - drag) < 5  # the thumb of macOS starts at a fraction of a pixel


def test_a_spelling_error_has_the_line_of_the_claimed_system(opened, record):
    """Dots on macOS, a wave elsewhere: in the picture of an SVG the colours that touch the line, and its rows."""
    system, page = opened
    record["colours"] = page.evaluate("""["::spelling-error", "::grammar-error"].map((of) => getComputedStyle(document.body, of).textDecorationColor)""")
    record["rows"], record["strong"] = page.evaluate("""async () => {
        const image = new Image(), canvas = new OffscreenCanvas(200, 40), context = canvas.getContext("2d", {willReadFrequently: true});
        image.src = "data:image/svg+xml," + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="200" height="40"><foreignObject width="200" height="40">
            <p xmlns="http://www.w3.org/1999/xhtml" style="margin:0;font:20px sans-serif;color:transparent;text-decoration:spelling-error">wwwwwwwwww</p></foreignObject></svg>`);
        await image.decode(); context.drawImage(image, 0, 0);
        const {data} = context.getImageData(0, 0, 200, 40), rows = new Set(); let strong = [0, 0, 0, 0];
        for (let i = 0; i < data.length; i += 4) if (data[i + 3]) { rows.add(Math.floor(i / 800)); if (data[i + 3] > strong[3]) strong = [...data.slice(i, i + 4)]; }
        return [rows.size, strong]; }""")
    mac = system == "macos"
    assert record["colours"] == (["rgba(255, 59, 48, 0.75)", "rgba(25, 175, 50, 0.75)"] if mac else ["rgb(255, 0, 0)", "rgb(192, 192, 192)"])
    assert record["rows"] == (2 if mac else 5) and (record["strong"][1] > 0) == mac


def test_the_time_in_a_message_is_written_as_on_the_claimed_system(opened, record):
    system, page = opened
    page.set_content('<input type="time" min="14:05" value="10:00">')
    record["message"] = message = page.evaluate("document.querySelector('input').validationMessage")
    assert f"2:05{chr(0x202f) if system == 'linux' else ' '}PM" in message


@pytest.mark.parametrize("system", ("windows", "macos", "linux"))
def test_the_messages_have_the_region_and_the_marks_of_the_claimed_system(server, binary, record, system):
    def messages(locale):
        return harness.read_page(server, binary, "messages.html", ["--fingerprint=41", f"--fingerprint-platform={system}", f"--fingerprint-locale={locale}"])["texts"]

    british, australian, egyptian = record["messages"] = [messages(locale) for locale in ("en-GB", "en-AU", "ar-EG")]
    assert "14:05" in british[0]
    assert (" 14:05 " if system == "linux" else " 2:05 ") in australian[0]  # the interface is British in both; Chrome on Linux knows no region
    assert [text.startswith(chr(0x200F)) for text in egyptian] == 3 * [system == "linux"]


def test_a_number_in_a_text_is_read_as_on_the_claimed_system(opened, record):
    """The C library of Windows reads a few numbers differently from the ones of macOS and Linux."""
    system, page = opened
    half = "1.00000000000000011102230246251565404236316680908203125"  # the point between 1 and the next number
    expected = {
        " 12.5abc": ([12, 12.5], [12, 12.5]),
        "4294967298": ([2, 4294967298], [2147483647, 4294967298]),
        "0." + 6000 * "0" + "1e6001": ([0, 1], [0, math.inf]),
        half + 800 * "0" + "1": ([1, 1.0000000000000002], [1, 1]),
        "0x1.fffffffffffffp-1023": ([0, 2.2250738585072014e-308], [0, 0]),
    }
    record["numbers"] = numbers = page.evaluate("""async (texts) => {
        const canvas = document.createElement("canvas"), numbers = [];
        canvas.getContext("2d");
        for (const text of texts) {
            const [track] = canvas.captureStream().getVideoTracks();
            await track.applyConstraints({mandatory: {maxWidth: text, maxAspectRatio: text}});
            const {width, aspectRatio} = track.getConstraints();
            numbers.push([width.max, aspectRatio.max]);
        }
        return numbers;
    }""", list(expected))
    assert numbers == [pair[system == "windows"] for pair in expected.values()]


def test_the_right_button_opens_the_menu_as_on_the_claimed_system(opened, record):
    system, page = opened
    page.mouse.click(300, 30, button="right")
    record["log"] = page.evaluate("log")
    assert record["log"].index("contextmenu") == (2 if system == "windows" else 1)


def test_the_menu_key_opens_the_menu_as_on_the_claimed_system(opened, record):
    system, page = opened
    page.set_content("""<script>window.log = []; addEventListener("contextmenu", (event) => { event.preventDefault(); log.push("menu"); });
        for (const type of ["keydown", "keyup"]) addEventListener(type, () => log.push(type));</script>""")
    page.keyboard.press("ContextMenu")
    page.wait_for_function("log.length > 2")
    record["log"] = page.evaluate("log")
    assert record["log"] == (["keydown", "keyup", "menu"] if system == "windows" else ["keydown", "menu", "keyup"])


def test_the_middle_button_scrolls_on_windows_only(opened, record):
    system, page = opened
    page.set_content("""<div style="height:9000px">x</div><script>window.log = [];
        for (const type of ["mousedown", "mouseup", "auxclick"]) addEventListener(type, (event) => log.push(type));</script>""")
    page.mouse.click(200, 200, button="middle")
    page.mouse.move(200, 350)
    page.wait_for_function("scrollY > 0 || log.length > 2")
    record.update(page.evaluate("({log, scrolled: scrollY > 0})"))
    scrolls = system == "windows"
    assert record["scrolled"] == scrolls and record["log"] == ["mousedown", "mouseup", *([] if scrolls else ["auxclick"])]


@pytest.mark.parametrize("system", SYSTEMS)
def test_a_link_that_no_program_opens_takes_the_focus_on_linux_only(binary, server, record, system):
    # Without a debugger, which would hold the focus.
    if system == "linux" != HOST:
        pytest.skip("a Linux profile has no such dialog on Windows and macOS")
    record.update(harness.read_page(server, binary, "link-type.html", harness.switches(harness.Launch(system, "42"))))
    dialog = system == "linux"
    assert record == {"before": True, "after": not dialog, "log": ["blur"] if dialog else []}


def test_a_double_click_takes_the_space_on_windows_only(opened, record):
    system, page = opened
    box = page.locator("#text").bounding_box()
    page.mouse.dblclick(box["x"] + 5, box["y"] + 8)
    record["text"] = page.evaluate("String(getSelection())")
    assert record["text"] == ("one " if system == "windows" else "one")


def test_aac_is_encoded_where_the_claimed_system_does(opened, record):
    system, page = opened
    record["aac"] = page.evaluate(AAC)
    if system == "linux":
        assert record["aac"] == [False, False, False]
        return
    assert record["aac"] == [True, system == "macos", True]
    record["sound"] = sound = page.evaluate(AAC_SOUND)
    assert sound["played"] > 0.1
    if HOST in ("linux", system):  # elsewhere the encoder of the host has its own silence
        assert sound["chunks"] == (33 if system == "macos" else 30)
        assert sound["times"] == [0, 21333, 42666] and sound["description"] == [0x11, 0x88]
        assert 0 <= sound["silence"] - (2112 if system == "macos" else 0) < 10


def test_the_hardware_is_what_every_computer_of_the_claimed_system_has(opened, record, request):
    system, page = opened
    record.update(page.evaluate(HARDWARE))
    stock = request.node.callspec.params["opened"] == "google-chrome"
    if system == "macos":
        assert record["barcodes"] == "aztec,code_128,code_39,code_93,data_matrix,ean_13,ean_8,itf,pdf417,qr_code,upc_e" and record["codes"] == 0
        if not stock:  # a virtual Mac may have no Bluetooth and no Secure Enclave
            assert record["authenticator"] == [True, True, True] and record["phone"] and record["bluetooth"]
            assert record["payment"] == [True, "available", True]
    elif system == "linux":
        assert record["authenticator"][:2] == [False, False] and record["bluetooth"] is None and record["barcodes"] is None
        assert record["payment"] == [False, "unavailable-feature-not-enabled", "NotSupportedError"]
    else:
        available, *_ = record["authenticator"]  # Windows Hello, if the user has set it up
        assert record["payment"][:2] == [True, "available" if available else "unavailable-no-user-verifying-platform-authenticator"]
        assert record["barcodes"] is None and (HOST == "windows" or record["payment"][2])


def test_the_numbers_of_a_font_are_those_of_the_claimed_system(opened, record):
    system, page = opened

    def font(**fields):
        data = bytearray(FONT)
        table = int.from_bytes(data[data.index(b"OS/2") + 8:][:4], "big")
        for name, value in fields.items():
            struct.pack_into(">h", data, table + OS2[name], value)
        return base64.b64encode(data).decode()

    record.update(page.evaluate(METRICS, {
        "plain": font(), "typo": font(fsSelection=1 << 7), "low": font(usWinAscent=800, usWinDescent=200), "old": font(sxHeight=0)}))
    # "old" has no x-height, so that is measured on the letter, which only FreeType draws as on Linux.
    names = NUMBERS[system].keys() - ({"old"} if system == "linux" and HOST != "linux" else set())
    assert record["plain"] and {k: record[k] for k in names} == {k: NUMBERS[system][k] for k in names}


def test_powers_have_the_last_bits_of_the_claimed_system(opened, record):
    system, page = opened
    record["powers"] = page.evaluate(POWERS)
    assert record["powers"] == {"windows": "908dd1095250785a", "macos": "08fdc9ab0e718319", "linux": "76e7b46ada539c47"}[system]


def test_css_and_geometry_have_the_last_bits_of_the_claimed_system(opened, record):
    system, page = opened
    record.update(page.evaluate(MATHEMATICS))
    if record["architecture"] == "x86" and system == "macos":
        pytest.skip("an Intel Mac has other functions, and no profile claims one")
    assert {k: record[k] for k in MATHEMATICS_OF[system]} == MATHEMATICS_OF[system]


def test_a_computed_nan_has_the_sign_of_the_claimed_processor(opened, record):
    _, page = opened
    record["bits"] = architecture, computed, other = page.evaluate(NAN)
    arm, x86 = "7ff8000000000000", "fff8000000000000"
    assert architecture in ("arm", "x86")
    assert computed.pop("architecture") == ("7f" if architecture == "arm" else "ff")
    assert set(computed.values()) == {arm if architecture == "arm" else x86}, computed
    assert other == {"negative": x86 if architecture == "arm" else arm, "negativeWasm": x86 if architecture == "arm" else arm, "own": x86}


def test_vector_operations_answer_as_on_the_claimed_processor(opened, record):
    _, page = opened
    architecture, first, later = page.evaluate(VECTORS)
    record.update({"architecture": architecture, "first": first, "later": later})
    expected = {name: answers[architecture != "arm"] for name, answers in VECTOR_ANSWERS.items()}
    known = {name: value for name, value in expected.items() if value}
    assert {name: first[name] for name in known} == {name: later[name] for name in known} == known


def test_a_canvas_has_the_rounding_of_the_claimed_processor(opened, record):
    system, page = opened
    record["architecture"], record["pictures"] = architecture, pictures = page.evaluate(PICTURES)
    expected = {name: values[architecture != "arm"] for name, values in {**PICTURES_OF, **PICTURES_OF_SYSTEM[system]}.items()}
    known = {name: value for name, value in expected.items() if value}
    assert {name: pictures[name] for name in known} == known


@pytest.mark.skipif(HOST == "windows", reason="needs GPU compositing, which the Windows test computers do not have")
@pytest.mark.parametrize("system", SYSTEMS)
def test_a_canvas_without_alpha_answers_as_on_the_claimed_system(binary, server, tmp_path, record, system):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True,
            args=[*harness.switches(harness.Launch(system, "42")), *(["--use-angle=swiftshader"] if HOST == "linux" else [])])
        context.pages[0].goto(f"{server.origin}/frame.html")
        record["pixel"] = context.pages[0].evaluate(WITHOUT_ALPHA)
        context.close()
    assert record["pixel"] == ([200, 100, 50, 85] if system == "macos" else [255, 255, 150, 85])


@pytest.mark.parametrize("card", TRANSLATED)
def test_a_translated_shader_is_the_one_of_the_claimed_card(binary, server, tmp_path, record, card):
    from playwright.sync_api import sync_playwright

    system, _, maker = card.split("-")
    if system == HOST == "windows":
        pytest.skip("Direct3D shows its own text, for the card of the computer")
    families = [family["key"]["anchor"] for family in json.loads((harness.TABLES / "gpu_identity_v2.json").read_text())["option_sets"]]
    family = next(name for name in families if name.startswith(card))
    launch = harness.Launch(system, "42", args=[f"--fingerprint-anchor={family}"])
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True, args=harness.switches(launch))
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        record["read"] = page.evaluate(SHADERS)
        context.close()
    if not record["read"] and HOST == "windows":
        pytest.skip("this computer has no WebGL")  # A server without a display.
    renderer, *read = record["read"]
    (vertex, fragment), hlsl = TRANSLATED[card], system == "windows"
    # Of a shader with too many textures, OpenGL refuses to compile it, and the others to link its program.
    assert maker in renderer.lower() and read == [hlsl, vertex, False, hlsl, fragment, hlsl, "opengl" not in card]


def new_title_bar(page) -> int:
    version = page.evaluate("navigator.userAgentData.getHighEntropyValues(['platformVersion']).then((v) => v.platformVersion)")
    return 4 if int(version.split(".")[0]) >= 26 else 0


def reads(record, view, *expected):
    name = f"{len(record)}"
    for _ in range(50):
        record[name] = view.evaluate("[screenX, screenY, outerWidth, outerHeight, innerWidth, innerHeight]")
        if record[name] == [*expected]:
            break
        view.wait_for_timeout(100)
    assert record[name] == [*expected]


def test_a_window_has_the_frame_of_the_claimed_system(opened, record):
    system, page = opened
    if harness.NO_DESKTOP:
        pytest.skip("the windows of this session do not have the frame of real ones")
    (width, height), popup_height = FRAMES[system]
    page_width, page_height = 500, 349  # Chrome makes the page of a popup one pixel lower than asked
    if system == "macos":
        popup_height += new_title_bar(page)
    resized_height = popup_height
    scaled = page.evaluate("devicePixelRatio") == 1.25 and system == "windows"
    if scaled:
        # The screen of the profile on a Mac. The page of a popup is larger than asked on Windows at this scale.
        (width, height), page_width, resized_height = [14, 94], 504, 72
    cdp = page.context.new_cdp_session(page)
    window = cdp.send("Browser.getWindowForTarget")["windowId"]
    cdp.send("Browser.setWindowBounds", {"windowId": window, "bounds": {"left": 60, "top": 40, "width": 700, "height": 500}})
    with page.expect_popup() as opening:
        page.evaluate("() => void open('frame.html', '', 'popup,width=500,height=350,left=120,top=60')")
    popup = opening.value

    if scaled:  # The toolbar has the whole pixels of this computer: some Macs give a new popup 71 and not the 72 of Windows.
        for _ in range(50):
            if (popup_height := popup.evaluate("outerHeight - innerHeight")) in (71, 72):
                break
            popup.wait_for_timeout(100)
        page_height = 431 - popup_height
    reads(record, page, 60, 40, 700, 500, 700 - width, 500 - height)
    reads(record, popup, 120, 60, page_width + width, page_height + popup_height, page_width, page_height)
    popup.evaluate("moveTo(150, 80)")
    reads(record, popup, 150, 80, page_width + width, page_height + popup_height, page_width, page_height)
    popup.evaluate("resizeTo(600, 480)")
    reads(record, popup, 150, 80, 600, 480, 600 - width, 480 - resized_height)
    popup.evaluate("moveTo(0, 0); resizeTo(9999, 9999)")  # it fills the display, but is not maximized
    for _ in range(50):
        popup.wait_for_timeout(100)
        size = record["filled"] = popup.evaluate("[outerWidth, outerHeight, innerWidth, innerHeight]")
        if size[0] > 600 and [size[0] - size[2], size[1] - size[3]] == [width, resized_height]:
            break
    assert size[0] > 600 and [size[0] - size[2], size[1] - size[3]] == [width, resized_height]


@pytest.mark.skipif(HOST == "windows", reason="a Windows profile has the real frame there")
def test_the_first_window_fills_the_claimed_work_area(server, binary, record):
    """Also where a menu bar or a window manager moves it: a page read a window larger than its screen (0230)."""
    launch = harness.Launch("windows", "42", headed=True, args=["--fingerprint-screen-width=800", "--fingerprint-screen-height=600"])
    screen = record["screen"] = harness.run_probe(server, binary, launch).values["page"]["screen"]
    assert [screen[name] for name in ("outerWidth", "outerHeight", "innerWidth")] == [
        screen[name] for name in ("availWidth", "availHeight", "availWidth")]


@pytest.mark.skipif(HOST != "linux", reason="the browser draws the border of its window only there")
def test_a_window_as_large_as_its_display_has_a_frame(server, binary, record):
    """It is not maximized. A window manager that tiles makes such windows."""
    launch = harness.Launch("windows", "42", headed=True, args=[
        "--fingerprint-screen-width=3840", "--fingerprint-screen-height=2160", "--window-size=3840,2160"])
    screen = record["screen"] = harness.run_probe(server, binary, launch).values["page"]["screen"]
    assert screen["outerWidth"] - screen["innerWidth"] == 16


def test_a_picture_in_picture_window_fits_the_claimed_computer(opened, record):
    """Its page gets the size that it asks for, the next one the size of the last, and no window more than a quarter of the screen (0253)."""
    system, page = opened
    if harness.NO_DESKTOP:
        pytest.skip("the windows of this session do not have the frame of real ones")
    record["screen"] = page.evaluate("[screen.width, screen.height, devicePixelRatio]")
    for name, step in (("asked", "await ask({width: 320, height: 240})"), ("next", "await ask()"), ("largest", "pip.resizeTo(9999, 9999)")):
        record[name] = page.evaluate("""async () => {
            const wait = (ms) => new Promise((done) => setTimeout(done, ms));
            const ask = async (size) => { globalThis.pip?.close(); await wait(300); globalThis.pip = await documentPictureInPicture.requestWindow(size); };
            STEP; await wait(700);
            return [pip.outerWidth, pip.outerHeight, pip.innerWidth, pip.innerHeight];
        }""".replace("STEP", step))
    width, height, ratio = record["screen"]
    frame, inside = [16, 42] if system == "windows" else [0, 34], [320, 240]
    if system == HOST == "linux":
        # Chrome's own window: a border of 4 pixels without a compositor, and a shadow that it counts into the size with one.
        frame, inside = {328: ([8, 38], inside), 352: (frame, [352, 282])}.get(record["asked"][0], (frame, inside))
    off = 0 if ratio == 1 else 3  # the pixels of this computer
    for size in (record["asked"], record["next"]):
        assert all(abs(seen - expected) <= off for seen, expected in zip(size, [inside[0] + frame[0], inside[1] + frame[1], *inside])), size
    assert record["largest"][0] * record["largest"][1] <= width * height / 4 * 1.01


@pytest.mark.skipif(HOST == "windows" or harness.NO_DESKTOP, reason="a headless window on Windows does not have the frame of a real one")
@pytest.mark.parametrize("system", SYSTEMS)
def test_the_frame_at_200_percent(binary, server, tmp_path, record, system):
    """The border of Windows is 13 pixels there, 6.5 of a page's: stock has 6 of them below the page."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True, no_viewport=True,
            args=[*harness.switches(harness.Launch(system, "42")), "--window-size=900,700", "--force-device-scale-factor=2"])
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        with page.expect_popup() as opening:
            page.evaluate("() => void open('frame.html', '', 'popup,width=500,height=350,left=120,top=60')")
        frame = "[outerWidth - innerWidth, outerHeight - innerHeight]"
        for name, view in (("window", page), ("popup", opening.value)):
            view.wait_for_function("outerWidth > 0 && innerWidth > 0")
            view.wait_for_timeout(500)
            record[name] = view.evaluate(frame)
        title_bar = new_title_bar(page) if system == "macos" else 0
        context.close()
    assert (record["window"], record["popup"]) == {
        "windows": ([13, 93], [13, 70]), "macos": ([0, 87], [0, 63 + title_bar]), "linux": ([0, 87], [0, 35])}[system]


@pytest.mark.skipif(harness.NO_DESKTOP, reason="the windows of this session do not have the frame of real ones")
@pytest.mark.parametrize("system", SYSTEMS)
def test_the_page_of_a_popup_at_150_percent(binary, server, tmp_path, record, system):
    """It is larger than asked on Windows, where Chrome counts the pixels of the frame as DIP (0230)."""
    from playwright.sync_api import sync_playwright

    scale = "--force-device-scale-factor=1.5" if HOST == "windows" else "--fingerprint-pixel-ratio=1.5"
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True, no_viewport=True,
            args=[*harness.switches(harness.Launch(system, "42")), scale, "--screen-info={1920x1200}"])
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        with page.expect_popup() as opening:
            page.evaluate("() => void open('frame.html', '', 'popup,width=420,height=310')")
        opening.value.wait_for_function("outerWidth > 0 && innerWidth > 0")
        opening.value.wait_for_timeout(500)
        record["page"] = opening.value.evaluate("[innerWidth, innerHeight]")
        context.close()
    assert record["page"] == ([428, 328] if system == "windows" else [420, 309])


@pytest.mark.parametrize("system", SYSTEMS)
def test_the_size_switches_hold_for_the_first_window(binary, server, tmp_path, record, system):
    """A launcher gives a profile its window with them. A pop-up has the size its page asks for."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True, no_viewport=True,
            args=[*harness.switches(harness.Launch(system, "42")), "--window-size=800,500", "--window-position=60,60",
                  "--force-device-scale-factor=1", "--screen-info={1600x900}"])  # a Mac moves windows that leave the screen
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        with page.expect_popup() as opening:
            page.evaluate("() => void open('frame.html', '', 'popup,width=420,height=320')")
        popup = opening.value
        with context.expect_page() as opening:
            context.new_cdp_session(page).send("Target.createTarget", {"url": f"{server.origin}/frame.html", "newWindow": True})
        for name, view in (("first", page), ("popup", popup), ("second", opening.value)):
            view.wait_for_function("outerWidth > 0 && innerWidth > 0")
            view.wait_for_timeout(500)
            record[name] = view.evaluate("[screenX, screenY, outerWidth, outerHeight, innerWidth, innerHeight]")
        context.close()
    step = 22 if system == "macos" else 10  # from one window to the next
    assert record["first"][:4] == [60, 60, 800, 500]
    assert record["popup"][4:] == [420, 319]  # Chrome makes the page one pixel lower than asked.
    assert record["second"][:4] == [60 + step, 60 + step, 800, 500]


@pytest.fixture
def wayland():
    """A Wayland desktop with two monitors side by side, as the environment in which a browser finds it."""
    runtime = tempfile.mkdtemp(prefix="wayland-")
    config = Path(runtime) / "config"
    config.write_text('output HEADLESS-1 resolution 1920x1080 position 0 0\noutput HEADLESS-2 resolution 1920x1080 position 1920 0\n'
                      'for_window [app_id=".*"] floating enable\nxwayland disable\n')
    env = {name: value for name, value in os.environ.items() if name not in ("DISPLAY", "WAYLAND_DISPLAY", "SWAYSOCK")}
    env.update(XDG_RUNTIME_DIR=runtime, WLR_BACKENDS="headless", WLR_HEADLESS_OUTPUTS="2", WLR_LIBINPUT_NO_DEVICES="1", WLR_RENDERER="pixman")
    desktop = subprocess.Popen(["sway", "-c", str(config)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 15
        while not ((names := [path.name for path in Path(runtime).glob("wayland-*") if path.suffix != ".lock"])
                   and (sockets := list(Path(runtime).glob("sway-ipc.*.sock")))):
            assert desktop.poll() is None and time.monotonic() < deadline, "sway did not start"
            time.sleep(0.1)
        yield {**env, "WAYLAND_DISPLAY": names[0], "SWAYSOCK": str(sockets[0])}
    finally:
        desktop.terminate()
        desktop.wait(10)
        shutil.rmtree(runtime, ignore_errors=True)


@pytest.mark.skipif(not shutil.which("sway"), reason="starts a Wayland desktop (sway)")
@pytest.mark.parametrize("system", SYSTEMS)
def test_a_window_has_a_place_under_wayland(binary, server, tmp_path, record, system, wayland):
    """No Wayland desktop tells a program where its windows are, and Chrome on Linux says 0,0 (0297). Nor does it
    tell about its bars: there the whole screen is free (0202)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=False, no_viewport=True, env=wayland,
            args=[*harness.switches(harness.Launch(system, "42")), "--ozone-platform=wayland", "--test-type",
                  "--window-size=900,600", "--window-position=120,60", "--force-device-scale-factor=1"])
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        record["bars"] = page.evaluate("[screen.availLeft, screen.availTop, screen.width - screen.availWidth, screen.height - screen.availHeight]")
        assert any(record["bars"]) == (system != "linux"), record["bars"]
        with page.expect_popup() as opening:
            page.evaluate("() => void open('frame.html', '', 'popup,width=500,height=350,left=300,top=200')")
        popup = opening.value
        (width, height), popup_height = FRAMES[system]
        if system == "macos":
            popup_height += new_title_bar(page)
        if system == "linux":  # A window with the shadow that Chrome draws, as stock.
            # Stock too reads the place it asked for the pop-up until the desktop next answers.
            popup.evaluate("resizeTo(600, 480)")
            reads(record, page, 0, 0, 900, 600, 868, 471)
            popup.wait_for_function("outerWidth == 600 && outerHeight == 480 && innerWidth == 600 && innerHeight == 445")
        else:
            reads(record, page, 120, 60, 900, 600, 900 - width, 600 - height)
            reads(record, popup, 300, 200, 500 + width, 349 + popup_height, 500, 349)
            popup.evaluate("moveTo(500, 260)")
            reads(record, popup, 500, 260, 500 + width, 349 + popup_height, 500, 349)
            popup.evaluate("resizeTo(600, 480)")
            reads(record, popup, 500, 260, 600, 480, 600 - width, 480 - popup_height)
        context.close()


@pytest.mark.skipif(not shutil.which("swaymsg"), reason="starts a Wayland desktop (sway)")
@pytest.mark.parametrize("system", ["macos", "windows"])
def test_a_window_is_on_the_monitor_its_page_reads_under_wayland(binary, server, tmp_path, record, system, wayland):
    """A desktop moves a window to another monitor and tells its program only which one that is. Full screen was at 0,0
    on every monitor: Chrome drew its notice outside of the second one, missed it and left full screen after 1.5 seconds."""
    from playwright.sync_api import sync_playwright

    read = "[[screenX, screenY, outerWidth, outerHeight], [screen.availLeft, screen.availTop, screen.availWidth, screen.availHeight]]"
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=False, no_viewport=True, env=wayland,
            args=[*harness.switches(harness.Launch(system, "42")), "--ozone-platform=wayland", "--test-type",
                  "--window-size=900,600", "--window-position=120,60", "--force-device-scale-factor=1"])
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        page.wait_for_function("screenX == 120")
        (x, y, *size), (left, top, *area) = record["first"] = page.evaluate(read)
        subprocess.run(["swaymsg", '[app_id=".*"] move container to output HEADLESS-2'], env=wayland, check=True, stdout=subprocess.DEVNULL)
        page.wait_for_function("screen.availLeft >= 1920")
        record["second"] = page.evaluate(read)
        with page.expect_popup() as opening:  # The desktop puts it on the first monitor.
            page.evaluate("() => void open('frame.html', '', `popup,width=500,height=350,left=${screenX + 200},top=200`)")
        opening.value.wait_for_timeout(1000)
        record["popup"] = opening.value.evaluate(read)
        opening.value.close()
        cdp = context.new_cdp_session(page)
        window = cdp.send("Browser.getWindowForTarget")["windowId"]
        cdp.send("Browser.setWindowBounds", {"windowId": window, "bounds": {"windowState": "fullscreen"}})
        page.wait_for_function("innerHeight > 900")
        page.wait_for_timeout(2500)
        record["full"] = page.evaluate(read)
        cdp.send("Browser.setWindowBounds", {"windowId": window, "bounds": {"windowState": "normal"}})
        page.wait_for_function("innerHeight < 900")
        for _ in range(8):  # Every Chrome misses the desktop's key in the moment after it left full screen.
            subprocess.run(["swaymsg", '[app_id=".*"] fullscreen toggle'], env=wayland, check=True, stdout=subprocess.DEVNULL)
            page.wait_for_timeout(700)
            if page.evaluate("innerHeight > 900"):
                break
        record["by the desktop"] = page.evaluate(read)
        context.close()
    assert record["second"] == [[x + 1920, y, *size], [left + 1920, top, *area]]
    (x, _, width, _), (left, _, free, _) = record["popup"]
    assert left <= x and x + width <= left + free
    assert record["full"][0][:2] == [1920, 0] and record["full"][0][3] > 900
    assert record["by the desktop"][0] == [1920, 0, 1920, 1080]


@pytest.mark.parametrize("system", SYSTEMS)
def test_the_first_script_sees_the_window_or_nothing(binary, server, tmp_path, record, system):
    """The place of the window can come a moment after the first script. Until then every Chrome says 0."""
    from playwright.sync_api import sync_playwright

    record["seen"] = []
    with sync_playwright() as playwright:
        for start in range(4):
            context = playwright.chromium.launch_persistent_context(
                str(tmp_path / str(start)), executable_path=binary, headless=True, no_viewport=True,
                args=[*harness.switches(harness.Launch(system, "42")), "--window-size=900,700"])
            page = context.pages[0]
            page.goto(f"{server.origin}/window-size.html")
            page.wait_for_function("outerWidth > 0 && outerWidth < 1000")
            record["seen"].append(page.evaluate("[first, [outerWidth, outerHeight, screenX, screenY]]"))
            context.close()
    assert all(first in ([0, 0, 0, 0], last) for first, last in record["seen"])


def test_the_command_key_is_the_one_of_the_claimed_system(opened, record):
    system, page = opened
    mac = system == "macos"
    record["made"] = page.evaluate("""() => ["ctrlKey", "metaKey"].map((k) => {
        const e = new KeyboardEvent("x", { [k]: true }); return [e.ctrlKey, e.metaKey, e.getModifierState("Accel")]; })""")
    assert record["made"] == [[True, False, not mac], [False, True, mac]]

    page.evaluate("""() => { window.keys = []; for (const t of ["keydown", "keypress", "keyup", "click"]) addEventListener(t, (e) => {
        keys.push([t, e.key, e.code, e.keyCode, e.ctrlKey, e.metaKey, e.getModifierState("Accel"), e.getModifierState(mac ? "Meta" : "Control")]);
    }); }""".replace("mac", str(mac).lower()))
    here, code = ("Meta", 91) if HOST == "macos" else ("Control", 17)
    cdp, held = page.context.new_cdp_session(page), {"modifiers": 4 if HOST == "macos" else 2}
    press = {**held, "key": here, "code": f"{here}Left", "windowsVirtualKeyCode": code}
    enter = {**held, "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13, "text": "\r"}
    letter = {"modifiers": held["modifiers"] | 8, "key": "Z", "code": "KeyZ", "windowsVirtualKeyCode": 90}
    for event in ({"type": "rawKeyDown", **press}, {"type": "rawKeyDown", "autoRepeat": True, **press}, {"type": "rawKeyDown", **letter},
                  {"type": "keyUp", **letter}, {"type": "keyDown", **enter}, {"type": "keyUp", **press, "modifiers": 0}):
        cdp.send("Input.dispatchKeyEvent", event)
    for kind in ("mousePressed", "mouseReleased"):
        cdp.send("Input.dispatchMouseEvent", {**held, "type": kind, "x": 300, "y": 30, "button": "left", "clickCount": 1})
    record["keys"] = page.evaluate("keys")
    key = ["Meta", "MetaLeft", 91] if mac else ["Control", "ControlLeft", 17]
    down, letter = [not mac, mac, True, True], ["z" if mac and HOST != "macos" else "Z", "KeyZ", 90]
    repeats = [] if mac and HOST != "macos" else [["keydown", *key, *down]]
    keypress = [] if mac and HOST != "macos" else [["keypress", "Enter", "Enter", 13, *down]]  # a real Mac's come from the system
    assert record["keys"] == [
        ["keydown", *key, *down], *repeats, ["keydown", *letter, *down], ["keyup", *letter, *down], ["keydown", "Enter", "Enter", 13, *down],
        *keypress, ["keyup", *key, False, False, False, False], ["click", None, None, None, *down]]

    # A browser's event that a script dispatches again is not trusted, but has the keys it had.
    page.evaluate("""() => { let last; addEventListener("click", (e) => last = e, { once: true }); window.again = () => {
        const read = () => [last.ctrlKey, last.metaKey]; const before = read(); dispatchEvent(last); return [before, read(), last.isTrusted]; }; }""")
    for kind in ("mousePressed", "mouseReleased"):
        cdp.send("Input.dispatchMouseEvent", {**held, "type": kind, "x": 300, "y": 30, "button": "left", "clickCount": 1})
    record["again"] = page.evaluate("again()")
    assert record["again"] == [down[:2], down[:2], False]


@pytest.mark.skipif(HOST != "linux", reason="Windows and macOS have another number for the key")
def test_alt_gr_is_the_one_of_the_claimed_system(opened, record):
    """macOS has no such key: the third sign of a key is typed with Option there."""
    system, page = opened
    page.evaluate("() => addEventListener('keydown', (e) => { window.pressed = [e.key, e.code, e.keyCode]; })")
    page.context.new_cdp_session(page).send("Input.dispatchKeyEvent", {
        "type": "rawKeyDown", "key": "AltGraph", "code": "AltRight", "windowsVirtualKeyCode": 225, "location": 2})
    record["pressed"] = page.evaluate("pressed")
    assert record["pressed"] == ["Alt" if system == "macos" else "AltGraph", "AltRight", 225 if system == "linux" else 18]


@pytest.mark.skipif(HOST == "macos", reason="Playwright sends no editing commands of macOS to a browser of another system")
def test_a_shortcut_of_a_script_does_what_it_does_on_this_computer(opened, record):
    """Playwright adds the editing command of macOS to each key where the user agent is a Mac's (patch 0237)."""
    system, page = opened
    page.evaluate("""() => { document.body.insertAdjacentHTML("afterbegin", "<input id=shortcut value='one two'>");
        shortcut.focus(); shortcut.setSelectionRange(5, 5); }""")
    selection = "[shortcut.selectionStart, shortcut.selectionEnd]"
    page.keyboard.press("Control+A")
    record["Control+A"] = page.evaluate(selection)
    assert record["Control+A"] == [0, 7]
    page.evaluate("shortcut.setSelectionRange(7, 7)")
    page.keyboard.press("Control+Backspace")
    record["Control+Backspace"] = page.evaluate("shortcut.value")
    assert record["Control+Backspace"] == "one "
    if system == "macos":
        page.keyboard.press("Meta+A")
        record["Meta+A"] = page.evaluate(selection)
        assert record["Meta+A"] == [0, 4]


@pytest.mark.skipif(not (HOST == "linux" and os.environ.get("DISPLAY") and shutil.which("xdotool")), reason="turns the wheel of an X display")
@pytest.mark.parametrize("system", SYSTEMS)
def test_a_notch_of_the_wheel_is_the_one_of_the_claimed_system(binary, server, tmp_path, record, system):
    from playwright.sync_api import sync_playwright

    def turn(*command):
        subprocess.run(["xdotool", *command], check=True)

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=False, no_viewport=True,
            args=[*harness.switches(harness.Launch(system, "42")), "--window-size=900,700", "--window-position=20,20", "--force-device-scale-factor=1"])
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        page.evaluate("""() => { document.body.style.cssText = "width: 9000px; height: 9000px"; window.turned = [];
            addEventListener("wheel", (e) => turned.push([e.deltaX, e.deltaY, e.wheelDeltaX, e.wheelDeltaY, e.deltaMode])); }""")
        page.wait_for_timeout(500)
        turn("mousemove", "400", "450", "click", "5")
        page.wait_for_function("turned.length === 1 && scrollY > 50")
        turn("keydown", "shift", "click", "5", "keyup", "shift")
        page.wait_for_function("turned.length === 2 && scrollX > 50")
        record["turned"] = page.evaluate("turned")
        context.close()
    down, sideways = record["turned"]
    step = {"windows": 100, "macos": 4.000244140625 * 25, "linux": 120}[system]
    assert down == [0, step, 0, -120, 0]
    assert sideways == ([step, 0, -120, 0, 0] if system == "macos" else down)


@pytest.mark.skipif(not (HOST == "linux" and os.environ.get("DISPLAY") and shutil.which("xdotool")), reason="presses keys on an X display")
@pytest.mark.parametrize("system", SYSTEMS)
def test_num_lock_and_delete_are_those_of_the_claimed_system(binary, server, tmp_path, record, system):
    """macOS has no Num Lock: its key is Clear there, and no event tells that it is on. Only Linux has a character for Delete."""
    from playwright.sync_api import sync_playwright

    def hand(*command):
        subprocess.run(["xdotool", *command], check=True)

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=False, no_viewport=True,
            args=[*harness.switches(harness.Launch(system, "42")), "--window-size=900,700", "--window-position=20,20", "--force-device-scale-factor=1"])
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        page.evaluate("""() => { document.body.style.height = "9000px"; window.locks = []; window.keys = []; window.deletes = [];
            for (const type of ["mousedown", "keydown", "keypress", "keyup"]) addEventListener(type, (e) => {
                if (e.key === "Delete") deletes.push([type, e.keyCode]); else if (/press|up/.test(type)) return;
                else if (e.code === "NumLock") keys.push([e.key, e.code, e.keyCode]); else locks.push(e.getModifierState("NumLock")); }); }""")
        page.wait_for_timeout(500)
        for number in (1, 2):  # the second press leaves the display as it was
            hand("mousemove", "400", "450", "click", "1", "key", "a", "key", "Num_Lock")
            page.wait_for_function("(number) => locks.length === 2 * number && keys.length === number", arg=number)
        hand("key", "Delete")
        page.wait_for_function("deletes.at(-1)?.[0] === 'keyup'")
        record["locks"], record["keys"], record["deletes"] = page.evaluate("[locks, keys, deletes]")
        context.close()
    name = ["Clear", "NumLock", 12] if system == "macos" else ["NumLock", "NumLock", 144]
    assert record["keys"] == [name, name]
    assert record["deletes"] == [["keydown", 46], *([["keypress", 127]] if system == "linux" else []), ["keyup", 46]]
    before, after = record["locks"][:2], record["locks"][2:]
    assert (before == after == [False, False]) if system == "macos" else (before[0] == before[1] != after[0] == after[1])


def test_raw_movement_of_the_mouse_is_there_on_the_claimed_system(opened, record):
    system, page = opened
    page.bring_to_front()
    record["raw"] = page.evaluate("""document.body.requestPointerLock({unadjustedMovement: true}).then(
        () => { document.exitPointerLock(); return "locked"; }, (e) => e.name)""")
    assert record["raw"] == ("NotSupportedError" if system == "linux" else "locked")


@pytest.mark.skipif(HOST != "linux", reason="opens the share window of the system")
def test_a_share_ends_where_the_system_has_no_window_for_it(opened, record):
    """The browser stopped a page that asked it for the missing service."""
    system, page = opened
    record["share"] = page.evaluate("navigator.share?.({title: 'x'}).catch((e) => `${e.name}: ${e.message}`)")
    assert record["share"] == (None if system == "linux" else "AbortError: Share canceled")


def test_a_page_step_is_the_one_of_the_claimed_system(opened, record):
    """Of a page 40 pixels stay in view on macOS, elsewhere an eighth."""
    system, page = opened
    page.evaluate("document.body.style.height = '9000px'")
    page.keyboard.press("PageDown")
    page.wait_for_function("scrollY && (window.last === scrollY || ((window.last = scrollY), false))", polling=200)
    height, scale, step = record["step"] = page.evaluate("[document.documentElement.clientHeight, devicePixelRatio, scrollY]")
    eighth = height * 0.875
    assert abs(step - (max(eighth, height - 40 / scale) if system == "macos" else eighth)) <= 1


@pytest.mark.skipif(not (HOST == "windows" and os.environ.get("APOSTATE_TOUCH_SCREEN") == "1"),
                    reason="gives the computer a touch screen (set APOSTATE_TOUCH_SCREEN=1 on a throwaway Windows computer)")
def test_only_a_profile_of_this_system_shows_the_touch_screen(binary, server, tmp_path, record):
    """No Mac has a touch screen: a site takes a Mac with touch points for an iPad."""
    import ctypes

    from playwright.sync_api import sync_playwright

    screen = ctypes.windll.user32.CreateSyntheticPointerDevice(2, 10, 1)  # PT_TOUCH, 10 fingers, POINTER_FEEDBACK_DEFAULT
    assert screen, ctypes.get_last_error()
    with sync_playwright() as playwright:
        for system in [*SYSTEMS, None]:
            args = harness.switches(harness.Launch(system, "42")) if system else ["--no-first-run"]
            context = playwright.chromium.launch_persistent_context(
                str(tmp_path / str(system)), executable_path=binary if system else os.environ["CHROME_BIN"], headless=False, no_viewport=True, args=args)
            page = context.pages[0]
            page.goto(f"{server.origin}/frame.html")
            record[str(system)] = page.evaluate("""() => [navigator.maxTouchPoints, ...["(any-pointer: coarse)", "(any-pointer: fine)", "(pointer: fine)",
                "(any-hover: hover)", "(hover: hover)"].map((query) => matchMedia(query).matches), "ontouchstart" in window]""")
            context.close()
    assert record["windows"] == record["None"] == [10, True, True, True, True, True, False]
    assert record["macos"] == record["linux"] == [0, False, True, True, True, True, False]


@pytest.mark.skipif(not (HOST == "linux" and os.environ.get("DISPLAY") and shutil.which("xdotool")), reason="moves the pointer of an X display")
@pytest.mark.parametrize("system", SYSTEMS)
def test_the_pointer_stands_where_it_can_on_the_claimed_system(binary, server, tmp_path, record, system):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=False, no_viewport=True,
            args=[*harness.switches(harness.Launch(system, "42")), "--window-size=900,700", "--window-position=20,20", "--force-device-scale-factor=1"])
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        page.evaluate("""() => { window.log = []; for (const type of ["move", "down", "up"]) for (const kind of ["pointer", "mouse"])
            addEventListener(kind + type, (e) => log.push([kind, e.clientX, e.clientY, e.screenX, e.screenY])); }""")
        page.wait_for_timeout(500)
        subprocess.run(["xdotool", "mousemove", "400", "450"], check=True)
        page.wait_for_function("log.length > 1")
        subprocess.run(["xdotool", "mousemove", "433", "471", "sleep", "0.2", "click", "1"], check=True)
        page.wait_for_function("log.length > 7")
        record["person"] = page.evaluate("log.splice(0)")
        page.mouse.move(300, 300)
        page.mouse.click(310, 315)
        page.wait_for_function("log.length > 7")
        record["script"] = page.evaluate("log")
        context.close()
    for events in (record["person"], record["script"]):
        pointer = [places for kind, *places in events if kind == "pointer"]
        steps = [place * 256 for places in pointer for place in places]
        assert steps == [round(step) for step in steps]
        assert all(step % 256 == 0 for step in steps) == (system != "macos"), pointer
        assert pointer[-1] == pointer[-2] == pointer[-3] != pointer[0], pointer
        assert [places for kind, *places in events if kind == "mouse"] == [[int(place) for place in places] for places in pointer]


@pytest.mark.parametrize("system", [*SYSTEMS, pytest.param(
    "linux on wayland", marks=pytest.mark.skipif(not shutil.which("sway"), reason="starts a Wayland desktop (sway)"))])
def test_the_time_of_an_event_is_counted_as_on_the_claimed_system(binary, server, tmp_path, record, system, request):
    """X11 counts whole milliseconds: all events of a page have the same part of a millisecond. On Wayland Chrome reads its own clock."""
    from playwright.sync_api import sync_playwright

    system, _, desktop = system.partition(" on ")
    env = request.getfixturevalue(desktop) if desktop else None
    hand = not desktop and HOST == "linux" and os.environ.get("DISPLAY") and shutil.which("xdotool")
    places = range(300, 500, 10)
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=not (hand or desktop), no_viewport=True, env=env,
            args=[*harness.switches(harness.Launch(system, "42")), "--window-size=900,700", "--window-position=20,20", "--force-device-scale-factor=1"])
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        page.evaluate("""() => { window.times = [];
            addEventListener('pointermove', (e) => times.push([e.timeStamp, ...e.getCoalescedEvents().map((copy) => copy.timeStamp)])); }""")
        page.wait_for_timeout(500)
        if hand:
            subprocess.run(["xdotool", *(word for place in places for word in ("mousemove", str(place), "450", "sleep", "0.03"))], check=True)
            page.wait_for_function("times.length > 11")
            record["hand"] = page.evaluate("times.splice(0)")
        for place in places:
            page.mouse.move(place, 300)
        page.wait_for_function("times.length > 11")
        record["script"] = page.evaluate("times")
        page.evaluate("""() => { window.keys = [];
            for (const type of ['keydown', 'keypress']) addEventListener(type, (e) => keys.push(e.timeStamp)); }""")
        cdp, now = context.new_cdp_session(page), time.time()
        # Windows sends the character of a key as a message of its own. The times given here are those of the other systems.
        late = 0 if system == "windows" != HOST else .003
        for kind, stamp in (("rawKeyDown", now), ("char", now + late)):
            cdp.send("Input.dispatchKeyEvent", {"type": kind, "key": "a", "code": "KeyA", "windowsVirtualKeyCode": 65, "text": "a", "timestamp": stamp})
        press, character = page.evaluate("keys")
        context.close()
    assert (press < character) == (system == "windows"), (press, character)
    for events in record.values():
        for times in ([own for own, *_ in events], [copy for _, *copies in events for copy in copies]):
            parts = {round(time * 10) % 10 for time in times}
            assert times and (len(parts) < 3) == (system == "linux" and not desktop), times
