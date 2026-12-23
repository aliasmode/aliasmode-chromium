// Draws text with the curves of 40 profiles and counts the different drawings.
#include "include/core/SkBitmap.h"
#include "include/core/SkCanvas.h"
#include "include/core/SkFont.h"
#include "include/core/SkFontMetrics.h"
#include "include/core/SkFontMgr.h"
#include "include/core/SkGraphics.h"
#include "include/core/SkTypeface.h"
#include "include/ports/SkFontMgr_mac_ct.h"
#include "include/ports/SkTypeface_mac.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <set>
#include <string>
#include <vector>

struct Case { std::string name; sk_sp<SkTypeface> face; float size; bool smooth; SkColor ink, paper; };

static SkBitmap draw(const Case& c, float widths[4]) {
  SkBitmap b; b.allocPixels(SkImageInfo::MakeN32Premul(420, 80)); SkCanvas k(b); k.clear(c.paper);
  SkFont f(c.face, c.size); f.setEdging(c.smooth ? SkFont::Edging::kSubpixelAntiAlias : SkFont::Edging::kAntiAlias);
  f.setHinting(c.smooth ? SkFontHinting::kNormal : SkFontHinting::kNone); f.setSubpixel(true); f.setLinearMetrics(true);
  SkPaint p; p.setColor(c.ink); const char* t = c.name.find("Emoji") != std::string::npos ? "\xF0\x9F\x98\x80\xF0\x9F\x8E\x89" : "Cwm fjord 0123 mmmi";
  k.drawSimpleText(t, strlen(t), SkTextEncoding::kUTF8, 3.25f, 56, f, p);
  SkRect r; widths[0] = f.measureText(t, strlen(t), SkTextEncoding::kUTF8, &r); widths[1] = r.left(); widths[2] = r.right(); widths[3] = r.height();
  return b;
}

// A profile has a process of its own. The cache of glyphs does not know the curve, so it is emptied.
static void set(float contrast, float gamma) { SkTypeface_Mac_SetTextCurve(contrast, gamma); SkGraphics::PurgeFontCache(); }

static uint64_t hash(const SkBitmap& b) {
  uint64_t h = 1469598103934665603ull; const uint8_t* p = (const uint8_t*)b.getPixels();
  for (size_t i = 0; i < b.computeByteSize(); ++i) h = (h ^ p[i]) * 1099511628211ull;
  return h;
}

static uint64_t next(uint64_t& s) { uint64_t z = (s += 0x9e3779b97f4a7c15ull); z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ull; z = (z ^ (z >> 27)) * 0x94d049bb133111ebull; return z ^ (z >> 31); }

int main() {
  sk_sp<SkFontMgr> m = SkFontMgr_New_CoreText(nullptr); std::vector<Case> cs;
  for (const char* n : {"Helvetica", "Times", "Courier New", "Menlo", "Arial", "Apple Color Emoji"}) {
    sk_sp<SkTypeface> t = m->matchFamilyStyle(n, SkFontStyle()); if (!t) { printf("no font %s\n", n); continue; }
    for (float s : {11.f, 13.333f, 16.f, 32.f}) for (bool smooth : {true, false}) {
      std::string l = std::string(n) + " " + std::to_string((int)s) + (smooth ? " smooth" : " plain");
      cs.push_back({l + " black", t, s, smooth, SK_ColorBLACK, SK_ColorWHITE}); cs.push_back({l + " white", t, s, smooth, SK_ColorWHITE, SK_ColorBLACK});
      cs.push_back({l + " orange", t, s, smooth, 0xFFFF6600, SK_ColorTRANSPARENT});
    }
  }
  struct Out { SkBitmap stock; float w[4]; std::set<uint64_t> seen; int most = 0; bool widths = true; }; std::vector<Out> out(cs.size());
  for (size_t i = 0; i < cs.size(); ++i) out[i].stock = draw(cs[i], out[i].w);
  auto far = [&](size_t i, const SkBitmap& b) { const uint8_t *p = (const uint8_t*)b.getPixels(), *q = (const uint8_t*)out[i].stock.getPixels(); int d = 0; for (size_t j = 0; j < b.computeByteSize(); ++j) d = std::max(d, abs(p[j] - q[j])); return d; };
  set(0, 1); std::map<int, int> base; for (size_t i = 0; i < cs.size(); ++i) { float w[4]; base[far(i, draw(cs[i], w))]++; }
  printf("curve 0/1 against stock, largest step of a pixel -> cases:"); for (auto& [d, n] : base) printf(" %d->%d", d, n); printf("\n");
  uint64_t s = 7; const int kProfiles = 40;
  for (int k = 0; k < kProfiles; ++k) {
    uint64_t v = next(s); float c = (v & 0xffff) / 32767.5f - 1, g = ((v >> 16) & 0xffff) / 32767.5f - 1; set(0.08f * (1 + c), (2.2f + 0.2f * g) / 2.2f);
    for (size_t i = 0; i < cs.size(); ++i) { float w[4]; SkBitmap b = draw(cs[i], w); out[i].seen.insert(hash(b)); out[i].most = std::max(out[i].most, far(i, b)); out[i].widths &= !memcmp(w, out[i].w, sizeof w); }
  }
  bool ok = true;
  for (size_t i = 0; i < cs.size(); ++i) {
    bool emoji = cs[i].name.find("Emoji") != std::string::npos; bool good = out[i].widths && (emoji ? out[i].seen.size() == 1 && out[i].most == 0 : out[i].seen.size() >= 10 && out[i].most <= 20);
    ok &= good; printf("%-34s different %2zu of %d, largest step %2d, widths %s%s\n", cs[i].name.c_str(), out[i].seen.size(), kProfiles, out[i].most, out[i].widths ? "as stock" : "CHANGED", good ? "" : "  BAD");
  }
  size_t a = 0, b = 0; for (size_t i = 0; i + 3 < cs.size(); i += 6) { a++; b += hash(out[i].stock) != hash(out[i + 3].stock); } printf("smoothing changes the drawing in %zu of %zu cases\n%s\n", b, a, ok ? "ALL GOOD" : "NOT GOOD"); return !ok;
}
