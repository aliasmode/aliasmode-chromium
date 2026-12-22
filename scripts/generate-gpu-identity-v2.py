#!/usr/bin/env python3
"""Write resources/profiles/dispersion/gpu_identity_v2.json and its children.

`gpu_identity_v2` is the GPU table drawn instead of `gpu_identity` under
--fingerprint-gpu-catalogue=2 (resolver config `gpu_catalogue` 2). It offers more
real models on the same measured anchors. An identity `gpu_identity` already
offers is copied from it with its own weight here; the others are listed below.

`machine_class`, `cpu` and `memory` are keyed on the drawn GPU, so every new id
gets an option set in each. New sets go after the ones gpu_identity uses, which
this script never changes, so a seed composed without the switch draws exactly
what it drew before.

Every (name, device id) pair comes from a public list: pci.ids for Intel, and
appendix A of the NVIDIA Linux 580.95.05 README for NVIDIA. The WebGPU
architecture is Dawn's own lookup of the device id (src/dawn/gpu_info.json).
Thread counts are those of the processors the graphics part shipped in.

Run it after an edit here, then scripts/sync-packages.py.
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
DISPERSION = ROOT / "resources/profiles/dispersion"
CATALOGUE = ROOT / "resources/profiles/catalogue.json"

INTEL = "windows-d3d11-intel-79dfeb5b4f99"
NVIDIA_WINDOWS = "windows-d3d11-nvidia-0947761dfbe9"
NVIDIA_LINUX = "linux-vulkan-nvidia-adf287b8f0ee"
APPLE = "macos-metal-apple-850a91233555"

GIB = 1024 ** 3
DESKTOP = {"win-sff-desktop": 64, "win-desktop-tower": 36}
LAPTOP = {"win-laptop-15": 100}

# --------------------------------------------------------------------------
# Windows / ANGLE D3D11 / Intel
# --------------------------------------------------------------------------
# Identities gpu_identity already offers, by id, with their weight in this table.
INTEL_KEPT = {
    "d3d11-intel-uhd-graphics-630-9bc8": 45,
    "d3d11-intel-uhd-graphics-630-9bc5": 20,
    "d3d11-intel-uhd-graphics-630-3e98": 15,
    "d3d11-intel-uhd-graphics-630-3e92": 35,
    "d3d11-intel-uhd-graphics-630-3e91": 10,
    "d3d11-intel-uhd-graphics-630-3e9b": 25,
    "d3d11-intel-uhd-graphics-730-4682": 15,
    "d3d11-intel-uhd-graphics-620-5917": 60,
    "d3d11-intel-uhd-graphics-620-3ea0": 50,
}
_WIKI = "https://en.wikipedia.org/wiki/"
# (weight, device id, driver name, pci.ids entry, id suffix, machine classes,
#  {threads: weight}, {GiB: weight}, article the thread counts come from, processors)
_M_LOW = {8: 34, 16: 26}
_M_MID = {8: 34, 16: 26, 32: 16}
_M_HIGH = {16: 34, 8: 26, 32: 16}
INTEL_NEW = [
    # Gen 9
    (35, 0x1916, "HD Graphics 520", "Skylake-U GT2 [HD Graphics 520]", "", LAPTOP, {4: 100}, _M_LOW,
     "Skylake_(microarchitecture)", "i5-6200U 2 cores / 4 threads"),
    (23, 0x1912, "HD Graphics 530", "Skylake-S GT2 [HD Graphics 530]", "", DESKTOP, {4: 65, 8: 35}, _M_LOW,
     "Skylake_(microarchitecture)", "i5-6400 4/4, i3-6100 2/4, i7-6700 4/8"),
    (12, 0x191B, "HD Graphics 530", "Skylake-H GT2 [HD Graphics 530]", "", LAPTOP, {8: 60, 4: 40}, _M_LOW,
     "Skylake_(microarchitecture)", "i7-6700HQ 4/8, i5-6300HQ 4/4"),
    (45, 0x5916, "HD Graphics 620", "Kaby Lake-U GT2 [HD Graphics 620]", "", LAPTOP, {4: 100}, _M_LOW,
     "Kaby_Lake", "i5-7200U 2/4"),
    (28, 0x5912, "HD Graphics 630", "Kaby Lake-S GT2 [HD Graphics 630]", "", DESKTOP, {4: 65, 8: 35}, _M_MID,
     "Kaby_Lake", "i5-7400 4/4, i3-7100 2/4, i7-7700 4/8"),
    (17, 0x591B, "HD Graphics 630", "Kaby Lake-H GT2 [HD Graphics 630]", "", LAPTOP, {8: 60, 4: 40}, _M_LOW,
     "Kaby_Lake", "i7-7700HQ 4/8, i5-7300HQ 4/4"),
    (8, 0x5902, "HD Graphics 610", "Kaby Lake-S GT1 [HD Graphics 610]", "", DESKTOP, {4: 100}, _M_LOW,
     "Kaby_Lake", "Pentium G4560 2/4"),
    (4, 0x5926, "Iris(R) Plus Graphics 640", "Kaby Lake-U GT3 [Iris Plus Graphics 640]", "", LAPTOP, {4: 100}, _M_LOW,
     "Kaby_Lake", "i5-7260U 2/4"),
    (3, 0x5927, "Iris(R) Plus Graphics 650", "Kaby Lake-U GT3 [Iris Plus Graphics 650]", "", LAPTOP, {4: 100}, _M_LOW,
     "Kaby_Lake", "i5-7267U 2/4"),
    (6, 0x3EA5, "Iris(R) Plus Graphics 655", "CoffeeLake-U GT3e [Iris Plus Graphics 655]", "", LAPTOP, {8: 100}, _M_MID,
     "Coffee_Lake", "i5-8259U 4/8"),
    (10, 0x3E90, "UHD Graphics 610", "CoffeeLake-S GT1 [UHD Graphics 610]", "", DESKTOP, {4: 100}, _M_LOW,
     "Coffee_Lake", "Pentium G5400 2/4"),
    (12, 0x9BA8, "UHD Graphics 610", "CometLake-S GT1 [UHD Graphics 610]", "", DESKTOP, {4: 100}, _M_LOW,
     "Comet_Lake", "Pentium G6400 2/4"),
    (20, 0x3185, "UHD Graphics 600", "GeminiLake [UHD Graphics 600]", "", LAPTOP, {4: 100}, {8: 100},
     "Gemini_Lake", "Celeron N4100 4/4"),
    (8, 0x3184, "UHD Graphics 605", "GeminiLake [UHD Graphics 605]", "", LAPTOP, {4: 100}, {8: 100},
     "Gemini_Lake", "Pentium Silver N5000 4/4"),
    (45, 0x9B41, "UHD Graphics", "CometLake-U GT2 [UHD Graphics]", "", LAPTOP, {8: 80, 4: 20}, _M_MID,
     "Comet_Lake", "i5-10210U 4/8, i3-10110U 2/4"),
    (25, 0x9BC4, "UHD Graphics", "CometLake-H GT2 [UHD Graphics]", "", LAPTOP, {12: 50, 8: 40, 16: 10}, _M_HIGH,
     "Comet_Lake", "i7-10750H 6/12, i5-10300H 4/8, i7-10870H 8/16"),
    # Gen 12 LP
    (20, 0x4C8A, "UHD Graphics 750", "11th Gen Core Processor 8C DT GT1 [UHD Graphics 750]", "", DESKTOP,
     {12: 50, 16: 50}, _M_HIGH, "Rocket_Lake", "i5-11500 6/12, i7-11700 8/16"),
    (20, 0x4C8B, "UHD Graphics 730", "RocketLake-S GT1 [UHD Graphics 730]", "", DESKTOP, {12: 100}, _M_MID,
     "Rocket_Lake", "i5-11400 6/12"),
    (40, 0x4680, "UHD Graphics 770", "Alder Lake-S GT1 [UHD Graphics 770]", "adl-s", DESKTOP,
     {20: 40, 16: 25, 12: 20, 24: 15}, _M_HIGH, "Alder_Lake",
     "i7-12700 12/20, i5-12600K 10/16, i5-12500 6/12, i9-12900 16/24"),
    (45, 0xA780, "UHD Graphics 770", "Raptor Lake-S GT1 [UHD Graphics 770]", "", DESKTOP,
     {20: 55, 24: 25, 32: 20}, _M_HIGH, "Raptor_Lake", "i5-13500 14/20, i7-13700 16/24, i9-13900K 24/32"),
    (40, 0x4692, "UHD Graphics 730", "Alder Lake-S GT1 [UHD Graphics 730]", "", DESKTOP, {12: 65, 8: 35}, _M_MID,
     "Alder_Lake", "i5-12400 6/12, i3-12100 4/8"),
    (8, 0x4693, "UHD Graphics 710", "Alder Lake-S GT1 [UHD Graphics 710]", "", DESKTOP, {4: 100}, _M_LOW,
     "Alder_Lake", "Pentium Gold G7400 2/4"),
    (60, 0x9A49, "Iris(R) Xe Graphics", "11th Gen Core Processor GT2 [Iris Xe Graphics]", "tgl-u", LAPTOP, {8: 100},
     _M_HIGH, "Tiger_Lake", "i5-1135G7 and i7-1165G7 4/8"),
    (5, 0x9A40, "Iris(R) Xe Graphics", "11th Gen Core Processor UP4 GT2 [Iris Xe Graphics]", "", LAPTOP, {8: 100},
     _M_LOW, "Tiger_Lake", "i5-1130G7 4/8"),
    (30, 0x46A6, "Iris(R) Xe Graphics", "Alder Lake-P GT2 [Iris Xe Graphics]", "adl-p", LAPTOP, {16: 65, 20: 35},
     _M_HIGH, "Alder_Lake", "i5-1240P 12/16, i7-12700H 14/20"),
    (40, 0x46A8, "Iris(R) Xe Graphics", "Alder Lake-UP3 GT2 [Iris Xe Graphics]", "", LAPTOP, {12: 100}, _M_HIGH,
     "Alder_Lake", "i5-1235U and i7-1255U 10/12"),
    (15, 0xA7A0, "Iris(R) Xe Graphics", "Raptor Lake-P [Iris Xe Graphics]", "", LAPTOP, {16: 65, 20: 35}, _M_HIGH,
     "Raptor_Lake", "i5-13500H 12/16, i7-13700H 14/20"),
    (20, 0xA7A1, "Iris(R) Xe Graphics", "Raptor Lake-P [Iris Xe Graphics]", "", LAPTOP, {12: 100}, _M_HIGH,
     "Raptor_Lake", "i5-1335U and i7-1355U 10/12; the id is in the RPL-U list of Linux include/drm/intel/pciids.h"),
    (20, 0x9A60, "UHD Graphics", "11th Gen Core Processor H GT1 [UHD Graphics]", "", LAPTOP, {12: 55, 16: 45},
     _M_HIGH, "Tiger_Lake", "i5-11400H 6/12, i7-11800H 8/16"),
    (18, 0x46A3, "UHD Graphics", "Alder Lake-P GT1 [UHD Graphics]", "", LAPTOP, {12: 75, 16: 25}, _M_HIGH,
     "Alder_Lake", "i5-12450H 8/12, i7-12650H 10/16"),
    (22, 0x46B3, "UHD Graphics", "Alder Lake-UP3 GT1 [UHD Graphics]", "", LAPTOP, {8: 100}, _M_LOW,
     "Alder_Lake", "i3-1215U 6/8"),
    (10, 0xA7A8, "UHD Graphics", "Raptor Lake-P [UHD Graphics]", "", LAPTOP, {12: 75, 16: 25}, _M_HIGH,
     "Raptor_Lake", "i5-13420H 8/12, i7-13620H 10/16"),
    (10, 0xA7A9, "UHD Graphics", "Raptor Lake-P [UHD Graphics]", "", LAPTOP, {8: 100}, _M_LOW,
     "Raptor_Lake", "i3-1315U 6/8; the id is in the RPL-U list of Linux include/drm/intel/pciids.h"),
    (16, 0x46D1, "UHD Graphics", "Alder Lake-N [UHD Graphics]", "", LAPTOP, {4: 100}, _M_LOW,
     "Alder_Lake", "Intel Processor N100 4/4"),
]
# Dawn src/dawn/gpu_info.json, Intel device set, mask 0xFF00.
INTEL_GEN9 = {0x1900, 0x3100, 0x3E00, 0x5900, 0x9B00}
INTEL_GEN12LP = {0x4600, 0x4C00, 0x9A00, 0xA700}

# --------------------------------------------------------------------------
# Linux / ANGLE Vulkan / NVIDIA
# --------------------------------------------------------------------------
LINUX_KEPT = {
    "vulkan-nvidia-geforce-rtx-4060": 9,
    "vulkan-nvidia-geforce-rtx-4060-ti": 7,
    "vulkan-nvidia-geforce-rtx-4070": 7,
    "vulkan-nvidia-geforce-rtx-4070-super": 6,
    "vulkan-nvidia-geforce-rtx-4070-ti": 3,
    "vulkan-nvidia-geforce-rtx-4070-ti-super": 5,
    "vulkan-nvidia-geforce-rtx-4080": 3,
    "vulkan-nvidia-geforce-rtx-4080-super": 4,
    "vulkan-nvidia-geforce-rtx-4090": 5,
    "vulkan-nvidia-geforce-rtx-3090": 4,
    "vulkan-nvidia-rtx-pro-4000-blackwell": 1,
}
LINUX_NEW = [
    (4, 0x2507, "GeForce RTX 3050"), (10, 0x2504, "GeForce RTX 3060"),
    (6, 0x2486, "GeForce RTX 3060 Ti"), (7, 0x2484, "GeForce RTX 3070"),
    (3, 0x2482, "GeForce RTX 3070 Ti"), (6, 0x2206, "GeForce RTX 3080"),
    (2, 0x2208, "GeForce RTX 3080 Ti"), (1, 0x2203, "GeForce RTX 3090 Ti"),
    (4, 0x2D05, "GeForce RTX 5060"), (4, 0x2D04, "GeForce RTX 5060 Ti"),
    (6, 0x2F04, "GeForce RTX 5070"), (5, 0x2C05, "GeForce RTX 5070 Ti"),
    (4, 0x2C02, "GeForce RTX 5080"), (2, 0x2B85, "GeForce RTX 5090"),
]
# Dawn src/dawn/gpu_info.json, Nvidia device set, mask 0xFFFFFF00.
NVIDIA_ARCHITECTURE = {
    0x2200: "ampere", 0x2400: "ampere", 0x2500: "ampere",
    0x2B00: "blackwell", 0x2C00: "blackwell", 0x2D00: "blackwell", 0x2F00: "blackwell",
}

# --------------------------------------------------------------------------
# macOS / ANGLE Metal / Apple
# --------------------------------------------------------------------------
# The same twelve chips, with the base chips Apple sells most ahead of the Max.
APPLE_KEPT = {
    "metal-apple-m1": 12, "metal-apple-m1-pro": 8, "metal-apple-m1-max": 4,
    "metal-apple-m2": 12, "metal-apple-m2-pro": 6, "metal-apple-m2-max": 4,
    "metal-apple-m3": 11, "metal-apple-m3-pro": 7, "metal-apple-m3-max": 5,
    "metal-apple-m4": 14, "metal-apple-m4-pro": 9, "metal-apple-m4-max": 6,
}

_CPU_NOTE = ("AUTHORED, NOT MEASURED: the thread counts of the processors this graphics part "
             "shipped in, weighted by how common they are.")
_MEMORY_NOTE = ("AUTHORED, NOT MEASURED. navigator.deviceMemory rounds to the nearer power of two and "
                "clamps, so this describes a plausible machine. Nothing below 8 GiB is offered: patch "
                "0087 feeds this figure into V8's heap sizing.")
_MACHINE_NOTE = ("AUTHORED, NOT MEASURED: a machine class, i.e. the chassis and attached display the "
                 "claimed GPU was sold in. This axis emits NO profile field.")


def _slug(name: str) -> str:
    return "-".join(name.lower().replace("(r)", "").split())


def intel_option(entry: tuple) -> dict:
    weight, device, name, listed, suffix = entry[:5]
    label = f"Intel(R) {name}"
    member = {"label": label, "webgpu_measured_on": "Intel(R) UHD Graphics 630"}
    group = device & 0xFF00
    if group in INTEL_GEN12LP:
        member.update(webgpu_architecture="gen-12lp", webgpu_subgroup_min_size=8)
        generation = "'Gen 12 LP'"
    elif group in INTEL_GEN9:
        generation = "'Gen 9', the measured member's own"
    else:
        raise SystemExit(f"0x{device:04X}: Dawn architecture group not listed")
    return {
        "evidence": "catalogue-value",
        "id": "-".join(filter(None, ("d3d11-intel", _slug(name), f"{device:04x}", suffix))),
        "member": member,
        "note": "AUTHORED, NOT MEASURED. Only the DXGI adapter description and the PCI device id "
                "differ from the measured string; the D3D11 limits come from the feature level and "
                "the vendor, as gpu_identity's Intel notes derive. Dawn puts device group "
                f"0x{group:04X} in {generation}.",
        "requires": {"anchor": INTEL},
        "source": f"pci.ids vendor 8086 device {device:04x} ({listed}); driver name "
                  f"'{label}' as listed by https://browser.geekbench.com/opencl-benchmarks; "
                  "architecture from third_party/dawn/src/dawn/gpu_info.json",
        "value": {"gpu": {
            "unmasked_renderer": f"ANGLE (Intel, {label} (0x{device:08X}) Direct3D11 vs_5_0 ps_5_0, D3D11)",
            "unmasked_vendor": "Google Inc. (Intel)"}},
        "weight": weight,
    }


def linux_option(entry: tuple) -> dict:
    weight, device, name = entry
    label = f"NVIDIA {name}"
    architecture = NVIDIA_ARCHITECTURE[device & 0xFF00]
    return {
        "evidence": "catalogue-value",
        "id": f"vulkan-nvidia-{_slug(name)}",
        "member": {"label": label, "webgpu_architecture": architecture,
                   "webgpu_measured_on": "NVIDIA GeForce RTX 4070 Ti SUPER"},
        "note": "AUTHORED, NOT MEASURED. Only the Vulkan deviceName and the PCI device id differ from "
                "the measured strings. The anchor's Ampere, Ada and Blackwell members agree on every "
                "WebGL value, so only those three generations are offered. The WebGPU adapter is the "
                "Ada members' with the architecture Dawn gives this device id. RESIDUAL: the two "
                "measured members that are not Ada returned no adapter in their captures.",
        "requires": {"anchor": NVIDIA_LINUX},
        "source": "NVIDIA Linux x86_64 580.95.05 driver README, Appendix A Supported NVIDIA GPU Products "
                  "(https://download.nvidia.com/XFree86/Linux-x86_64/580.95.05/README/supportedchips.html): "
                  f"device PCI ID 0x{device:04X}; architecture from third_party/dawn/src/dawn/gpu_info.json",
        "value": {"gpu": {
            "unmasked_renderer": f"ANGLE (NVIDIA, Vulkan 1.4.312 (NVIDIA {label} (0x{device:08X})), NVIDIA)",
            "unmasked_vendor": "Google Inc. (NVIDIA)"}},
        "weight": weight,
    }


def machine_options(classes: dict[str, int], label: str) -> list[dict]:
    return [{"evidence": "catalogue-value", "id": name, "note": _MACHINE_NOTE,
             "source": f"machines sold with {label}", "value": {}, "weight": weight}
            for name, weight in classes.items()]


def cpu_options(threads: dict[int, int], source: str) -> list[dict]:
    return [{"evidence": "catalogue-value", "id": f"cores-{count}", "note": _CPU_NOTE,
             "requires": {"min_logical_cores": count}, "source": source,
             "value": {"cpu": {"logical_cores": count}}, "weight": weight}
            for count, weight in threads.items()]


def memory_options(sizes: dict[int, int], label: str) -> list[dict]:
    return [{"evidence": "catalogue-value", "id": f"gib-{size}", "note": _MEMORY_NOTE,
             "requires": {"min_total_bytes": size * GIB},
             "source": f"installed-memory configurations plausible beside {label}",
             "value": {"memory": {"total_bytes": size * GIB}}, "weight": weight}
            for size, weight in sizes.items()]


def kept(options: list[dict], weights: dict[str, int]) -> list[dict]:
    by_id = {option["id"]: option for option in options}
    return [dict(copy.deepcopy(by_id[name]), weight=weight) for name, weight in weights.items()]


def build() -> dict[Path, str]:
    read = lambda name: json.loads((DISPERSION / f"{name}.json").read_text(encoding="utf-8"))
    first = read("gpu_identity")
    children = {name: read(name) for name in ("machine_class", "cpu", "memory")}
    first_ids = {option["id"] for s in first["option_sets"] for option in s["options"]}
    for table in children.values():
        table["option_sets"] = [s for s in table["option_sets"] if s["key"]["gpu_identity"] in first_ids]

    def add_child(axis: str, identity: str, options: list[dict]) -> None:
        children[axis]["option_sets"].append({"key": {"gpu_identity": identity}, "options": options})

    def linux_children(axis: str, label: str) -> list[dict]:
        # A discrete card does not fix the machine around it, so the new cards
        # take the RTX 4060's sets.
        model = next(s for s in children[axis]["option_sets"]
                     if s["key"]["gpu_identity"] == "vulkan-nvidia-geforce-rtx-4060")
        return json.loads(json.dumps(model["options"]).replace("NVIDIA GeForce RTX 4060", label))

    sets = []
    for option_set in first["option_sets"]:
        anchor = option_set["key"]["anchor"]
        options = option_set["options"]
        if anchor == INTEL:
            options = kept(options, INTEL_KEPT)
            for entry in INTEL_NEW:
                option = intel_option(entry)
                options.append(option)
                label = option["member"]["label"]
                classes, threads, sizes, article, processors = entry[5:]
                add_child("machine_class", option["id"], machine_options(classes, label))
                add_child("cpu", option["id"], cpu_options(threads, f"{processors} ({_WIKI}{article})"))
                add_child("memory", option["id"], memory_options(sizes, label))
        elif anchor == NVIDIA_LINUX:
            options = kept(options, LINUX_KEPT)
            for entry in LINUX_NEW:
                option = linux_option(entry)
                options.append(option)
                for axis in children:
                    add_child(axis, option["id"], linux_children(axis, option["member"]["label"]))
        elif anchor == APPLE:
            options = kept(options, APPLE_KEPT)
        sets.append({"key": option_set["key"], "options": options})

    second = {key: value for key, value in first.items() if key != "option_sets"}
    second.update(
        axis="gpu_identity_v2", label="gpu_identity_v2", option_sets=sets,
        description="Drawn instead of gpu_identity under --fingerprint-gpu-catalogue=2 (patch 0199), "
                    "by the same rules and on the same anchors, with more real models. The drawn id "
                    "also resolves the gpu_identity parent that machine_class, cpu and memory are "
                    "keyed on. Written by scripts/generate-gpu-identity-v2.py.")
    tables = dict(children, gpu_identity_v2=second)
    output = {DISPERSION / f"{name}.json":
              json.dumps(table, separators=(",", ":"), sort_keys=True) + "\n"
              for name, table in tables.items()}

    catalogue = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    for entry in catalogue["axes"]:
        if entry["axis"] in tables:
            option_sets = tables[entry["axis"]]["option_sets"]
            entry["option_sets"] = len(option_sets)
            entry["options"] = sum(len(s["options"]) for s in option_sets)
    output[CATALOGUE] = json.dumps(catalogue, indent=1) + "\n"
    return output


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only report whether the files are current")
    args = parser.parse_args(argv)
    stale = [path for path, text in build().items()
             if not path.is_file() or path.read_text(encoding="utf-8") != text]
    if args.check:
        for path in stale:
            print(f"{path.relative_to(ROOT)} is not what scripts/generate-gpu-identity-v2.py writes")
        return 1 if stale else 0
    for path, text in build().items():
        path.write_text(text, encoding="utf-8")
    print(f"wrote {len(stale)} changed files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
