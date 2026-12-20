#!/usr/bin/env python3
"""
KALI-FOX v8.0 — RTL8188EUS Driver Installer (Self-Healing Edition)
Fully automated installer & health-checker for the TP-Link TL-WN722N V2/V3
Wi-Fi adapter (Realtek RTL8188EUS chipset) on Kali Linux.

Re-run on an existing installation to enter Health Check Mode —
deep-scans every configuration and auto-heals any issues found.

Every step auto-repairs on failure — zero user intervention required.

Usage:
    sudo python3 install_rtl8188eus.py
"""

import os
import sys
import shutil
import subprocess
import platform
import atexit
import time
import glob
import math
import random
import re
from typing import Callable
import unicodedata

try:
    import pwd
except ImportError:
    pwd = None

# ── Rich dependency gate ──────────────────────────────────────────────────────
try:
    from rich import box
    from rich.console import Console
    from rich.panel import Panel
    from rich.text import Text
    from rich.status import Status
    from rich.table import Table
    from rich.rule import Rule
    from rich.align import Align
    from rich.live import Live
    from rich.markup import escape as _rich_escape
    from rich.cells import cell_len as _rich_cell_len
    from rich.progress import (
        Progress,
        SpinnerColumn,
        TextColumn,
        BarColumn,
        TaskProgressColumn,
        TimeElapsedColumn,
    )
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

# ── CLI flags & Runtime state ─────────────────────────────────────────────────
FAST_MODE = "--fast" in sys.argv
PREVIEW_MODE = "--preview-animations" in sys.argv
DIAGNOSE_MODE = "--diagnose" in sys.argv
_preserve_build_dir = False
_blacklist_updated = False


def _bootstrap_rich() -> None:
    """Auto-install 'rich' on first CLI run (never runs on import, preview, or diagnose)."""
    global RICH_AVAILABLE
    if RICH_AVAILABLE or PREVIEW_MODE or DIAGNOSE_MODE or os.environ.get("RICH_AUTO_INSTALL_ATTEMPTED"):
        return

    print("\n  [KALI-FOX] 'rich' library is missing. Installing it automatically for the best UI experience...")
    os.environ["RICH_AUTO_INSTALL_ATTEMPTED"] = "1"
    installed_ok = False
    try:
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            subprocess.run(["apt-get", "update", "-qq"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            r = subprocess.run(["apt-get", "install", "-y", "-qq", "python3-rich"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            installed_ok = r.returncode == 0
        else:
            r = subprocess.run([sys.executable, "-m", "pip", "install", "rich", "--user"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            installed_ok = r.returncode == 0
    except OSError:
        installed_ok = False

    if installed_ok:
        print("  [KALI-FOX] Restarting installer...\n")
        os.execv(sys.executable, [sys.executable, os.path.realpath(__file__), *sys.argv[1:]])
    else:
        print("  [KALI-FOX] Could not auto-install 'rich'. Continuing in plain-text mode.\n")


# ── Constants ─────────────────────────────────────────────────────────────────
REPO_URLS = [
    "https://github.com/gglluukk/rtl8188eus.git",
    "https://github.com/aircrack-ng/rtl8188eus.git",
    "https://github.com/lwfinger/rtl8188eu.git",
]
REPO_URL = REPO_URLS[0]
CLONE_DIR = "/usr/src/rtl8188eus"
BLACKLIST_FILE = "/etc/modprobe.d/realtek.conf"
BLACKLIST_MODULES = ("r8188eu", "rtl8xxxu")
REQUIRED_PACKAGES = [
    "build-essential",
    "libelf-dev",
    "bc",
    "dkms",
    "git",
    "wget",
    "kmod",
    "usbutils",
    "rfkill",
    "iw",
    "iproute2",
    "firmware-realtek",
    "aircrack-ng",
    "wifite",
    "realtek-rtl8188eus-dkms",
]
SUPPORTED_USB_IDS = {
    "2357:010c": "TP-Link TL-WN722N V2/V3/V4 (RTL8188EUS)",
    "0bda:8179": "Realtek RTL8188EUS",
    "0bda:0179": "Realtek RTL8188ETV",
}
OTHER_CHIPSET_USB_IDS = {
    "0cf3:9271": "TP-Link TL-WN722N V1 (Atheros AR9271 — use ath9k_htc + firmware-atheros, NOT 8188eu)",
    "0bda:f179": "Realtek RTL8188FTV (requires rtl8188fu driver, NOT 8188eu)",
    "0bda:818b": "Realtek RTL8192EU (requires 8192eu driver, NOT 8188eu)",
    "2357:010d": "TP-Link Realtek AC adapter (requires rtw88 / 88xxau, NOT 8188eu)",
    "2357:0120": "TP-Link Archer Realtek AC adapter (requires 88xxau / 88x2bu, NOT 8188eu)",
    "0bda:b812": "Realtek RTL8812BU/8822BU (requires rtw88 / 88x2bu, NOT 8188eu)",
}
FIRMWARE_PATTERNS = (
    "/lib/firmware/rtlwifi/rtl8188eufw.bin",
    "/lib/firmware/rtlwifi/rtl8188eufw*.bin",
)
TOTAL_STEPS = 6
FRAC_BLOCKS = ("", "▏", "▎", "▍", "▌", "▋", "▊", "▉")
KO_SUFFIXES = (".ko", ".ko.xz", ".ko.zst", ".ko.gz")

# ── ASCII Art ─────────────────────────────────────────────────────────────────

LOGO_ART = r"""
░██   ░██   ░██████   ░██        ░██████     ░██████████  ░██████   ░██    ░██
░██  ░██   ░██    ░██  ░██         ░██       ░██         ░██   ░██   ░██  ░██
░██░██     ░██    ░██  ░██         ░██       ░██        ░██     ░██   ░██░██
░█████     ░████████   ░██         ░██       ░█████████ ░██     ░██    ░███
░██░██     ░██    ░██  ░██         ░██       ░██        ░██     ░██   ░██░██
░██  ░██   ░██    ░██  ░██         ░██       ░██         ░██   ░██   ░██  ░██
░██   ░██  ░██    ░██  ░█████████░██████     ░██          ░██████   ░██    ░██
"""

MODEL_ART = r"""
░██████████░██                 ░██       ░██ ░███    ░██ ░█████████  ░██████   ░██████  ░███    ░██
    ░██    ░██                 ░██       ░██ ░████   ░██ ░██    ░██ ░██   ░██ ░██   ░██ ░████   ░██
    ░██    ░██                 ░██  ░██  ░██ ░██░██  ░██       ░██        ░██       ░██ ░██░██  ░██
    ░██    ░██         ░██████ ░██ ░████ ░██ ░██ ░██ ░██      ░██     ░█████    ░█████  ░██ ░██ ░██
    ░██    ░██                 ░██░██ ░██░██ ░██  ░██░██     ░██     ░██       ░██      ░██  ░██░██
    ░██    ░██                 ░████   ░████ ░██   ░████     ░██    ░██       ░██       ░██   ░████
    ░██    ░██████████         ░███     ░███ ░██    ░███     ░██    ░████████ ░████████ ░██    ░███
"""

LOGO_ART_COMPACT = r"""
█  █  ██  █    ███     ████  ██  █   █
█ █  █  █ █     █      █    █  █  █ █
██   ████ █     █  ███ ███  █  █   █
█ █  █  █ █     █      █    █  █  █ █
█  █ █  █ ████ ███     █     ██  █   █
"""

MODEL_ART_COMPACT = r"""
█████ █       █   █ █   █ █████  ███   ███  █   █
  █   █       █   █ ██  █    █  █   █ █   █ ██  █
  █   █   ███ █ █ █ █ █ █   █     ██    ██  █ █ █
  █   █       ██ ██ █  ██  █     █     █    █  ██
  █   █████   █   █ █   █  █    █████ █████ █   █
"""

FOX_HAPPY = r"""
      /\_/\
     ( o.o )    ✓ All done!
      > ^ <
     /|   |\
    (_|   |_)
"""

FOX_SAD = r"""
      /\_/\
     ( T_T )    ✗ Something broke...
      > ~ <
     /|   |\
    (_|   |_)
"""

FOX_WORKING = r"""
      /\_/\
     ( •.• )    ⚙ Working...
      > ^ <
     /|   |\
    (_|   |_)
"""

FOX_REPAIR = r"""
      /\_/\
     ( >.< )    🔧 Auto-repairing...
      > ^ <
     /|🔧 |\
    (_|   |_)
"""

# ── TTY-aware output layer ────────────────────────────────────────────────────

IS_TTY = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def _esc(text: str) -> str:
    """Escape Rich markup characters when Rich is available."""
    return _rich_escape(text) if RICH_AVAILABLE else text


def _fallback_cell_len(text: str) -> int:
    """Estimate terminal cell width using stdlib unicodedata."""
    total = 0
    for ch in text:
        if unicodedata.category(ch) in ("Mn", "Me", "Cf"):
            continue
        if unicodedata.east_asian_width(ch) in ("W", "F"):
            total += 2
        else:
            total += 1
    return total


def _cell_len(text: str) -> int:
    """Return display width in terminal cells."""
    if RICH_AVAILABLE:
        return _rich_cell_len(text)
    return _fallback_cell_len(text)


def _pad_right(text: str, width: int) -> str:
    return text + (" " * max(0, width - _cell_len(text)))


def _pad_left(text: str, width: int) -> str:
    return (" " * max(0, width - _cell_len(text))) + text


def _center_cell(text: str, width: int) -> str:
    pad = max(0, width - _cell_len(text))
    left = pad // 2
    right = pad - left
    return (" " * left) + text + (" " * right)


def _term_width(default: int = 80) -> int:
    return max(1, shutil.get_terminal_size(fallback=(default, 24)).columns)


def _clamped_width(cols: int, margin: int = 6, cap: int = 70) -> int:
    return max(1, min(cols - margin, cap))


def _anim_sleep(seconds: float) -> None:
    """Sleep for finite animation frames; no-op when non-TTY, 0.35x in --fast."""
    if not IS_TTY or seconds <= 0:
        return
    time.sleep(seconds * (0.35 if FAST_MODE else 1.0))


def _ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _dot_leader(name: str, target_w: int) -> str:
    return "." * max(2, target_w - _cell_len(name))


def _helix_frame(step: int, width: int = 12) -> tuple[str, str, str]:
    """Generate a single sinusoidal double-helix frame (left strand, rungs, right strand)."""
    phase = step * (math.pi / 4.0)
    mid = (width - 1) / 2.0
    amp = max(2.0, mid - 0.5)
    pos_a = int(round(mid + amp * math.sin(phase)))
    pos_b = int(round(mid + amp * math.sin(phase + math.pi)))
    left, right = min(pos_a, pos_b), max(pos_a, pos_b)
    rung_char = ("═", "─", "·", "─")[step % 4]
    if left == right:
        return (" " * left, "◆", " " * (width - 1 - right))
    lead = " " * left
    middle = rung_char * max(0, right - left - 1)
    tail = " " * max(0, width - 1 - right)
    return (f"{lead}●", middle, f"●{tail}")


def _make_matrix_state(width: int, lines: int) -> tuple[list[int], list[int], list[int]]:
    """Initialize column head positions, speeds, and fading tail lengths."""
    heads = [random.randint(-lines * 2, lines - 1) for _ in range(width)]
    speeds = [random.choice((1, 1, 2)) for _ in range(width)]
    tails = [random.randint(2, max(3, lines)) for _ in range(width)]
    return heads, speeds, tails


class PlainPrinter:
    """Fallback when rich is unavailable or stdout is not a TTY."""

    @staticmethod
    def clear() -> None:
        return

    @staticmethod
    def rule(title: str, *, style: str = "bright_magenta") -> None:  # noqa: ARG004
        print(f"\n── {title} ──\n")

    @staticmethod
    def panel(
        body: str,
        *,
        title: str = "",
        border_style: str = "bright_cyan",  # noqa: ARG004
        padding: tuple[int, int] = (1, 2),  # noqa: ARG004
        double: bool = False,  # noqa: ARG004
    ) -> None:
        if title:
            print(f"\n{'=' * 60}")
            print(f" {title}")
            print("=" * 60)
        print(body)
        if title:
            print("=" * 60)

    @staticmethod
    def info(msg: str) -> None:
        print(f"  [INFO]  {msg}")

    @staticmethod
    def success(msg: str) -> None:
        print(f"  [  OK]  {msg}")

    @staticmethod
    def warn(msg: str) -> None:
        print(f"  [WARN]  {msg}")

    @staticmethod
    def error(msg: str) -> None:
        print(f"  [ ERR]  {msg}", file=sys.stderr)

    @staticmethod
    def repair(msg: str) -> None:
        print(f"  [  FIX] 🔧 {msg}")

    @staticmethod
    def header(_msg: str = "KALI-FOX", *, clear: bool = True) -> None:  # noqa: ARG004
        cols = _term_width()
        art = LOGO_ART_COMPACT if cols < 88 else LOGO_ART
        print(art)
        if cols < 88:
            print("  RTL8188EUS Installer — Self-Healing DKMS Edition")
        else:
            print("  RTL8188EUS Driver Installer for Kali Linux — Self-Healing Edition")
        print("=" * _clamped_width(cols, margin=0, cap=70))

    @staticmethod
    def step_header(msg: str) -> None:
        print(f"\n── {msg} ──")

    @staticmethod
    def phase(step: int, msg: str) -> None:
        bar = "█" * step + "░" * max(0, TOTAL_STEPS - step)
        print(f"\n  [{bar}]  Phase {step}/{TOTAL_STEPS} — {msg}")

    @staticmethod
    def summary(rows: list[tuple[str, str]]) -> None:
        label_w = max([24] + [_cell_len(label) for label, _ in rows])
        status_w = max([12] + [_cell_len(status) for _, status in rows])
        inner_w = label_w + status_w + 9
        print(f"\n┌{'─' * inner_w}┐")
        for label, status in rows:
            tag = "✓" if "success" in status.lower() else ("🔧" if "repair" in status.lower() else "✗")
            left = _pad_right(label, label_w)
            right = _pad_left(status, status_w)
            print(f"│  {_pad_right(tag, 2)}  {left}  {right} │")
        print(f"└{'─' * inner_w}┘")

    @staticmethod
    def fox(variant: str = "happy") -> None:
        art = {"happy": FOX_HAPPY, "sad": FOX_SAD, "working": FOX_WORKING, "repair": FOX_REPAIR}
        print(art.get(variant, FOX_HAPPY))

    @staticmethod
    def disclaimer() -> None:
        title = "DISCLAIMER"
        lines = [
            "Installs drivers for TP-Link TL-WN722N V2/V3 (RTL8188EUS).",
            "Requires Kali Linux with root privileges.",
            "This will blacklist r8188eu & rtl8xxxu and build 8188eu.",
            "All errors are auto-repaired — no user input needed.",
        ]
        content_w = max([_cell_len(title)] + [_cell_len(line) for line in lines])
        inner_w = content_w + 4
        print(f"\n┌{'─' * inner_w}┐")
        print(f"│  {_center_cell(title, content_w)}  │")
        for line in lines:
            print(f"│  {_pad_right(line, content_w)}  │")
        print(f"└{'─' * inner_w}┘")

    @staticmethod
    def typewriter(msg: str) -> None:
        clean = msg[2:] if msg.startswith("  ") else msg
        if not IS_TTY or FAST_MODE:
            print(f"  {clean}")
            return
        sys.stdout.write("  ")
        for ch in clean:
            sys.stdout.write(ch)
            sys.stdout.flush()
            _anim_sleep(0.015)
        print()

    @staticmethod
    def globe_spin(message: str, duration: float = 1.2) -> None:
        if not IS_TTY:
            print(f"  🌍  {message}")
            return
        frames = ("🌍", "🌎", "🌏")
        effective = max(0.0, duration) * (0.35 if FAST_MODE else 1.0)
        end = time.monotonic() + effective
        idx = 0
        while True:
            now = time.monotonic()
            if now >= end:
                break
            sys.stdout.write(f"\r  {frames[idx % len(frames)]}  {message}\033[K")
            sys.stdout.flush()
            idx += 1
            time.sleep(min(0.15, end - now))
        print()

    @staticmethod
    def model_banner() -> None:
        cols = _term_width()
        print(MODEL_ART_COMPACT if cols < 100 else MODEL_ART)

    @staticmethod
    def repair_animation(message: str, duration: float = 1.0) -> None:
        if not IS_TTY:
            print(f"  🔧  {message}")
            return
        icons = ("🔧", "🔩", "🔨", "⚡")
        effective = max(0.0, duration) * (0.35 if FAST_MODE else 1.0)
        end = time.monotonic() + effective
        idx = 0
        while True:
            now = time.monotonic()
            if now >= end:
                break
            sys.stdout.write(f"\r  {icons[idx % len(icons)]}  {message}\033[K")
            sys.stdout.flush()
            idx += 1
            time.sleep(min(0.12, end - now))
        print()

    @staticmethod
    def matrix_rain(lines: int = 6) -> None:
        """Brief matrix-style hex rain — plain text TTY-safe fallback."""
        if not IS_TTY or lines <= 0:
            return
        hex_chars = "0123456789ABCDEF"
        width = _clamped_width(_term_width(), margin=4, cap=76)
        for _ in range(lines):
            row = "".join(random.choice(hex_chars) for _ in range(width))
            print(f"  {row}")
            _anim_sleep(0.06)
        for _ in range(lines):
            sys.stdout.write("\033[A\033[K")
        sys.stdout.flush()

    @staticmethod
    def scan_sweep(label: str, items: list[tuple[str, bool]]) -> None:
        """Render each check item with a scanning cursor (TTY only), then result."""
        name_w = max(8, _clamped_width(_term_width(), margin=18, cap=50))
        print(f"\n  ── {label} ──")
        for name, passed in items:
            leader = _dot_leader(name, name_w)
            if IS_TTY:
                for sc in ("▸", "▹"):
                    sys.stdout.write(f"\r  {sc} {name}{leader} [ ... ]\033[K")
                    sys.stdout.flush()
                    _anim_sleep(0.05)
                sys.stdout.write("\r\033[K")
            tag = "✓ OK" if passed else "✗ FAIL"
            print(f"  ▸ {name}{leader} [{tag}]")
        print()

    @staticmethod
    def scan_sweep_live(
        label: str,
        checks: list[Callable[[], tuple[str, bool, str]]],
    ) -> list[tuple[str, bool, str]]:
        """Execute each check live and print the result row."""
        name_w = max(8, _clamped_width(_term_width(), margin=18, cap=50))
        results: list[tuple[str, bool, str]] = []
        print(f"\n  ── {label} ──")
        for idx, check_fn in enumerate(checks, start=1):
            if IS_TTY:
                sys.stdout.write(f"\r  ▸ Check {idx}/{len(checks)} [ ... ]\033[K")
                sys.stdout.flush()
            name, passed, detail = check_fn()
            results.append((name, passed, detail))
            leader = _dot_leader(name, name_w)
            if IS_TTY:
                sys.stdout.write(f"\r  ▸ {name}{leader} [ ... ]\033[K")
                sys.stdout.flush()
                _anim_sleep(0.04)
                sys.stdout.write("\r\033[K")
            tag = "✓ OK" if passed else "✗ FAIL"
            print(f"  ▸ {name}{leader} [{tag}]")
        print()
        return results

    @staticmethod
    def wipe_transition(label: str) -> None:
        """Horizontal bar wipe that reveals a section title."""
        width = _clamped_width(_term_width(), margin=6, cap=70)
        if IS_TTY:
            total_frames = 14
            for frame in range(total_frames):
                prog = _ease_out_cubic(frame / max(1, total_frames - 1))
                filled = max(1, int(round(prog * width)))
                sys.stdout.write(f"\r  {'━' * max(0, filled - 1)}▸\033[K")
                sys.stdout.flush()
                _anim_sleep(1.0 / 30.0)
            sys.stdout.write(f"\r  {'━' * width}\033[K\n")
        else:
            print(f"  {'━' * width}")
        print(f"  ◆ {label}")
        print(f"  {'━' * width}")

    @staticmethod
    def pulse_text(msg: str) -> None:
        """Text emphasis effect — plain text prints cleanly."""
        print(f"  ★ {msg}")

    @staticmethod
    def countdown_bar(seconds: int = 10, *, scale_fast: bool = True) -> bool:
        """Visual countdown bar that drains from full to empty. Returns False on Ctrl+C."""
        cols = _term_width()
        width = max(6, min(cols - 22, 30)) if cols > 12 else max(1, cols - 2)
        if not IS_TTY or seconds <= 0:
            if not IS_TTY:
                print(f"  [{'░' * width}]  Countdown skipped (plain/non-TTY mode).")
            else:
                print(f"  [{'░' * width}]  Rebooting now...")
            return True

        effective = seconds * (0.35 if (FAST_MODE and scale_fast) else 1.0)
        end = time.monotonic() + effective
        try:
            while True:
                now = time.monotonic()
                remaining = max(0.0, end - now)
                if remaining <= 0.0:
                    break
                frac = remaining / effective
                filled = int(round(frac * width))
                bar = "█" * filled + "░" * max(0, width - filled)
                secs_left = int(math.ceil(remaining))
                sys.stdout.write(f"\r  [{bar}]  {secs_left}s remaining\033[K")
                sys.stdout.flush()
                time.sleep(min(0.2, remaining))
            sys.stdout.write(f"\r  [{'░' * width}]  Rebooting now...     \n")
            sys.stdout.flush()
            return True
        except KeyboardInterrupt:
            print()
            return False

    @staticmethod
    def success_burst(msg: str) -> None:
        """Rapid symbol cascade converging to a centered message."""
        cols = _term_width()
        width = _clamped_width(cols, margin=4, cap=70)
        if IS_TTY:
            symbols = ("✦", "✧", "★", "⚡", "✦", "✧")
            for sym in symbols:
                sym_w = max(1, _cell_len(sym))
                repeat = max(1, width // sym_w)
                line = (sym * repeat) + (" " * max(0, width - repeat * sym_w))
                sys.stdout.write(f"\r  {line}\033[K")
                sys.stdout.flush()
                _anim_sleep(0.06)
            sys.stdout.write("\r\033[K")
        banner_msg = f"⚡ {msg} ⚡"
        if _cell_len(banner_msg) + 2 <= width:
            print(f"  {_center_cell(banner_msg, width)}")
        else:
            print(f"  {banner_msg}")
        print()

    @staticmethod
    def dna_helix(msg: str, duration: float = 1.0) -> None:
        """Finite sinusoidal double-helix animation revealing a message."""
        if not IS_TTY:
            print(f"  ▼  {msg}")
            return
        frames = 14
        delay = max(0.0, duration) / frames
        for i in range(frames):
            left, mid, right = _helix_frame(i, width=10)
            sys.stdout.write(f"\r  {left}{mid}{right}  {msg}\033[K")
            sys.stdout.flush()
            _anim_sleep(delay)
        sys.stdout.write("\r\033[K")
        print(f"  ▼  {msg}")


class RichPrinter:
    """Vibrant, responsive, one-shot animated Cyber TUI powered by rich."""

    def __init__(self) -> None:
        self.console = Console()

    def clear(self) -> None:
        self.console.clear()

    def rule(self, title: str, *, style: str = "bright_magenta") -> None:
        self.console.print()
        self.console.print(Rule(f"[bold bright_cyan] {_esc(title)} [/bold bright_cyan]", style=style))
        self.console.print()

    def panel(
        self,
        body: str,
        *,
        title: str = "",
        border_style: str = "bright_cyan",
        padding: tuple[int, int] = (1, 2),
        double: bool = False,
    ) -> None:
        self.console.print()
        self.console.print(Panel(
            body,
            title=title or None,
            border_style=border_style,
            box=box.DOUBLE if double else box.ROUNDED,
            padding=padding,
        ))

    def info(self, msg: str) -> None:
        line = Text()
        line.append("  ")
        line.append("⚡ INFO", style="bold bright_cyan")
        line.append("  ")
        line.append(msg, style="white")
        self.console.print(line)

    def success(self, msg: str) -> None:
        line = Text()
        line.append("  ")
        line.append(" ✓ OK ", style="bold black on bright_green")
        line.append("  ")
        line.append(msg, style="bold bright_green")
        self.console.print(line)

    def warn(self, msg: str) -> None:
        line = Text()
        line.append("  ")
        line.append(" ⚠ WARN ", style="bold black on bright_yellow")
        line.append("  ")
        line.append(msg, style="bold bright_yellow")
        self.console.print(line)

    def error(self, msg: str) -> None:
        line = Text()
        line.append("  ")
        line.append(" ✗ FAIL ", style="bold white on red")
        line.append("  ")
        line.append(msg, style="bold bright_red")
        self.console.print(line)

    def repair(self, msg: str) -> None:
        line = Text()
        line.append("  ")
        line.append(" 🔧 REPAIR ", style="bold white on bright_magenta")
        line.append("  ")
        line.append(msg, style="bold bright_magenta")
        self.console.print(line)

    def header(self, _msg: str = "KALI-FOX", *, clear: bool = True) -> None:
        if clear:
            self.console.clear()

        cols = max(1, self.console.width)
        compact = cols < 88
        art_lines = (LOGO_ART_COMPACT if compact else LOGO_ART).strip().splitlines()
        logo_colors = ("bright_magenta", "magenta1", "violet", "bright_cyan", "cyan1", "bright_green", "bright_yellow")

        def _build_panel(visible_rows: int) -> Panel:
            logo_text = Text()
            for idx, art_line in enumerate(art_lines):
                if idx < visible_rows:
                    c = logo_colors[idx % len(logo_colors)]
                    logo_text.append(f"{art_line}\n", style=f"bold {c}")
                else:
                    logo_text.append("\n")

            if compact:
                subtitle = Text("RTL8188EUS Installer — Self-Healing DKMS", style="bold bright_white")
                credits_notice = Text("Credits: aircrack-ng · gglluukk · lwfinger | cid-moosa", style="dim cyan")
                panel_sub = "[bold black on bright_cyan] Auto · Self-Healing · Zero Prompts [/bold black on bright_cyan]"
            else:
                subtitle = Text("RTL8188EUS Driver Installer — Self-Healing DKMS Edition", style="bold bright_white")
                credits_notice = Text("Driver Rights & Credits: aircrack-ng · gglluukk · lwfinger | Created by cid-moosa", style="dim cyan")
                panel_sub = "[bold black on bright_cyan] Fully Automated · Self-Cleaning · Zero Prompts [/bold black on bright_cyan]"

            content = Text()
            content.append_text(logo_text)
            content.append("\n")
            content.append_text(subtitle)
            content.append("\n")
            content.append_text(credits_notice)

            return Panel(
                Align.center(content),
                border_style="bold bright_magenta",
                box=box.DOUBLE,
                padding=(1, 1 if compact else 2),
                title="[bold black on bright_magenta] 🦊 KALI-FOX v8.0 [/bold black on bright_magenta]",
                subtitle=panel_sub,
            )

        if IS_TTY:
            with Live(console=self.console, refresh_per_second=25, transient=True) as live:
                for rows in range(1, len(art_lines) + 1):
                    live.update(_build_panel(rows))
                    _anim_sleep(0.05)

        self.console.print(_build_panel(len(art_lines)))

    def step_header(self, msg: str) -> None:
        self.console.print()
        self.console.print(Rule(f"[bold black on bright_yellow] {_esc(msg)} [/bold black on bright_yellow]", style="bold bright_cyan"))

    def phase(self, step: int, msg: str) -> None:
        self.console.print()
        cols = max(1, self.console.width)
        bar_w = max(6, min(cols - 56, 20))
        columns: list[object] = [
            SpinnerColumn(spinner_name="dots", style="bright_magenta"),
            TextColumn("[bold bright_cyan]Phase {task.fields[step]}/{task.fields[step_total]}[/bold bright_cyan]"),
            BarColumn(
                bar_width=bar_w,
                style="dim",
                complete_style="bold bright_magenta",
                finished_style="bold bright_green",
            ),
            TaskProgressColumn(),
        ]
        if cols >= 92:
            columns.append(TimeElapsedColumn())
        columns.append(TextColumn("[bold bright_yellow]{task.description}[/bold bright_yellow]"))

        with Progress(*columns, console=self.console, transient=False) as progress:  # type: ignore[arg-type]
            start_val = max(0, step - 1)
            task_id = progress.add_task(
                _esc(msg),
                total=TOTAL_STEPS,
                completed=start_val,
                step=step,
                step_total=TOTAL_STEPS,
            )
            if IS_TTY and step > start_val:
                frames = 5
                for i in range(1, frames + 1):
                    progress.update(task_id, completed=start_val + (step - start_val) * (i / frames))
                    _anim_sleep(0.03)
            progress.update(task_id, completed=step)

    def summary(self, rows: list[tuple[str, str]]) -> None:
        cols = max(1, self.console.width)
        step_min = min(36, max(16, cols - 30))
        status_min = min(22, max(12, cols - step_min - 8))
        table = Table(
            title="[bold black on bright_cyan] ⚡ INSTALLATION SUMMARY DASHBOARD ⚡ [/bold black on bright_cyan]",
            show_header=True,
            header_style="bold bright_white on dark_blue",
            border_style="bold bright_magenta",
            box=box.HEAVY_EDGE,
            title_style="bold",
            padding=(0, 1 if cols < 80 else 2),
            show_lines=True,
        )
        table.add_column("Step", style="bold white", min_width=step_min)
        table.add_column("Status", justify="center", min_width=status_min)
        for label, status in rows:
            if "success" in status.lower():
                color = "bold black on bright_green"
                icon = "✅"
            elif "repair" in status.lower():
                color = "bold white on bright_magenta"
                icon = "🔧"
            else:
                color = "bold white on red"
                icon = "❌"
            table.add_row(
                Text(f"  {label}", style="bold white"),
                Text(f" {icon} {status} ", style=color),
            )
        self.console.print()
        self.console.print(table)
        self.console.print()

    def fox(self, variant: str = "happy") -> None:
        art_map = {"happy": FOX_HAPPY, "sad": FOX_SAD, "working": FOX_WORKING, "repair": FOX_REPAIR}
        art = art_map.get(variant, FOX_HAPPY)
        color = {
            "happy": "bright_green",
            "sad": "bright_red",
            "working": "bright_cyan",
            "repair": "bright_magenta",
        }.get(variant, "white")

        def _render_fox(text_art: str) -> Text:
            t = Text()
            for line in text_art.strip("\r\n").splitlines():
                t.append(f"  {line}\n", style=f"bold {color}")
            return t

        if IS_TTY and variant in ("happy", "working"):
            eye = "o.o" if variant == "happy" else "•.•"
            blink_art = art.replace(eye, "-.-", 1)
            with Live(console=self.console, refresh_per_second=10, transient=True) as live:
                live.update(_render_fox(art))
                _anim_sleep(0.16)
                live.update(_render_fox(blink_art))
                _anim_sleep(0.16)

        self.console.print(_render_fox(art), end="")
        self.console.print()

    def disclaimer(self) -> None:
        disclaimer_text = (
            "[bold white]Installs drivers for TP-Link TL-WN722N V2/V3 (RTL8188EUS).[/bold white]\n"
            "[bold cyan]Requires Kali Linux with root privileges.[/bold cyan]\n"
            "[bold yellow]Blacklists stock r8188eu & rtl8xxxu drivers to prevent conflicts.[/bold yellow]\n\n"
            "[bold black on bright_green] ✦ All errors auto-repaired — zero user prompts required. [/bold black on bright_green]"
        )
        panel = Panel(
            disclaimer_text,
            title="[bold black on bright_yellow] ⚠ KALI-FOX SYSTEM DISCLAIMER [/bold black on bright_yellow]",
            border_style="bold bright_yellow",
            box=box.ROUNDED,
            padding=(1, 2),
        )
        self.console.print(panel)
        self.console.print()

    def typewriter(self, msg: str) -> None:
        clean = msg[2:] if msg.startswith("  ") else msg
        if not IS_TTY or FAST_MODE or len(clean) == 0:
            line = Text("  ")
            line.append(clean, style="bold bright_cyan")
            self.console.print(line)
            return

        with Live(console=self.console, refresh_per_second=30, transient=True) as live:
            for idx in range(1, len(clean) + 1):
                frame = Text("  ")
                frame.append(clean[:idx], style="bold bright_cyan")
                frame.append("▌", style="bold bright_white")
                live.update(frame)
                _anim_sleep(0.008)
        final = Text("  ")
        final.append(clean, style="bold bright_cyan")
        self.console.print(final)

    def globe_spin(self, message: str, duration: float = 1.2) -> None:
        frames = ("🌍", "🌎", "🌏")
        effective = max(0.0, duration) * (0.35 if FAST_MODE else 1.0)
        with Live(console=self.console, refresh_per_second=12, transient=True) as live:
            end = time.monotonic() + effective
            idx = 0
            while True:
                now = time.monotonic()
                if now >= end:
                    break
                frame = Text()
                frame.append(f"  {frames[idx % len(frames)]}  ")
                frame.append(message, style="bold cyan")
                live.update(frame)
                idx += 1
                time.sleep(min(0.1, end - now))

    def model_banner(self) -> None:
        cols = max(1, self.console.width)
        art = MODEL_ART_COMPACT if cols < 100 else MODEL_ART
        self.console.print()
        for line in art.strip().splitlines():
            self.console.print(Text(line, style="bold bright_cyan"))
        self.console.print()

    def repair_animation(self, message: str, duration: float = 1.0) -> None:
        icons = ("🔧", "🔩", "🔨", "⚡")
        effective = max(0.0, duration) * (0.35 if FAST_MODE else 1.0)
        with Live(console=self.console, refresh_per_second=12, transient=True) as live:
            end = time.monotonic() + effective
            idx = 0
            while True:
                now = time.monotonic()
                if now >= end:
                    break
                frame = Text()
                frame.append(f"  {icons[idx % len(icons)]}  ")
                frame.append(message, style="bold bright_magenta")
                live.update(frame)
                idx += 1
                time.sleep(min(0.1, end - now))

    def matrix_rain(self, lines: int = 6) -> None:
        """Finite vertical falling Matrix rain with bright heads and fading tails."""
        if lines <= 0:
            return
        cols = max(1, self.console.width)
        width = _clamped_width(cols, margin=4, cap=76)
        glyphs = "0123456789ABCDEF#$%*+=:."
        heads, speeds, tails = _make_matrix_state(width, lines)
        frames = 14
        with Live(console=self.console, refresh_per_second=24, transient=True) as live:
            for _ in range(frames):
                display = Text()
                for row in range(lines):
                    display.append("  ")
                    for col in range(width):
                        dist = heads[col] - row
                        if dist == 0:
                            display.append(random.choice(glyphs), style="bold bright_white")
                        elif 1 <= dist <= tails[col]:
                            ratio = dist / tails[col]
                            if ratio < 0.35:
                                style = "bold bright_green"
                            elif ratio < 0.65:
                                style = "green"
                            elif ratio < 0.85:
                                style = "cyan"
                            else:
                                style = "dim green"
                            display.append(random.choice(glyphs), style=style)
                        else:
                            display.append(" ")
                    if row < lines - 1:
                        display.append("\n")
                live.update(display)
                for col in range(width):
                    heads[col] += speeds[col]
                    if heads[col] - tails[col] > lines:
                        heads[col] = random.randint(-lines, -1)
                        speeds[col] = random.choice((1, 1, 2))
                        tails[col] = random.randint(2, max(3, lines))
                _anim_sleep(0.05)

    def _print_scan_result(self, name: str, passed: bool, name_w: int) -> None:
        leader = _dot_leader(name, name_w)
        row = Text()
        if passed:
            row.append("  ✓  ", style="bold bright_green")
            row.append(name, style="white")
            row.append(leader, style="dim")
            row.append("  ")
            row.append(" PASS ", style="bold black on bright_green")
        else:
            row.append("  ✗  ", style="bold bright_red")
            row.append(name, style="white")
            row.append(leader, style="dim")
            row.append("  ")
            row.append(" FAIL ", style="bold white on red")
        self.console.print(row)

    def scan_sweep(self, label: str, items: list[tuple[str, bool]]) -> None:
        """Render each check item one-by-one with animated scanning cursor."""
        cols = max(1, self.console.width)
        name_w = max(8, _clamped_width(cols, margin=18, cap=52))
        self.console.print()
        self.console.print(Rule(f"[bold bright_cyan] {_esc(label)} [/bold bright_cyan]", style="bright_magenta"))
        self.console.print()
        for name, passed in items:
            leader = _dot_leader(name, name_w)
            with Live(console=self.console, refresh_per_second=18, transient=True) as live:
                for sc in ("▸", "▹", "▸"):
                    frame = Text()
                    frame.append(f"  {sc}  ", style="bold bright_yellow")
                    frame.append(name, style="dim")
                    frame.append(leader, style="dim")
                    frame.append("  scanning", style="bright_yellow")
                    live.update(frame)
                    _anim_sleep(0.055)
            self._print_scan_result(name, passed, name_w)
        self.console.print()

    def scan_sweep_live(
        self,
        label: str,
        checks: list[Callable[[], tuple[str, bool, str]]],
    ) -> list[tuple[str, bool, str]]:
        """Execute each check live during its scanning animation."""
        cols = max(1, self.console.width)
        name_w = max(8, _clamped_width(cols, margin=18, cap=52))
        results: list[tuple[str, bool, str]] = []
        self.console.print()
        self.console.print(Rule(f"[bold bright_cyan] {_esc(label)} [/bold bright_cyan]", style="bright_magenta"))
        self.console.print()
        for idx, check_fn in enumerate(checks, start=1):
            with Live(console=self.console, refresh_per_second=18, transient=True) as live:
                pending = Text()
                pending.append("  ▸  ", style="bold bright_yellow")
                pending.append(f"Check {idx}/{len(checks)}", style="dim")
                pending.append("  scanning...", style="bright_yellow")
                live.update(pending)
                name, passed, detail = check_fn()
                leader = _dot_leader(name, name_w)
                done = Text()
                done.append("  ▹  ", style="bold bright_yellow")
                done.append(name, style="dim")
                done.append(leader, style="dim")
                done.append("  scanning", style="bright_yellow")
                live.update(done)
                _anim_sleep(0.06)
            results.append((name, passed, detail))
            self._print_scan_result(name, passed, name_w)
        self.console.print()
        return results

    def wipe_transition(self, label: str) -> None:
        """Smooth eased horizontal gradient wipe revealing a section title."""
        width = _clamped_width(max(1, self.console.width), margin=6, cap=70)
        wipe_colors = ("bright_magenta", "magenta1", "bright_cyan", "cyan1", "bright_green")
        chunk_size = max(1, math.ceil(width / len(wipe_colors)))

        def _gradient_bar(length: int) -> Text:
            bar = Text("  ")
            remaining = length
            pos = 0
            while remaining > 0:
                color = wipe_colors[(pos // chunk_size) % len(wipe_colors)]
                take = min(chunk_size, remaining)
                bar.append("━" * take, style=f"bold {color}")
                pos += take
                remaining -= take
            return bar

        total_frames = 15
        with Live(console=self.console, refresh_per_second=30, transient=True) as live:
            for frame in range(total_frames):
                prog = _ease_out_cubic(frame / max(1, total_frames - 1))
                filled = max(1, int(round(prog * width)))
                bar = _gradient_bar(max(0, filled - 1))
                bar.append("▸", style="bold bright_white")
                live.update(bar)
                _anim_sleep(1.0 / 30.0)

        full_bar = _gradient_bar(width)
        self.console.print(full_bar)
        title_line = Text("  ")
        title_line.append("◆", style="bold bright_white")
        title_line.append(" ")
        title_line.append(label, style="bold bright_cyan")
        self.console.print(title_line)
        self.console.print(full_bar)

    def pulse_text(self, msg: str) -> None:
        """7-frame finite glow ramp escaping markup."""
        ramp = (
            ("dim cyan", "dim"),
            ("cyan", "dim cyan"),
            ("bright_cyan", "cyan"),
            ("bold bright_white", "bold bright_white"),
            ("bold bright_green", "bold bright_green"),
            ("green", "green"),
            ("bold bright_green", "bold bright_green"),
        )
        with Live(console=self.console, refresh_per_second=20, transient=True) as live:
            for text_style, icon_style in ramp:
                frame = Text("  ")
                frame.append("★", style=icon_style)
                frame.append("  ")
                frame.append(msg, style=text_style)
                live.update(frame)
                _anim_sleep(0.06)
        final = Text("  ")
        final.append("★", style="bold bright_green")
        final.append("  ")
        final.append(msg, style="bold bright_green")
        self.console.print(final)

    def countdown_bar(self, seconds: int = 10, *, scale_fast: bool = True) -> bool:
        """Smooth ~12 Hz fractional-block countdown bar. Returns False on Ctrl+C."""
        cols = max(1, self.console.width)
        width = max(6, min(cols - 24, 30)) if cols > 12 else max(1, cols - 2)
        if not IS_TTY or seconds <= 0:
            final = Text()
            final.append("  [", style="bold white")
            final.append("░" * width, style="dim")
            final.append("]  ", style="bold white")
            final.append("Rebooting now...", style="bold bright_magenta")
            self.console.print(final)
            return True

        effective = seconds * (0.35 if (FAST_MODE and scale_fast) else 1.0)
        end = time.monotonic() + effective
        try:
            with Live(console=self.console, refresh_per_second=15, transient=False) as live:
                while True:
                    now = time.monotonic()
                    remaining = max(0.0, end - now)
                    if remaining <= 0.0:
                        break
                    pct = remaining / effective
                    if pct > 0.6:
                        bar_color = "bright_green"
                    elif pct > 0.3:
                        bar_color = "bright_yellow"
                    else:
                        bar_color = "bright_red"
                    units = pct * width
                    full = min(width, int(units))
                    part_idx = 0 if full >= width else int((units - full) * 8)
                    partial = FRAC_BLOCKS[part_idx]
                    empty_count = max(0, width - full - (1 if partial else 0))

                    bar = Text()
                    bar.append("  [", style="bold white")
                    bar.append("█" * full + partial, style=f"bold {bar_color}")
                    bar.append("░" * empty_count, style="dim")
                    bar.append("]  ", style="bold white")
                    bar.append(f"{int(math.ceil(remaining))}s", style=f"bold {bar_color}")
                    bar.append(" remaining", style="dim")
                    live.update(bar)
                    time.sleep(min(1.0 / 12.0, remaining))

                final = Text()
                final.append("  [", style="bold white")
                final.append("░" * width, style="dim")
                final.append("]  ", style="bold white")
                final.append("Rebooting now...", style="bold bright_magenta")
                live.update(final)
            return True
        except KeyboardInterrupt:
            self.console.print()
            return False

    def success_burst(self, msg: str) -> None:
        """Rapid cell-width-balanced symbol cascade converging to a centered message."""
        cols = max(1, self.console.width)
        width = _clamped_width(cols, margin=4, cap=70)
        symbols = ("✦", "✧", "★", "⚡", "✦", "✧")
        burst_colors = ("bright_magenta", "bright_cyan", "bright_yellow", "bright_green", "bright_white", "bright_magenta")
        with Live(console=self.console, refresh_per_second=20, transient=True) as live:
            for idx, sym in enumerate(symbols):
                sym_w = max(1, _cell_len(sym))
                repeat = max(1, width // sym_w)
                pad = max(0, width - repeat * sym_w)
                burst = Text("  ")
                color = burst_colors[idx % len(burst_colors)]
                burst.append((sym * repeat) + (" " * pad), style=f"bold {color}")
                live.update(burst)
                _anim_sleep(0.065)
        self.console.print()
        banner = Text()
        banner.append("⚡ ", style="bold bright_yellow")
        banner.append(msg, style="bold bright_green")
        banner.append(" ⚡", style="bold bright_yellow")
        self.console.print(Align.center(banner))
        self.console.print()

    def dna_helix(self, msg: str, duration: float = 1.0) -> None:
        """Finite sinusoidal double-helix animation revealing a message."""
        frames = 14
        delay = max(0.0, duration) / frames
        strand_colors = ("bright_magenta", "magenta1", "bright_cyan", "cyan1", "bright_green")
        with Live(console=self.console, refresh_per_second=20, transient=True) as live:
            for i in range(frames):
                left, mid, right = _helix_frame(i, width=10)
                c1 = strand_colors[i % len(strand_colors)]
                c2 = strand_colors[(i + 2) % len(strand_colors)]
                frame = Text("  ")
                frame.append(left, style=f"bold {c1}")
                frame.append(mid, style="dim bright_white")
                frame.append(right, style=f"bold {c2}")
                frame.append("  ")
                frame.append(msg, style="bold bright_magenta")
                live.update(frame)
                _anim_sleep(delay)
        final = Text("  ▼  ", style="bold bright_magenta")
        final.append(msg, style="bold bright_magenta")
        self.console.print(final)


ui: "PlainPrinter | RichPrinter"
if RICH_AVAILABLE and IS_TTY:
    ui = RichPrinter()
else:
    ui = PlainPrinter()


# ── Spinner context manager ──────────────────────────────────────────────────
class SpinnerContext:
    """Wraps rich.status.Status on the shared ui.console; falls back to plain print."""

    def __init__(self, message: str, spinner: str = "dots") -> None:
        self.message = message
        self.spinner = spinner
        self._status: "Status | None" = None

    def __enter__(self) -> "SpinnerContext":
        if isinstance(ui, RichPrinter) and IS_TTY:
            self._status = ui.console.status(
                f"[bold cyan]{_esc(self.message)}[/bold cyan]",
                spinner=self.spinner,
                spinner_style="bright_magenta",
            )
            self._status.__enter__()
        else:
            print(f"  ⏳  {self.message} ...")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:  # noqa: ANN001
        if self._status is not None:
            self._status.__exit__(exc_type, exc_val, exc_tb)


# ── Helpers ───────────────────────────────────────────────────────────────────

def run_cmd(
    cmd: list[str],
    *,
    cwd: str | None = None,
    capture: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Execute a shell command and return the result. Gracefully catches FileNotFoundError if executable missing."""
    try:
        return subprocess.run(
            cmd,
            cwd=cwd,
            text=True,
            capture_output=capture,
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=127,
            stdout="",
            stderr=f"Command '{cmd[0]}' not found on system",
        )


def get_kernel_release() -> str:
    return platform.release()


def _is_module_loaded(mod_name: str, lsmod_stdout: str | None = None) -> bool:
    """Return True only when mod_name matches column 1 of an lsmod line exactly."""
    if lsmod_stdout is None:
        lsmod_stdout = run_cmd(["lsmod"]).stdout or ""
    for line in lsmod_stdout.splitlines():
        parts = line.split()
        if parts and parts[0] == mod_name:
            return True
    return False


def _find_custom_ko_files(kernel: str | None = None) -> list[str]:
    """Return paths matching only custom 8188eu kernel modules (never stock r8188eu or .cmd/.bak files)."""
    target_kernel = kernel or get_kernel_release()
    matches = glob.glob(f"/lib/modules/{target_kernel}/**/8188eu.ko*", recursive=True)
    return [p for p in matches if p.endswith(KO_SUFFIXES)]


def _blacklist_entry_present(content: str, module_name: str) -> bool:
    """Return True only for an uncommented exact 'blacklist <module_name>' directive."""
    for raw_line in content.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        parts = line.split()
        if len(parts) == 2 and parts[0] == "blacklist" and parts[1] == module_name:
            return True
    return False


def _ensure_blacklist_entries(modules: tuple[str, ...] = BLACKLIST_MODULES) -> list[str]:
    """Append any missing blacklist directives without overwriting existing rules."""
    modprobe_dir = os.path.dirname(BLACKLIST_FILE)
    os.makedirs(modprobe_dir, exist_ok=True)

    existing_content = ""
    if os.path.isfile(BLACKLIST_FILE):
        with open(BLACKLIST_FILE, "r", encoding="utf-8", errors="ignore") as fh:
            existing_content = fh.read()

    to_add = [mod for mod in modules if not _blacklist_entry_present(existing_content, mod)]
    if not to_add:
        return []

    prefix = "\n" if existing_content and not existing_content.endswith("\n") else ""
    with open(BLACKLIST_FILE, "a", encoding="utf-8") as fh:
        if prefix:
            fh.write(prefix)
        for mod in to_add:
            fh.write(f"blacklist {mod}\n")
    return to_add


def _detect_wireless_interfaces(*, include_fallback: bool = True) -> list[str]:
    """Detect wireless interfaces via iw, iwconfig, or /sys/class/net."""
    ifaces: list[str] = []
    try:
        if shutil.which("iw"):
            r = run_cmd(["iw", "dev"])
            for line in (r.stdout or "").splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[0] == "Interface":
                    ifaces.append(parts[1])
        if not ifaces and shutil.which("iwconfig"):
            r = run_cmd(["iwconfig"])
            for line in (r.stdout or "").splitlines():
                if line and not line.startswith(" ") and "no wireless" not in line:
                    ifaces.append(line.split()[0])
        if not ifaces and os.path.exists("/sys/class/net"):
            for entry in sorted(os.listdir("/sys/class/net")):
                if os.path.exists(f"/sys/class/net/{entry}/wireless") or entry.startswith("wlan"):
                    ifaces.append(entry)
    except OSError:
        pass
    if ifaces:
        return list(dict.fromkeys(ifaces))
    return ["wlan0"] if include_fallback else []


def _detect_usb_adapters() -> list[tuple[str, str, str]]:
    """Inspect lsusb for TP-Link / Realtek Wi-Fi adapters.

    Returns list of (vid_pid, description, kind) where kind is
    'supported', 'other_known', or 'realtek_or_tplink'.
    """
    if not shutil.which("lsusb"):
        return []
    r = run_cmd(["lsusb"])
    if r.returncode != 0:
        return []
    found: list[tuple[str, str, str]] = []
    for line in (r.stdout or "").splitlines():
        m = re.search(r"\bID\s+([0-9a-fA-F]{4}:[0-9a-fA-F]{4})\s*(.*)", line)
        if not m:
            continue
        vid_pid = m.group(1).lower()
        desc = m.group(2).strip()
        if vid_pid in SUPPORTED_USB_IDS:
            found.append((vid_pid, desc or SUPPORTED_USB_IDS[vid_pid], "supported"))
        elif vid_pid in OTHER_CHIPSET_USB_IDS:
            found.append((vid_pid, OTHER_CHIPSET_USB_IDS[vid_pid], "other_known"))
        elif vid_pid.startswith(("0bda:", "2357:")):
            found.append((vid_pid, desc or "Unknown Realtek/TP-Link USB device", "realtek_or_tplink"))
    return found


def _find_module_blacklist_files(
    module_name: str = "8188eu",
    modprobe_dir: str = "/etc/modprobe.d",
) -> list[str]:
    """Return /etc/modprobe.d/*.conf files that blacklist or disable module_name."""
    hits: list[str] = []
    if not os.path.isdir(modprobe_dir):
        return hits
    try:
        entries = sorted(os.listdir(modprobe_dir))
    except OSError:
        return hits
    for fname in entries:
        if not fname.endswith(".conf"):
            continue
        fpath = os.path.join(modprobe_dir, fname)
        try:
            with open(fpath, "r", encoding="utf-8", errors="ignore") as fh:
                content = fh.read()
        except OSError:
            continue
        blocked = _blacklist_entry_present(content, module_name)
        if not blocked:
            for raw_line in content.splitlines():
                stripped = raw_line.split("#", 1)[0].strip()
                parts = stripped.split()
                if (
                    len(parts) >= 3
                    and parts[0] == "install"
                    and parts[1] == module_name
                    and parts[2] in ("/bin/false", "/bin/true", "false", "true")
                ):
                    blocked = True
                    break
        if blocked:
            hits.append(fpath)
    return hits


def _find_firmware_files() -> list[str]:
    """Locate Realtek RTL8188EU firmware blobs under /lib/firmware."""
    hits: list[str] = []
    for pattern in FIRMWARE_PATTERNS:
        hits.extend(glob.glob(pattern))
    return sorted(set(hits))


def _is_secure_boot_enabled() -> bool:
    """Return True when mokutil reports UEFI Secure Boot is enabled."""
    if not shutil.which("mokutil"):
        return False
    r = run_cmd(["mokutil", "--sb-state"])
    text = f"{r.stdout or ''} {r.stderr or ''}".lower()
    return "secureboot enabled" in text


def _classify_modprobe_error(stderr: str) -> str:
    """Classify modprobe/insmod failure cause from stderr text."""
    msg = (stderr or "").lower()
    if "key was rejected" in msg or "required key not available" in msg:
        return "secure_boot"
    if "exec format error" in msg or "unknown symbol" in msg or "disagrees about version" in msg:
        return "kernel_mismatch"
    if "not found" in msg or "no such file" in msg:
        return "module_missing"
    if "operation not permitted" in msg:
        return "permission_or_sb"
    return "unknown"


def _collect_dmesg_wifi_lines(limit: int = 8) -> list[str]:
    """Return recent kernel log lines relevant to RTL8188EU/USB binding."""
    if not shutil.which("dmesg"):
        return []
    r = run_cmd(["dmesg"])
    if r.returncode != 0:
        return []
    pat = re.compile(r"(8188eu|r8188eu|rtl8188|rtl8xxxu|rtlwifi|firmware.*8188|2357:010c|0bda:8179|0bda:0179)", re.IGNORECASE)
    matches = [line.strip() for line in (r.stdout or "").splitlines() if pat.search(line)]
    return matches[-limit:]


def _try_usb_driver_bind(supported_ids: list[str]) -> bool:
    """Attempt to bind supported USB VID:PIDs via sysfs new_id when 8188eu is loaded."""
    if not supported_ids:
        return False
    driver_candidates = (
        "/sys/bus/usb/drivers/rtl8188eu/new_id",
        "/sys/bus/usb/drivers/rtl8188eus/new_id",
        "/sys/bus/usb/drivers/8188eu/new_id",
    )
    bound_any = False
    for new_id_path in driver_candidates:
        if not os.path.exists(new_id_path):
            continue
        for vid_pid in supported_ids:
            if ":" not in vid_pid:
                continue
            vid, pid = vid_pid.split(":", 1)
            try:
                with open(new_id_path, "w", encoding="utf-8") as fh:
                    fh.write(f"{vid} {pid}\n")
                bound_any = True
            except OSError:
                continue
    return bound_any


def _find_duplicate_legacy_dkms_versions(dkms_stdout: str) -> list[str]:
    """Return legacy '8188eu/<ver>' versions when Kali's 'realtek-rtl8188eus' is also registered."""
    lines = (dkms_stdout or "").splitlines()
    has_kali_pkg = any(re.match(r"^\s*realtek-rtl8188eus/", ln) for ln in lines)
    if not has_kali_pkg:
        return []
    versions: list[str] = []
    for ln in lines:
        m = re.match(r"^\s*8188eu/([^,:\s]+)", ln)
        if m and m.group(1) not in versions:
            versions.append(m.group(1))
    return versions


def _cleanup_stale_dkms_8188eu() -> list[str]:
    """Remove duplicate legacy 8188eu/<ver> DKMS entries when Kali's package is installed."""
    if not shutil.which("dkms"):
        return []
    dkms_out = run_cmd(["dkms", "status"]).stdout or ""
    stale_versions = _find_duplicate_legacy_dkms_versions(dkms_out)
    removed: list[str] = []
    for ver in stale_versions:
        r = run_cmd(["dkms", "remove", "-m", "8188eu", "-v", ver, "--all"])
        if r.returncode == 0:
            ui.repair(f"Removed conflicting duplicate DKMS entry: 8188eu/{ver}")
            removed.append(ver)
        else:
            ui.warn(f"Could not remove duplicate DKMS entry 8188eu/{ver} — run: sudo dkms remove -m 8188eu -v {ver} --all")
    return removed


def _print_adapter_diagnostics() -> None:
    """Print actionable diagnostics for lsusb-connected adapters with missing wlan*."""
    kernel = get_kernel_release()
    adapters = _detect_usb_adapters()
    ifaces = _detect_wireless_interfaces(include_fallback=False)
    ko_files = _find_custom_ko_files(kernel)
    lsmod_out = run_cmd(["lsmod"]).stdout or ""
    loaded_8188 = _is_module_loaded("8188eu", lsmod_out)
    loaded_conflicts = [m for m in BLACKLIST_MODULES if _is_module_loaded(m, lsmod_out)]
    bl_8188 = _find_module_blacklist_files("8188eu")
    fw_files = _find_firmware_files()
    sb_on = _is_secure_boot_enabled()
    headers_ok = os.path.isdir(f"/usr/src/linux-headers-{kernel}") or os.path.isdir(f"/lib/modules/{kernel}/build")
    dmesg_lines = _collect_dmesg_wifi_lines(6)
    dkms_out = (run_cmd(["dkms", "status"]).stdout or "").strip() if shutil.which("dkms") else ""
    stale_dkms = _find_duplicate_legacy_dkms_versions(dkms_out)

    lines = [
        f"Running kernel:        {kernel}",
        f"Kernel headers/build:  {'present' if headers_ok else 'MISSING (needs apt upgrade + reboot)'}",
        f"Wireless interfaces:   {', '.join(ifaces) if ifaces else 'NONE'}",
        f"8188eu.ko files:       {', '.join(ko_files) if ko_files else 'NONE'}",
        f"8188eu loaded:         {'yes' if loaded_8188 else 'NO'}",
        f"Conflicting loaded:    {', '.join(loaded_conflicts) if loaded_conflicts else 'none'}",
        f"blacklist 8188eu in:   {', '.join(bl_8188) if bl_8188 else 'none'}",
        f"RTL8188EU firmware:    {fw_files[0] if fw_files else 'MISSING (install firmware-realtek)'}",
        f"UEFI Secure Boot:      {'ENABLED (blocks unsigned 8188eu.ko!)' if sb_on else 'disabled/unknown'}",
    ]
    if adapters:
        lines.append("USB Wi-Fi adapters:")
        for vid_pid, desc, kind in adapters:
            tag = "OK" if kind == "supported" else ("WRONG CHIPSET" if kind == "other_known" else "CHECK ID")
            lines.append(f"  • {vid_pid} [{tag}] — {desc}")
    else:
        lines.append("USB Wi-Fi adapters:    NONE (0bda/2357 not seen in lsusb)")

    if shutil.which("dkms"):
        if dkms_out:
            dkms_lines = [ln.strip() for ln in dkms_out.splitlines() if ln.strip()]
            lines.append(f"DKMS status:           {dkms_lines[0]}")
            for dl in dkms_lines[1:]:
                lines.append(f"                       {dl}")
        else:
            lines.append("DKMS status:           empty")

    if dmesg_lines:
        lines.append("Recent dmesg matches:")
        for dl in dmesg_lines:
            lines.append(f"  {dl}")

    if isinstance(ui, RichPrinter):
        ui.panel(
            _esc("\n".join(lines)),
            title="[bold bright_yellow] 🩺 Adapter & Driver Diagnostics [/bold bright_yellow]",
            border_style="bright_yellow",
            padding=(1, 2),
        )
    else:
        ui.panel("\n".join(lines), title="Adapter & Driver Diagnostics")

    # Targeted fix advice
    if stale_dkms:
        for ver in stale_dkms:
            ui.warn(f"Duplicate legacy DKMS entry conflicts with realtek-rtl8188eus: 8188eu/{ver}")
            ui.info(f"Remove it with: sudo dkms remove -m 8188eu -v {ver} --all")
    if bl_8188:
        ui.warn(f"Your custom driver '8188eu' is blocked by: {', '.join(bl_8188)}")
        ui.info("Remove or comment out the 'blacklist 8188eu' / 'install 8188eu' line, then run: sudo modprobe 8188eu")
    if sb_on:
        ui.warn("UEFI Secure Boot is ENABLED — Linux rejects unsigned out-of-tree 8188eu.ko modules.")
        ui.info("Disable Secure Boot in BIOS/UEFI (or enroll a MOK key for DKMS), then reboot.")
    for vid_pid, desc, kind in adapters:
        if kind == "other_known":
            ui.warn(f"Detected {vid_pid}: {desc}")
        elif kind == "realtek_or_tplink":
            ui.warn(f"Detected {vid_pid} ({desc}) — this ID is not in the standard RTL8188EUS list (2357:010c / 0bda:8179 / 0bda:0179).")
    if not headers_ok:
        ui.warn("Matching kernel headers are missing — driver cannot compile for this kernel.")
        ui.info("Run: sudo apt update && sudo apt install -y linux-headers-amd64 && sudo apt full-upgrade -y && sudo reboot")
    if not ko_files:
        ui.info("No compiled 8188eu.ko found. Re-run: sudo python3 install_rtl8188eus.py --force-install")
    elif not loaded_8188 and not bl_8188 and not sb_on:
        ui.info("Module file exists but is not loaded. Run: sudo depmod -a && sudo modprobe 8188eu")
    if not adapters:
        ui.info("Run raw 'lsusb' to confirm the adapter is visible; in VMware/VirtualBox, attach it to the Kali VM (Removable Devices -> Connect).")
    elif not ifaces and loaded_8188:
        ui.info("8188eu is loaded, yet no wlan* interface appeared — try unplugging/replugging the USB adapter or rebooting.")


def run_diagnose() -> None:
    """Read-only diagnostic mode for troubleshooting missing wlan* interfaces."""
    ui.header("KALI-FOX")
    ui.rule("Read-Only Adapter & Driver Diagnostics")
    _print_adapter_diagnostics()


def cleanup_clone_dir() -> None:
    """Remove the temporary build directory on exit unless preserved for debugging."""
    if _preserve_build_dir:
        return
    if os.path.isdir(CLONE_DIR):
        shutil.rmtree(CLONE_DIR, ignore_errors=True)


# ── Auto-repair installation steps ───────────────────────────────────────────

def check_root() -> bool:
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        ui.error("This script must be run as root.")
        ui.info("Re-run with: sudo python3 install_rtl8188eus.py")
        return False
    return True


def step_install_dependencies() -> str:
    """Returns 'success', 'repaired', or 'failed'."""
    kernel = get_kernel_release()
    packages = REQUIRED_PACKAGES + [f"linux-headers-{kernel}"]

    ui.phase(1, "Installing build dependencies")
    ui.step_header("Step 1 · Installing build dependencies")

    # ── Attempt 1: Normal apt update ──
    with SpinnerContext("Updating apt package lists", spinner="earth"):
        result = run_cmd(["apt-get", "update", "-qq"])

    if result.returncode != 0:
        ui.warn("apt-get update failed — attempting auto-repair")
        ui.dna_helix("Fixing package manager")

        # Repair: fix broken sources
        with SpinnerContext("Running dpkg --configure -a", spinner="toggle"):
            run_cmd(["dpkg", "--configure", "-a"])

        with SpinnerContext("Running apt-get update --fix-missing", spinner="toggle"):
            result = run_cmd(["apt-get", "update", "--fix-missing", "-qq"])

        if result.returncode != 0:
            ui.warn("apt-get update still has warnings — continuing anyway")
        else:
            ui.repair("Package manager repaired")
    else:
        ui.success("Package lists updated")

    # ── Attempt 1: Install packages ──
    with SpinnerContext(f"Installing {len(packages)} packages", spinner="bouncingBar"):
        result = run_cmd(["apt-get", "install", "-y", "-qq"] + packages)

    if result.returncode != 0:
        ui.warn("Package installation failed — attempting auto-repair")
        ui.fox("repair")
        ui.dna_helix("Repairing broken packages")

        # Repair strategy 1: fix broken installs
        with SpinnerContext("Running apt-get install -f", spinner="toggle"):
            run_cmd(["apt-get", "install", "-f", "-y"])

        # Repair strategy 2: retry install
        with SpinnerContext("Retrying package installation", spinner="bouncingBar"):
            result = run_cmd(["apt-get", "install", "-y", "-qq"] + packages)

        if result.returncode != 0:
            # Repair strategy 3: install one by one to find the problem
            ui.repair("Installing packages individually to isolate failures")
            failed_pkgs = []
            for pkg in packages:
                r = run_cmd(["apt-get", "install", "-y", "-qq", pkg])
                if r.returncode != 0:
                    failed_pkgs.append(pkg)
                    ui.warn(f"Could not install {pkg} — skipping")
                else:
                    ui.success(f"Installed {pkg}")

            if any(p in failed_pkgs for p in ["build-essential", "git"]):
                ui.error("Critical packages missing — cannot continue")
                return "failed"
            if f"linux-headers-{kernel}" in failed_pkgs and not os.path.isdir(f"/lib/modules/{kernel}/build"):
                arch = platform.machine().lower()
                meta_pkg = "linux-headers-amd64" if arch in ("x86_64", "amd64") else ("linux-headers-arm64" if arch in ("aarch64", "arm64") else "")
                if meta_pkg:
                    run_cmd(["apt-get", "install", "-y", "-qq", meta_pkg])
                ui.warn(
                    f"linux-headers-{kernel} could not be installed — Kali rolling may have moved past {kernel}. "
                    "If compilation fails, run: sudo apt full-upgrade -y && sudo reboot, then re-run KALI-FOX."
                )
            ui.repair(f"Installed {len(packages) - len(failed_pkgs)}/{len(packages)} packages")
            return "repaired"
        else:
            ui.repair("Packages installed after repair")
            return "repaired"

    ui.success("All build dependencies installed")
    return "success"


def step_unload_module() -> str:
    """Returns 'success', 'repaired', or 'failed'."""
    ui.phase(2, "Unloading conflicting modules")
    ui.step_header("Step 2 · Unloading conflicting r8188eu & rtl8xxxu modules")

    conflicting_modules = ["r8188eu", "rtl8xxxu"]
    unloaded_any = False

    for mod in conflicting_modules:
        with SpinnerContext(f"Removing kernel module {mod}", spinner="toggle"):
            result = run_cmd(["modprobe", "-r", mod])
            if result.returncode != 0:
                result = run_cmd(["rmmod", mod])

        if result.returncode == 0:
            ui.success(f"Module {mod} unloaded")
            unloaded_any = True
        else:
            lsmod = run_cmd(["lsmod"])
            if _is_module_loaded(mod, lsmod.stdout or ""):
                ui.warn(f"rmmod {mod} failed — trying force unload")
                result = run_cmd(["rmmod", "-f", mod])
                if result.returncode == 0:
                    ui.repair(f"Module {mod} force-unloaded")
                    unloaded_any = True
                else:
                    ui.warn(f"Could not unload {mod} — blacklist + reboot will clear it")

    if not unloaded_any:
        ui.info("Conflicting modules (r8188eu / rtl8xxxu) were not loaded")

    return "success"


def step_blacklist() -> str:
    """Returns 'success', 'repaired', or 'failed'."""
    global _blacklist_updated
    ui.phase(3, "Blacklisting conflicting drivers")
    ui.step_header("Step 3 · Blacklisting r8188eu & rtl8xxxu")

    try:
        added = _ensure_blacklist_entries(BLACKLIST_MODULES)
        if not added:
            ui.info("r8188eu and rtl8xxxu are already blacklisted — skipping")
            return "success"
        _blacklist_updated = True
        ui.success(f"Wrote {len(added)} blacklist rule(s) → {BLACKLIST_FILE}")
        return "success"
    except OSError as exc:
        ui.error(f"Failed to write blacklist file: {exc}")
        return "failed"


def step_clone(repo_url: str | None = None, *, emit_phase: bool = True) -> str:
    """Returns 'success', 'repaired', or 'failed'."""
    target_repo = repo_url or REPO_URL
    if emit_phase:
        ui.phase(4, "Cloning driver source")
    repo_name = f"{target_repo.split('/')[-2]}/{target_repo.split('/')[-1]}"
    ui.step_header(f"Step 4 · Cloning driver source ({repo_name})")

    if os.path.isdir(CLONE_DIR):
        ui.info(f"Removing old clone at {CLONE_DIR}")
        shutil.rmtree(CLONE_DIR, ignore_errors=True)

    ui.globe_spin(f"Downloading driver source from {repo_name}", duration=1.5)

    # ── Attempt 1: git clone ──
    with SpinnerContext(f"Cloning {target_repo}", spinner="dots12"):
        result = run_cmd(["git", "clone", "--depth=1", target_repo, CLONE_DIR])

    if result.returncode == 0 and os.path.isfile(os.path.join(CLONE_DIR, "Makefile")):
        ui.success(f"Repository cloned → {CLONE_DIR}")
        return "success"

    # ── Repair 1: retry clone without depth limit ──
    ui.warn("Git clone failed — retrying without depth limit")
    ui.dna_helix("Retrying git clone")
    if os.path.isdir(CLONE_DIR):
        shutil.rmtree(CLONE_DIR, ignore_errors=True)

    with SpinnerContext("Cloning full repository", spinner="dots"):
        result = run_cmd(["git", "clone", target_repo, CLONE_DIR])

    if result.returncode == 0 and os.path.isfile(os.path.join(CLONE_DIR, "Makefile")):
        ui.repair("Repository cloned (full) after retry")
        return "repaired"

    # ── Repair 2: tarball fallback ──
    ui.warn("Git clone failed — falling back to tarball download")
    ui.fox("repair")
    ui.dna_helix("Downloading tarball archive")

    tarball = "/tmp/rtl8188eus.tar.gz"
    tarball_url = target_repo.replace(".git", "/archive/refs/heads/master.tar.gz").replace("github.com", "codeload.github.com")

    with SpinnerContext("Downloading tarball via wget", spinner="bouncingBall"):
        result = run_cmd(["wget", "-q", tarball_url, "-O", tarball])

    if result.returncode != 0:
        with SpinnerContext("wget failed — trying curl", spinner="bouncingBall"):
            result = run_cmd(["curl", "-sL", tarball_url, "-o", tarball])

    if result.returncode == 0 and os.path.isfile(tarball):
        try:
            tar_r = run_cmd(["tar", "xzf", tarball, "-C", "/tmp/"])
            if tar_r.returncode == 0:
                extracted = [
                    p for p in (glob.glob("/tmp/rtl8188eus-*") or glob.glob("/tmp/rtl8188eu-*"))
                    if os.path.isdir(p)
                ]
                if extracted:
                    if os.path.isdir(CLONE_DIR):
                        shutil.rmtree(CLONE_DIR, ignore_errors=True)
                    shutil.move(extracted[0], CLONE_DIR)
            else:
                ui.warn("Failed to extract driver tarball")
        finally:
            if os.path.isfile(tarball):
                os.remove(tarball)

    if os.path.isdir(CLONE_DIR) and os.path.isfile(os.path.join(CLONE_DIR, "Makefile")):
        ui.repair(f"Source obtained via tarball → {CLONE_DIR}")
        return "repaired"

    ui.error(f"Could not obtain driver source from {repo_name}")
    return "failed"


def _copy_headers_to_all_subdirs() -> None:
    """Copy all header files from include/ directly into core/, hal/, os_dep/, etc.
    This guarantees gcc finds headers like drv_types.h even if Kbuild sub-directory include paths break."""
    include_dir = os.path.join(CLONE_DIR, "include")
    if not os.path.isdir(include_dir):
        return

    headers = []
    for root, _, files in os.walk(include_dir):
        for f in files:
            if f.endswith(".h"):
                headers.append(os.path.join(root, f))

    subdirs = [
        CLONE_DIR,
        os.path.join(CLONE_DIR, "core"),
        os.path.join(CLONE_DIR, "hal"),
        os.path.join(CLONE_DIR, "os_dep"),
        os.path.join(CLONE_DIR, "hal", "phydm"),
        os.path.join(CLONE_DIR, "hal", "rtl8188e"),
        os.path.join(CLONE_DIR, "include"),
    ]

    for sdir in subdirs:
        os.makedirs(sdir, exist_ok=True)
        for h in headers:
            dst = os.path.join(sdir, os.path.basename(h))
            if os.path.abspath(h) == os.path.abspath(dst):
                continue
            try:
                shutil.copy2(h, dst)
            except Exception:
                pass


def _patch_makefile_includes() -> None:
    """Patch Makefile idempotently with include flags without creating a hijacking Kbuild file."""
    include_dir = os.path.join(CLONE_DIR, "include")
    makefile_path = os.path.join(CLONE_DIR, "Makefile")
    kbuild_path = os.path.join(CLONE_DIR, "Kbuild")

    if not os.path.isdir(include_dir):
        return

    patch_lines = [
        f"ccflags-y += -I{include_dir} -I{CLONE_DIR} -I$(M)/include -I$(src)/include -I$(src)/../include",
        f"subdir-ccflags-y += -I{include_dir} -I{CLONE_DIR} -I$(M)/include -I$(src)/include -I$(src)/../include",
        f"EXTRA_CFLAGS += -I{include_dir} -I{CLONE_DIR} -I$(M)/include -I$(src)/include -I$(src)/../include",
        f"USER_EXTRA_CFLAGS += -I{include_dir} -I{CLONE_DIR} -I$(M)/include -I$(src)/include -I$(src)/../include",
    ]

    # Remove stale Kbuild files created by older KALI-FOX versions: in Linux Kbuild,
    # a Kbuild file without obj-m/include overrides Makefile and compiles zero modules.
    if os.path.isfile(kbuild_path):
        try:
            with open(kbuild_path, "r", encoding="utf-8", errors="ignore") as fh:
                kb_text = fh.read()
            kb_lines = [
                ln.strip()
                for ln in kb_text.splitlines()
                if ln.strip() and not ln.strip().startswith("#")
            ]
            has_targets = any(
                ln.startswith(("obj-", "include ", "-include "))
                for ln in kb_lines
            )
            only_flag_lines = bool(kb_lines) and all(
                ln.startswith(("ccflags-y", "subdir-ccflags-y", "EXTRA_CFLAGS", "USER_EXTRA_CFLAGS"))
                for ln in kb_lines
            )
            if not has_targets and only_flag_lines:
                os.remove(kbuild_path)
        except OSError:
            pass

    if os.path.isfile(makefile_path):
        with open(makefile_path, "r", encoding="utf-8", errors="ignore") as fh:
            makefile_text = fh.read()

        missing_lines = [line for line in patch_lines if line not in makefile_text]
        if missing_lines:
            prefix = "\n" if makefile_text and not makefile_text.endswith("\n") else ""
            with open(makefile_path, "a", encoding="utf-8") as fh:
                fh.write(f"{prefix}\n# -- KALI-FOX patch: ccflags-y & subdir-ccflags-y --\n")
                for line in missing_lines:
                    fh.write(f"{line}\n")


def _apply_kernel_7_patches() -> None:
    """Auto-patch driver source code for Linux 6.8+ / 7.0+ kernel API compatibility."""
    if not os.path.exists(CLONE_DIR):
        return

    for root, _, files in os.walk(CLONE_DIR):
        for f in files:
            if f.endswith(".c") or f.endswith(".h"):
                filepath = os.path.join(root, f)
                try:
                    with open(filepath, "r", encoding="utf-8", errors="ignore") as fp:
                        content = fp.read()

                    modified = False
                    if "strlcpy(" in content:
                        content = content.replace("strlcpy(", "strscpy(")
                        modified = True

                    if "prandom_u32()" in content:
                        content = content.replace("prandom_u32()", "get_random_u32()")
                        modified = True

                    if modified:
                        with open(filepath, "w", encoding="utf-8") as fp:
                            fp.write(content)
                except Exception:
                    pass


def _try_compile(extra_flags: list[str] | None = None) -> subprocess.CompletedProcess[str]:
    """Run make with ccflags-y and subdir-ccflags-y."""
    include_dir = os.path.join(CLONE_DIR, "include")
    inc_flag = f"-I{include_dir} -I{CLONE_DIR} -I$(M)/include"
    cmd = [
        "make",
        f"ccflags-y={inc_flag}",
        f"subdir-ccflags-y={inc_flag}",
        f"USER_EXTRA_CFLAGS={inc_flag}",
        f"EXTRA_CFLAGS={inc_flag}",
        f"KCFLAGS={inc_flag}",
    ]
    if extra_flags:
        cmd.extend(extra_flags)
    return run_cmd(cmd, cwd=CLONE_DIR)


def _find_built_ko_in_clone() -> list[str]:
    """Return compiled 8188eu/rtl8188eu .ko files inside CLONE_DIR."""
    ko_files: list[str] = []
    if not os.path.isdir(CLONE_DIR):
        return ko_files
    for root, _, files in os.walk(CLONE_DIR):
        for f in files:
            if f.endswith(KO_SUFFIXES) and not f.startswith("r8188eu."):
                ko_files.append(os.path.join(root, f))
    return ko_files


def step_compile(*, emit_phase: bool = True) -> str:
    """Returns 'success', 'repaired', or 'failed'. Tries Kali DKMS and source build strategies."""
    global _preserve_build_dir
    if emit_phase:
        ui.phase(5, "Compiling & installing driver")
    ui.step_header("Step 5 · Compiling & installing driver")
    ui.fox("working")

    kernel = get_kernel_release()

    # ── Strategy 0: Reuse Kali's official realtek-rtl8188eus-dkms if valid for running kernel ──
    if "--force-install" not in sys.argv and shutil.which("dkms"):
        existing_ko = _find_custom_ko_files(kernel)
        if existing_ko:
            ui.success(f"Valid 8188eu module already installed for kernel {kernel}: {existing_ko[0]}")
            run_cmd(["depmod", "-a"])
            return "success"
        _cleanup_stale_dkms_8188eu()
        dkms_check = run_cmd(["dkms", "status"])
        if any(_dkms_line_matches(ln) for ln in (dkms_check.stdout or "").splitlines()):
            ui.info(f"Strategy 0: Building registered DKMS module for kernel {kernel}")
            with SpinnerContext(f"Running dkms autoinstall -k {kernel}", spinner="bouncingBall"):
                res_auto = run_cmd(["dkms", "autoinstall", "-k", kernel])
            if res_auto.returncode == 0 and _find_custom_ko_files(kernel):
                ui.success(f"DKMS built 8188eu module for kernel {kernel} (Strategy 0)")
                run_cmd(["depmod", "-a"])
                return "success"
            ui.warn("Strategy 0 (DKMS autoinstall) did not produce 8188eu.ko — compiling from source")

    for idx, repo_url in enumerate(REPO_URLS):
        repo_name = f"{repo_url.split('/')[-2]}/{repo_url.split('/')[-1]}"
        if idx > 0:
            ui.warn(f"Trying fallback driver repository ({idx + 1}/{len(REPO_URLS)}): {repo_name}")
            c_res = step_clone(repo_url, emit_phase=False)
            if c_res == "failed":
                continue

        include_dir = os.path.join(CLONE_DIR, "include")

        # ── Pre-patch: Copy headers directly + patch Makefile (no hijacking Kbuild) & Linux 7.0 APIs ──
        _copy_headers_to_all_subdirs()
        _patch_makefile_includes()
        _apply_kernel_7_patches()

        # ── Strategy 1: DKMS script (dkms-install.sh) ──
        dkms_script = os.path.join(CLONE_DIR, "dkms-install.sh")
        if os.path.isfile(dkms_script):
            ui.info(f"Strategy 1: Install [{repo_name}] via DKMS script (dkms-install.sh)")
            with SpinnerContext("Running ./dkms-install.sh", spinner="bouncingBall"):
                os.chmod(dkms_script, 0o755)
                res_dkms = run_cmd(["./dkms-install.sh"], cwd=CLONE_DIR)
            if res_dkms.returncode == 0:
                run_cmd(["depmod", "-a"])
                if _find_custom_ko_files(kernel):
                    ui.success(f"DKMS installation succeeded with {repo_name} (Strategy 1)")
                    return "success" if idx == 0 else "repaired"
                ui.warn(f"Strategy 1 exited 0 but no 8188eu.ko found for kernel {kernel} — trying Strategy 2")
            else:
                ui.warn(f"Strategy 1 (dkms-install.sh) failed for {repo_name} — trying Strategy 2")

        # ── Strategy 2: make with absolute include flags ──
        ui.info(f"Strategy 2: Compile [{repo_name}] with absolute include flags")
        with SpinnerContext("Running make with absolute include paths", spinner="bouncingBall"):
            result = _try_compile()

        if result.returncode == 0 and _find_built_ko_in_clone():
            ui.success(f"Compilation succeeded with {repo_name} (Strategy 2)")
            inst_res = _do_make_install("success" if idx == 0 else "repaired")
            if inst_res in ("success", "repaired"):
                return inst_res
        elif result.returncode == 0:
            ui.warn(f"Strategy 2 exited 0 but produced no .ko module — trying Strategy 3")

        # ── Strategy 3: make clean + retry with CFLAGS_MODULE ──
        ui.warn(f"Strategy 2 failed for {repo_name} — trying Strategy 3 (CFLAGS_MODULE)")
        ui.dna_helix("Cleaning build and retrying with CFLAGS_MODULE")

        with SpinnerContext("Running make clean", spinner="toggle"):
            run_cmd(["make", "clean"], cwd=CLONE_DIR)

        _copy_headers_to_all_subdirs()

        ui.info(f"Strategy 3: Compile [{repo_name}] with CFLAGS_MODULE")
        with SpinnerContext("Recompiling with CFLAGS_MODULE", spinner="bouncingBall"):
            result = _try_compile([f"CFLAGS_MODULE=-I{include_dir} -I{CLONE_DIR}/core"])

        if result.returncode == 0 and _find_built_ko_in_clone():
            ui.repair(f"Compilation succeeded with {repo_name} (Strategy 3 — CFLAGS_MODULE)")
            inst_res = _do_make_install("repaired")
            if inst_res in ("success", "repaired"):
                return inst_res
        elif result.returncode == 0:
            ui.warn(f"Strategy 3 exited 0 but produced no .ko module — trying Strategy 4")

        # ── Strategy 4: make dkms-install ──
        ui.warn(f"Strategy 3 failed for {repo_name} — trying Strategy 4 (make dkms-install)")
        ui.dna_helix("Attempting DKMS installation")

        with SpinnerContext("Running make clean", spinner="toggle"):
            run_cmd(["make", "clean"], cwd=CLONE_DIR)

        with SpinnerContext("Trying make dkms-install", spinner="bouncingBall"):
            result = run_cmd(["make", "dkms-install"], cwd=CLONE_DIR)

        if result.returncode == 0:
            run_cmd(["depmod", "-a"])
            if _find_custom_ko_files(kernel):
                ui.repair(f"DKMS installation succeeded with {repo_name} (Strategy 4)")
                return "repaired"
            ui.warn(f"Strategy 4 exited 0 but no 8188eu.ko found for kernel {kernel}")

    _preserve_build_dir = True
    ui.error("All driver repositories and compilation strategies failed")
    return "failed"


def _do_make_install(status: str = "success") -> str:
    """Run make install, with automatic file copy fallback for any compiled .ko module."""
    kernel = get_kernel_release()
    with SpinnerContext("Running make install", spinner="arrow3"):
        result = run_cmd(["make", "install"], cwd=CLONE_DIR)

    if result.returncode == 0 and _find_custom_ko_files(kernel):
        run_cmd(["depmod", "-a"])
        ui.success("Driver installed into kernel modules tree")
        return status

    ui.warn("make install did not place 8188eu.ko — attempting auto-repair file copy")
    ui.dna_helix("Locating compiled kernel module file (.ko)")

    ko_files = _find_built_ko_in_clone()
    if not ko_files:
        ui.info("Running make modules explicitly to generate .ko file")
        run_cmd(["make", "modules"], cwd=CLONE_DIR)
        ko_files = _find_built_ko_in_clone()

    if not ko_files:
        existing = _find_custom_ko_files(kernel)
        if existing:
            ui.repair(f"Module file already exists in kernel tree → {existing[0]}")
            run_cmd(["depmod", "-a"])
            return "repaired"

    if not ko_files:
        ui.error("No compiled .ko file found in driver source directory")
        return "failed"

    dest_dir = f"/lib/modules/{kernel}/kernel/drivers/net/wireless/"
    os.makedirs(dest_dir, exist_ok=True)

    installed = []
    for src_ko in ko_files:
        dest_path = os.path.join(dest_dir, os.path.basename(src_ko))
        try:
            shutil.copy2(src_ko, dest_path)
            installed.append(dest_path)
        except Exception as exc:
            ui.warn(f"Could not copy {src_ko} to {dest_path}: {exc}")

    if installed:
        run_cmd(["depmod", "-a"])
        ui.repair(f"Installed module file(s) → {dest_dir}")
        return "repaired"

    ui.error("Failed to copy module files to kernel drivers directory")
    return "failed"


def step_load_module() -> str:
    """Load 8188eu, bind USB adapter, verify wireless interface, and report real failures."""
    ui.phase(6, "Loading new driver")
    ui.step_header("Step 6 · Loading new driver")

    kernel = get_kernel_release()

    # Check if an unrelated /etc/modprobe.d/*.conf blocks 8188eu itself
    bl_8188 = _find_module_blacklist_files("8188eu")
    if bl_8188:
        ui.warn(f"Custom driver '8188eu' is blocked by: {', '.join(bl_8188)}")

    # Ensure conflicting stock modules are unloaded right before loading 8188eu
    lsmod_out = run_cmd(["lsmod"]).stdout or ""
    for conflict in BLACKLIST_MODULES:
        if _is_module_loaded(conflict, lsmod_out):
            run_cmd(["modprobe", "-r", conflict])
            run_cmd(["rmmod", conflict])

    # Refresh initramfs when blacklist changed so stock drivers don't race on reboot
    if _blacklist_updated and shutil.which("update-initramfs"):
        with SpinnerContext("Updating initramfs blacklist rules", spinner="simpleDots"):
            run_cmd(["update-initramfs", "-u"])

    with SpinnerContext("Running depmod -a", spinner="simpleDots"):
        run_cmd(["depmod", "-a"])

    repaired = False
    loaded = False
    with SpinnerContext("Loading 8188eu module", spinner="toggle2"):
        result = run_cmd(["modprobe", "8188eu"])

    if result.returncode == 0:
        loaded = True
        ui.success("Module 8188eu loaded")
    else:
        err_kind = _classify_modprobe_error(result.stderr or "")
        stderr_txt = (result.stderr or "").strip()
        ui.warn(f"modprobe 8188eu failed ({err_kind}){f': {stderr_txt}' if stderr_txt else ''}")

        if err_kind == "secure_boot" or _is_secure_boot_enabled():
            ui.error("UEFI Secure Boot is blocking the unsigned 8188eu kernel module.")
            _print_adapter_diagnostics()
            return "failed"

        if err_kind == "kernel_mismatch" and shutil.which("dkms"):
            ui.dna_helix("Rebuilding DKMS module for running kernel")
            run_cmd(["dkms", "autoinstall", "-k", kernel])
            run_cmd(["depmod", "-a"])
            retry = run_cmd(["modprobe", "8188eu"])
            if retry.returncode == 0:
                loaded = True
                repaired = True
                ui.repair("Module 8188eu loaded after DKMS rebuild")

        if not loaded:
            # ── Repair: try insmod directly ──
            ui.dna_helix("Searching for compiled module file")
            clone_candidates = [
                p for suffix in KO_SUFFIXES
                for p in glob.glob(os.path.join(CLONE_DIR, f"8188eu{suffix}"))
            ]
            ko_candidates = list(dict.fromkeys(_find_custom_ko_files(kernel) + clone_candidates))
            ko_candidates.sort(key=lambda p: (0 if p.endswith(".ko") else 1, p))

            for ko_file in ko_candidates:
                ui.info(f"Trying insmod {ko_file}")
                ins = run_cmd(["insmod", ko_file])
                if ins.returncode == 0:
                    loaded = True
                    repaired = True
                    ui.repair("Module loaded via insmod")
                    break
                if _classify_modprobe_error(ins.stderr or "") == "secure_boot":
                    ui.error("UEFI Secure Boot rejected the unsigned 8188eu kernel module.")
                    _print_adapter_diagnostics()
                    return "failed"

    if not loaded:
        ui.error("Failed to load 8188eu kernel module — wireless interface cannot appear.")
        _print_adapter_diagnostics()
        return "failed"

    # Unblock radio & nudge udev to bind already-plugged USB adapters
    if shutil.which("rfkill"):
        run_cmd(["rfkill", "unblock", "wifi"])
    if shutil.which("udevadm"):
        run_cmd(["udevadm", "trigger", "--subsystem-match=usb"])
        run_cmd(["udevadm", "settle", "--timeout=5"])

    ifaces = _detect_wireless_interfaces(include_fallback=False)
    if not ifaces:
        adapters = _detect_usb_adapters()
        supported_ids = [vid for vid, _, kind in adapters if kind == "supported"]
        if supported_ids and _try_usb_driver_bind(supported_ids):
            time.sleep(1.0)
            ifaces = _detect_wireless_interfaces(include_fallback=False)
            if ifaces:
                repaired = True

    if ifaces:
        ui.success(f"Wireless interface active: {', '.join(ifaces)}")
        return "repaired" if repaired else "success"

    ui.warn("8188eu is loaded, but no wireless interface (wlan*) appeared yet.")
    _print_adapter_diagnostics()
    return "repaired"


def print_wifite_diagnostic_guide(iface: str | None = None) -> None:
    """Print troubleshooting guide for wifite scanning & VM USB passthrough."""
    target_iface = iface or _detect_wireless_interfaces()[0]
    safe_iface = _esc(target_iface)
    if isinstance(ui, RichPrinter):
        ui.panel(
            f"[bold bright_green]✦ How to run Wifite with RTL8188EUS:[/bold bright_green]\n\n"
            f"[bold white]1. Always kill interfering processes first:[/bold white]\n"
            f"   [bright_cyan]sudo airmon-ng check kill[/bright_cyan]\n\n"
            f"[bold white]2. Run Wifite directly specifying your interface:[/bold white]\n"
            f"   [bright_cyan]sudo wifite -i {safe_iface}[/bright_cyan]  [dim]or[/dim]  [bright_cyan]sudo wifite --kill[/bright_cyan]\n\n"
            f"[bold white]3. Test scanning with airodump-ng:[/bold white]\n"
            f"   [bright_cyan]sudo airodump-ng {safe_iface}[/bright_cyan]\n\n"
            f"[bold yellow]⚠ IMPORTANT FOR VIRTUAL MACHINE USERS (VMware / VirtualBox):[/bold yellow]\n"
            f"[dim]If wifite/airodump-ng is NOT listing nearby Wi-Fi networks:[/dim]\n"
            f"  • Ensure your TP-Link TL-WN722N USB adapter is connected to the [bold white]Kali Linux VM[/bold white] (VM -> Removable Devices -> Realtek RTL8188EUS -> Connect), NOT Windows!\n"
            f"  • Set VM USB Controller setting to [bold white]USB 2.0 or USB 3.0[/bold white].",
            title="[bold bright_magenta]🔍 Wifite & Airodump Scanning Fix Guide[/bold bright_magenta]",
            border_style="bright_cyan",
            padding=(1, 2),
        )
    else:
        ui.panel(
            f"1. Kill interfering processes: sudo airmon-ng check kill\n"
            f"2. Run Wifite: sudo wifite -i {target_iface} --kill\n"
            f"3. Test scanning: sudo airodump-ng {target_iface}\n"
            f"4. VM Users: Pass through TP-Link USB to Kali VM in USB settings!",
            title="Wifite & Airodump Scanning Fix Guide",
        )


def run_monitor_fix() -> None:
    """Run automated Monitor Mode fixer and wifite diagnostic tool."""
    ui.step_header("📡 Monitor Mode Auto-Fixer & Wifite Diagnostic")

    with SpinnerContext("Killing processes interfering with monitor mode", spinner="dots"):
        if shutil.which("airmon-ng"):
            run_cmd(["airmon-ng", "check", "kill"])
        else:
            run_cmd(["pkill", "-f", "NetworkManager|wpa_supplicant|dhclient"])
    ui.success("Interfering processes killed (NetworkManager, wpa_supplicant)")

    ifaces = _detect_wireless_interfaces()
    target_iface = ifaces[0]
    ui.info(f"Targeting wireless interface: {target_iface}")

    with SpinnerContext(f"Setting {target_iface} to Monitor Mode", spinner="bouncingBar"):
        run_cmd(["ip", "link", "set", target_iface, "down"])
        r1 = run_cmd(["iw", "dev", target_iface, "set", "type", "monitor"])
        if r1.returncode != 0 and shutil.which("iwconfig"):
            run_cmd(["iwconfig", target_iface, "mode", "monitor"])
        run_cmd(["ip", "link", "set", target_iface, "up"])

    # Verify
    if shutil.which("iw"):
        r_check = run_cmd(["iw", "dev", target_iface, "info"])
        if "type monitor" in (r_check.stdout or ""):
            ui.success(f"Interface {target_iface} is now in Monitor Mode! 📡")
        else:
            ui.info(f"Interface {target_iface} mode updated")
    elif shutil.which("iwconfig"):
        r_check = run_cmd(["iwconfig", target_iface])
        if "Monitor" in (r_check.stdout or ""):
            ui.success(f"Interface {target_iface} is now in Monitor Mode! 📡")
        else:
            ui.info(f"Interface {target_iface} mode updated")

    print_wifite_diagnostic_guide(target_iface)


def print_monitor_mode_instructions(iface: str | None = None) -> None:
    """Print Monitor Mode & Packet Injection Walkthrough Banner."""
    target_iface = iface or _detect_wireless_interfaces()[0]
    safe_iface = _esc(target_iface)
    if isinstance(ui, RichPrinter):
        ui.panel(
            f"[bold white]1. Identify wireless interface name:[/bold white]\n"
            f"   [bold bright_cyan]iw dev[/bold bright_cyan]\n\n"
            f"[bold white]2. Kill conflicting processes & set monitor mode:[/bold white]\n"
            f"   [bold bright_cyan]sudo airmon-ng check kill[/bold bright_cyan]\n"
            f"   [bold bright_cyan]sudo ip link set {safe_iface} down[/bold bright_cyan]\n"
            f"   [bold bright_cyan]sudo iw dev {safe_iface} set type monitor[/bold bright_cyan]\n"
            f"   [bold bright_cyan]sudo ip link set {safe_iface} up[/bold bright_cyan]\n"
            f"   [dim](Legacy fallback: ifconfig {safe_iface} down && iwconfig {safe_iface} mode monitor && ifconfig {safe_iface} up)[/dim]\n\n"
            f"[bold white]3. Verify monitor mode (look for 'type monitor'):[/bold white]\n"
            f"   [bold bright_cyan]iw dev {safe_iface} info[/bold bright_cyan]\n\n"
            f"[bold white]4. Test packet injection:[/bold white]\n"
            f"   [bold bright_cyan]sudo aireplay-ng --test {safe_iface}[/bold bright_cyan]",
            title="[bold bright_magenta]📡 Enable Monitor Mode & Test Injection[/bold bright_magenta]",
            border_style="bright_cyan",
            padding=(1, 2),
        )
    else:
        ui.panel(
            f"1. Identify wireless interface: iw dev\n"
            f"2. Set monitor mode ({target_iface}):\n"
            f"   sudo airmon-ng check kill\n"
            f"   sudo ip link set {target_iface} down\n"
            f"   sudo iw dev {target_iface} set type monitor\n"
            f"   sudo ip link set {target_iface} up\n"
            f"   (Legacy fallback: ifconfig/iwconfig)\n"
            f"3. Verify monitor mode: iw dev {target_iface} info\n"
            f"4. Test packet injection: sudo aireplay-ng --test {target_iface}",
            title="Enable Monitor Mode & Test Injection",
        )


def cleanup_post_installation() -> None:
    """Auto-clean temporary clone directories and build caches after successful installation."""
    ui.info("Running post-installation self-cleaning...")
    cleanup_paths = list(dict.fromkeys([
        CLONE_DIR,
        "/usr/src/rtl8188eus",
        "/tmp/rtl8188eus",
        "/tmp/8188eu",
    ]))
    cleaned = 0
    for p in cleanup_paths:
        if os.path.exists(p):
            try:
                shutil.rmtree(p, ignore_errors=True)
                cleaned += 1
            except OSError:
                pass

    if cleaned > 0:
        ui.success("Self-Cleaning complete — removed temporary build files (KALI-FOX folder preserved)! 🧹")


def _git_owner_user(script_dir: str) -> str | None:
    """Return the non-root username owning script_dir/.git when running as root."""
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        return None
    git_dir = os.path.join(script_dir, ".git")
    try:
        uid = os.stat(git_dir).st_uid
    except OSError:
        return None
    if uid == 0:
        return None
    if pwd is not None:
        try:
            return pwd.getpwuid(uid).pw_name
        except KeyError:
            pass
    sudo_user = os.environ.get("SUDO_USER")
    if sudo_user and sudo_user != "root":
        return sudo_user
    return None


def _git_cmd(script_dir: str, *args: str) -> list[str]:
    """Build a git command anchored to script_dir, dropping privileges to .git's owner under sudo."""
    owner = _git_owner_user(script_dir)
    if owner:
        return ["sudo", "-u", owner, "git", "-C", script_dir, *args]
    return ["git", "-C", script_dir, *args]


def check_self_update() -> None:
    """Fast-forward KALI-FOX from origin/master while preserving .git ownership and local edits."""
    if "--no-update" in sys.argv or PREVIEW_MODE or os.environ.get("KALI_FOX_UPDATED") == "1":
        return

    script_dir = os.path.dirname(os.path.realpath(__file__))
    if not os.path.isdir(os.path.join(script_dir, ".git")):
        return

    git_env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        status_r = subprocess.run(
            _git_cmd(script_dir, "status", "--porcelain", "--untracked-files=no"),
            stdin=subprocess.DEVNULL,
            env=git_env,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if status_r.returncode != 0:
            detail = (status_r.stderr or "").strip()
            ui.warn(f"Self-Update skipped: unable to inspect git status{f' ({detail})' if detail else ''}.")
            return
        if status_r.stdout.strip():
            ui.warn("Self-Update skipped: tracked files have local edits.")
            return

        fetch_r = subprocess.run(
            _git_cmd(script_dir, "fetch", "origin", "master"),
            stdin=subprocess.DEVNULL,
            env=git_env,
            capture_output=True,
            text=True,
            timeout=8,
        )
        if fetch_r.returncode != 0:
            detail = (fetch_r.stderr or "").strip()
            ui.warn(f"Self-Update skipped: git fetch failed{f' ({detail})' if detail else ''}.")
            return

        count_r = subprocess.run(
            _git_cmd(script_dir, "rev-list", "HEAD..origin/master", "--count"),
            stdin=subprocess.DEVNULL,
            env=git_env,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if count_r.returncode != 0:
            detail = (count_r.stderr or "").strip()
            ui.warn(f"Self-Update skipped: unable to check upstream commits{f' ({detail})' if detail else ''}.")
            return

        try:
            behind_count = int(count_r.stdout.strip() or "0")
        except ValueError:
            ui.warn("Self-Update skipped: unexpected commit count from git.")
            return

        if behind_count > 0:
            ui.info(f"Self-Update: New version detected ({behind_count} commit(s) behind origin/master).")
            ui.dna_helix("Syncing latest code from GitHub")
            merge_r = subprocess.run(
                _git_cmd(script_dir, "merge", "--ff-only", "origin/master"),
                stdin=subprocess.DEVNULL,
                env=git_env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            if merge_r.returncode != 0:
                detail = (merge_r.stderr or merge_r.stdout or "").strip()
                ui.warn(f"Self-Update skipped: fast-forward merge failed{f' ({detail})' if detail else ''}.")
                return

            ui.success("Self-Update successful! Restarting script...")
            _anim_sleep(1.0)
            os.environ["KALI_FOX_UPDATED"] = "1"
            os.execv(sys.executable, [sys.executable, os.path.realpath(__file__), *sys.argv[1:]])
    except (subprocess.TimeoutExpired, OSError) as exc:
        ui.warn(f"Self-Update skipped: {exc}")

# ── Health Check / Verification Mode ─────────────────────────────────────────

def _dkms_line_matches(line: str) -> bool:
    return bool(re.search(r"(?<![A-Za-z0-9_])(rtl8188eus|8188eu)(?![A-Za-z0-9_])", line))


def is_driver_installed() -> bool:
    """Detect if the custom RTL8188EUS (8188eu) driver is already installed."""
    kernel = get_kernel_release()

    # Check 1: Custom 8188eu.ko* module file exists (ignores conflicting stock r8188eu.ko*)
    if _find_custom_ko_files(kernel):
        return True

    # Check 2: Custom 8188eu module is currently loaded (exact token match)
    if _is_module_loaded("8188eu"):
        return True

    # Check 3: DKMS shows rtl8188eus / 8188eu installed on the same line
    dkms_status = run_cmd(["dkms", "status"])
    for line in (dkms_status.stdout or "").splitlines():
        if _dkms_line_matches(line) and "installed" in line.lower():
            return True

    return False


def _hc_check_kernel_headers() -> tuple[str, bool, str]:
    """Check if kernel headers are installed."""
    kernel = get_kernel_release()
    header_dir = f"/usr/src/linux-headers-{kernel}"
    passed = os.path.isdir(header_dir)
    return ("Kernel headers installed", passed, f"linux-headers-{kernel}")


def _hc_check_blacklist() -> tuple[str, bool, str]:
    """Check blacklist configuration for uncommented directives."""
    if not os.path.isfile(BLACKLIST_FILE):
        return ("Blacklist configuration", False, BLACKLIST_FILE)
    try:
        with open(BLACKLIST_FILE, "r", encoding="utf-8", errors="ignore") as fh:
            content = fh.read()
        has_all = all(_blacklist_entry_present(content, mod) for mod in BLACKLIST_MODULES)
        return ("Blacklist configuration", has_all, BLACKLIST_FILE)
    except OSError:
        return ("Blacklist configuration", False, BLACKLIST_FILE)


def _hc_check_module_file() -> tuple[str, bool, str]:
    """Check if custom 8188eu .ko module file exists."""
    kernel = get_kernel_release()
    ko_paths = _find_custom_ko_files(kernel)
    if ko_paths:
        return ("Driver module file (.ko)", True, ko_paths[0])
    return ("Driver module file (.ko)", False, f"/lib/modules/{kernel}/")


def _hc_check_module_loaded() -> tuple[str, bool, str]:
    """Check if custom 8188eu module is currently loaded."""
    loaded = _is_module_loaded("8188eu")
    return ("Driver module loaded in kernel", loaded, "8188eu")


def _hc_check_conflicting_modules() -> tuple[str, bool, str]:
    """Check that conflicting modules are NOT loaded."""
    stdout = run_cmd(["lsmod"]).stdout or ""
    conflict = _is_module_loaded("r8188eu", stdout) or _is_module_loaded("rtl8xxxu", stdout)
    return ("No conflicting modules loaded", not conflict, "r8188eu / rtl8xxxu")


def _hc_check_dkms() -> tuple[str, bool, str]:
    """Check DKMS status."""
    if not shutil.which("dkms"):
        return ("DKMS registration", False, "dkms not installed")
    result = run_cmd(["dkms", "status"])
    matched_lines = [line for line in (result.stdout or "").splitlines() if _dkms_line_matches(line)]
    if matched_lines:
        if any("installed" in line.lower() for line in matched_lines):
            return ("DKMS registration", True, "installed")
        return ("DKMS registration", False, "registered but not installed")
    return ("DKMS registration", False, "not registered")


def _hc_check_depmod() -> tuple[str, bool, str]:
    """Check if depmod runs cleanly."""
    result = run_cmd(["depmod", "-a"])
    return ("Module dependency index (depmod)", result.returncode == 0, "depmod -a")


def _hc_check_driver_not_blacklisted() -> tuple[str, bool, str]:
    """Ensure no /etc/modprobe.d/*.conf file blacklists or disables 8188eu itself."""
    hits = _find_module_blacklist_files("8188eu")
    if hits:
        return ("Custom driver 8188eu not blocked", False, ", ".join(hits))
    return ("Custom driver 8188eu not blocked", True, "clear")


def _hc_check_firmware() -> tuple[str, bool, str]:
    """Check if Realtek RTL8188EU firmware binary is present."""
    fw = _find_firmware_files()
    if fw:
        return ("Realtek firmware (rtl8188eufw.bin)", True, fw[0])
    return ("Realtek firmware (rtl8188eufw.bin)", False, "missing firmware-realtek")


def _hc_check_interface() -> tuple[str, bool, str]:
    """Check if a wireless interface exists."""
    ifaces = _detect_wireless_interfaces(include_fallback=False)
    if ifaces:
        return ("Wireless interface detected", True, ", ".join(ifaces))
    adapters = _detect_usb_adapters()
    if adapters:
        vid_pid, _, kind = adapters[0]
        return ("Wireless interface detected", False, f"USB {vid_pid} ({kind}) has no wlan*")
    return ("Wireless interface detected", False, "/sys/class/net/wlan*")


def _hc_check_build_tools() -> tuple[str, bool, str]:
    """Check if essential build tools are installed."""
    tools = ["gcc", "make", "git"]
    missing = [t for t in tools if not shutil.which(t)]
    if missing:
        return ("Build tools (gcc, make, git)", False, f"missing: {', '.join(missing)}")
    return ("Build tools (gcc, make, git)", True, "all present")


def _hc_check_network_tools() -> tuple[str, bool, str]:
    """Check if network/pentesting tools are available."""
    tools = ["aircrack-ng", "iw"]
    missing = [t for t in tools if not shutil.which(t)]
    if missing:
        return ("Network tools (aircrack-ng, iw)", False, f"missing: {', '.join(missing)}")
    return ("Network tools (aircrack-ng, iw)", True, "all present")


def _heal_issue(check_name: str, detail: str) -> bool:  # noqa: ARG001
    """Attempt to auto-heal a failed health check. Returns True only if fix succeeded."""
    global _preserve_build_dir
    ui.dna_helix(f"Auto-healing: {check_name}")

    if "Kernel headers" in check_name:
        kernel = get_kernel_release()
        with SpinnerContext(f"Installing linux-headers-{kernel}", spinner="dots"):
            r = run_cmd(["apt-get", "install", "-y", "-qq", f"linux-headers-{kernel}"])
        return r.returncode == 0

    if "Blacklist" in check_name:
        try:
            added = _ensure_blacklist_entries(BLACKLIST_MODULES)
            if added:
                ui.success(f"Appended {len(added)} rule(s) to {BLACKLIST_FILE}")
            return True
        except OSError:
            return False

    if "module file" in check_name.lower():
        ui.info("Module file missing — triggering reinstall...")
        clone_res = step_clone(emit_phase=False)
        if clone_res == "failed":
            _preserve_build_dir = True
            return False
        compile_res = step_compile(emit_phase=False)
        if compile_res == "failed":
            _preserve_build_dir = True
            return False
        return True

    if "module loaded" in check_name.lower():
        with SpinnerContext("Loading 8188eu module", spinner="dots"):
            r = run_cmd(["modprobe", "8188eu"])
        if r.returncode != 0:
            run_cmd(["depmod", "-a"])
            r = run_cmd(["modprobe", "8188eu"])
        return r.returncode == 0

    if "conflicting" in check_name.lower():
        lsmod_out = run_cmd(["lsmod"]).stdout or ""
        for mod in BLACKLIST_MODULES:
            if _is_module_loaded(mod, lsmod_out):
                r = run_cmd(["rmmod", mod])
                if r.returncode != 0:
                    run_cmd(["rmmod", "-f", mod])
        post_out = run_cmd(["lsmod"]).stdout or ""
        return not any(_is_module_loaded(m, post_out) for m in BLACKLIST_MODULES)

    if "DKMS" in check_name:
        with SpinnerContext("Re-registering with DKMS", spinner="dots"):
            r = run_cmd(["dkms", "autoinstall"])
        return r.returncode == 0 and _hc_check_dkms()[1]

    if "depmod" in check_name.lower():
        r = run_cmd(["depmod", "-a"])
        return r.returncode == 0

    if "firmware" in check_name.lower():
        with SpinnerContext("Installing firmware-realtek", spinner="dots"):
            r = run_cmd(["apt-get", "install", "-y", "-qq", "firmware-realtek"])
        return r.returncode == 0 and bool(_find_firmware_files())

    if "8188eu not blocked" in check_name.lower():
        ui.warn(f"Remove or comment out 'blacklist 8188eu' / 'install 8188eu' in: {detail}")
        return False

    if "interface" in check_name.lower():
        with SpinnerContext("Reloading driver module & rebinding USB", spinner="dots"):
            for conflict in BLACKLIST_MODULES:
                run_cmd(["modprobe", "-r", conflict])
                run_cmd(["rmmod", conflict])
            run_cmd(["rmmod", "8188eu"])
            time.sleep(0.5)
            r = run_cmd(["modprobe", "8188eu"])
            if shutil.which("rfkill"):
                run_cmd(["rfkill", "unblock", "wifi"])
            if shutil.which("udevadm"):
                run_cmd(["udevadm", "trigger", "--subsystem-match=usb"])
                run_cmd(["udevadm", "settle", "--timeout=5"])
        time.sleep(1.0)
        if not _hc_check_interface()[1] and r.returncode == 0:
            adapters = _detect_usb_adapters()
            supported_ids = [vid for vid, _, kind in adapters if kind == "supported"]
            if supported_ids and _try_usb_driver_bind(supported_ids):
                time.sleep(1.0)
        ok = r.returncode == 0 and _hc_check_interface()[1]
        if not ok:
            _print_adapter_diagnostics()
        return ok

    if "Build tools" in check_name:
        with SpinnerContext("Installing build-essential and git", spinner="dots"):
            r = run_cmd(["apt-get", "install", "-y", "-qq", "build-essential", "git"])
        return r.returncode == 0

    if "Network tools" in check_name:
        with SpinnerContext("Installing aircrack-ng and iw", spinner="dots"):
            r = run_cmd(["apt-get", "install", "-y", "-qq", "aircrack-ng", "iw"])
        return r.returncode == 0

    return False


def run_health_check() -> None:
    """Deep-scan the entire RTL8188EUS driver installation and auto-heal any issues."""
    ui.header("KALI-FOX")

    if isinstance(ui, RichPrinter):
        ui.panel(
            "[bold bright_green]Driver already detected on this system![/bold bright_green]\n\n"
            "[bold white]Entering [bold bright_cyan]🔍 Health Check Mode[/bold bright_cyan] — "
            "deep-scanning every configuration,[/bold white]\n"
            "[bold white]verifying all settings, and auto-healing any issues found.[/bold white]\n\n"
            "[bold black on bright_green] ✦ Sit back — the fox will fix everything automatically. [/bold black on bright_green]",
            title="[bold black on bright_cyan] 🔍 HEALTH CHECK MODE [/bold black on bright_cyan]",
            border_style="bold bright_cyan",
            padding=(1, 2),
            double=True,
        )
    else:
        ui.panel(
            "Driver already detected — scanning configuration...",
            title="🔍 HEALTH CHECK MODE",
        )

    ui.wipe_transition("DEEP CONFIGURATION SCAN")

    checks: list[Callable[[], tuple[str, bool, str]]] = [
        _hc_check_kernel_headers,
        _hc_check_blacklist,
        _hc_check_driver_not_blacklisted,
        _hc_check_firmware,
        _hc_check_module_file,
        _hc_check_module_loaded,
        _hc_check_conflicting_modules,
        _hc_check_dkms,
        _hc_check_depmod,
        _hc_check_interface,
        _hc_check_build_tools,
        _hc_check_network_tools,
    ]

    raw_scan = ui.scan_sweep_live("🔍 Configuration Scan Results", checks)
    scan_results = [(name, passed) for name, passed, _ in raw_scan]
    failed_checks = [(name, detail) for name, passed, detail in raw_scan if not passed]
    failed_names = {name for name, _ in failed_checks}

    healed = 0
    if failed_checks:
        ui.wipe_transition("⚡ AUTO-HEAL ENGINE")
        ui.info(f"Found {len(failed_checks)} issue(s) — engaging auto-heal...")
        _anim_sleep(0.4)

        for name, detail in failed_checks:
            if _heal_issue(name, detail):
                healed += 1
                ui.success(f"Healed: {name}")
            else:
                ui.warn(f"Could not heal: {name} ({detail})")
            _anim_sleep(0.25)

        ui.info(f"Auto-heal reported {healed}/{len(failed_checks)} issue(s) fixed.")
        ui.wipe_transition("🔄 VERIFICATION RE-SCAN")
        _anim_sleep(0.3)

        raw_rescan = ui.scan_sweep_live("🔄 Post-Heal Verification", checks)
        final_results = [(name, passed) for name, passed, _ in raw_rescan]
        still_failed = sum(1 for _, p in final_results if not p)

        if still_failed == 0:
            ui.success_burst("ALL ISSUES HEALED — SYSTEM HEALTHY!")
            ui.fox("happy")
            ui.pulse_text("Your RTL8188EUS driver installation is now fully verified and healthy!")
        else:
            ui.fox("sad")
            ui.warn(f"{still_failed} issue(s) could not be auto-healed.")
            ui.info("You may need to reboot or report an issue at:")
            ui.info("  https://github.com/cid-moosa/KALI-FOX/issues")
    else:
        final_results = scan_results
        ui.success_burst("ALL CHECKS PASSED — SYSTEM HEALTHY!")
        ui.fox("happy")
        ui.pulse_text("Your RTL8188EUS driver installation is perfect — nothing to fix!")

    summary_rows = [
        (name, "🔧 Repaired" if (passed and name in failed_names and healed > 0) else ("✓ Success" if passed else "✗ Failed"))
        for name, passed in final_results
    ]
    ui.summary(summary_rows)
    print_monitor_mode_instructions()
    sys.exit(0)


def run_animation_preview() -> None:
    """Safely showcase every finite animation with no root, update, cleanup, or reboot."""
    ui.matrix_rain(lines=6)
    ui.header("KALI-FOX", clear=IS_TTY)
    ui.wipe_transition("ANIMATION PREVIEW MODE")
    ui.model_banner()
    ui.disclaimer()
    ui.typewriter("  ▸ Mode:    Safe Animation Preview (zero system changes)")
    ui.typewriter(f"  ▸ Fast:    {'enabled (0.35x)' if FAST_MODE else 'disabled (1.0x)'}")
    ui.globe_spin("Previewing globe spin animation", duration=1.2)
    ui.scan_sweep("🔍 Sample Health Check Sweep", [
        ("Kernel headers installed", True),
        ("Blacklist configuration", True),
        ("Driver module file (.ko)", False),
        ("No conflicting modules loaded", True),
    ])
    ui.dna_helix("Previewing sinusoidal double-helix")
    ui.pulse_text("Previewing 7-frame glow pulse text")
    ui.repair_animation("Previewing auto-repair animation", duration=1.0)
    ui.phase(3, "Previewing Rich pipeline progress bar")
    ui.summary([
        ("Install dependencies", "✓ Success"),
        ("Compile & install driver", "🔧 Repaired"),
        ("Sample failed step", "✗ Failed"),
    ])
    ui.countdown_bar(3)
    ui.success_burst("PREVIEW COMPLETE — ALL ANIMATIONS FINITE!")
    for variant in ("working", "repair", "happy", "sad"):
        ui.fox(variant)


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    global _preserve_build_dir

    if PREVIEW_MODE:
        run_animation_preview()
        sys.exit(0)

    if DIAGNOSE_MODE:
        run_diagnose()
        sys.exit(0)

    _preserve_build_dir = False
    atexit.register(cleanup_clone_dir)

    try:
        if "--fix-monitor" in sys.argv or "-m" in sys.argv:
            if not check_root():
                sys.exit(1)
            run_monitor_fix()
            sys.exit(0)

        # ── Auto-Update Check ──
        check_self_update()

        # ── Matrix Rain Intro & Welcome Screen ──
        ui.matrix_rain(lines=6)
        ui.header("KALI-FOX")
        ui.wipe_transition("SYSTEM INITIALIZING")
        ui.model_banner()
        ui.disclaimer()

        kernel = get_kernel_release()
        python_ver = sys.version.split()[0]
        rich_status = "available ✓" if RICH_AVAILABLE else "not installed"

        ui.typewriter(f"  ▸ Kernel:  {kernel}")
        ui.typewriter(f"  ▸ Python:  {python_ver}")
        ui.typewriter(f"  ▸ Rich:    {rich_status}")
        ui.typewriter("  ▸ Target:  RTL8188EUS (TL-WN722N V2/V3)")
        ui.typewriter("  ▸ Mode:    Fully Automated · Self-Healing Multi-Phase Wizard")

        # Gate: root
        if not check_root():
            sys.exit(1)

        ui.pulse_text("Running as root — full access granted ⚡")
        _anim_sleep(0.6)

        # ── Health Check Detection ──
        if "--force-install" not in sys.argv and is_driver_installed():
            ui.info("Existing RTL8188EUS driver detected — entering Health Check Mode...")
            _anim_sleep(0.4)
            run_health_check()
            return

        # ── Installation Wizard Dashboard ──
        ui.clear()
        ui.wipe_transition("🦊 DRIVER INSTALLATION WIZARD")

        results: list[tuple[str, str]] = []
        steps: list[tuple[str, Callable[[], str]]] = [
            ("Install dependencies", step_install_dependencies),
            ("Unload conflicting module", step_unload_module),
            ("Blacklist r8188eu", step_blacklist),
            ("Clone driver repository", step_clone),
            ("Compile & install driver", step_compile),
            ("Load new kernel module", step_load_module),
        ]

        for label, step_fn in steps:
            status = step_fn()

            if status == "success":
                results.append((label, "✓ Success"))
                ui.pulse_text(f"{label} — completed successfully")
            elif status == "repaired":
                results.append((label, "🔧 Repaired"))
                ui.pulse_text(f"{label} — auto-repaired and verified")
            else:
                _preserve_build_dir = True
                results.append((label, "✗ Failed"))
                ui.error(f"Step '{label}' failed even after auto-repair — aborting.")
                break

        # ── Completion & Summary Screen ──
        any_failed = any("Failed" in s for _, s in results)
        any_repaired = any("Repair" in s for _, s in results)

        _anim_sleep(0.4)
        if not any_failed:
            ui.clear()
        ui.rule("🏁 Final Installation Summary")
        ui.summary(results)

        if not any_failed:
            if any_repaired:
                ui.success_burst("INSTALLATION COMPLETE — AUTO-REPAIRED!")
            else:
                ui.success_burst("INSTALLATION COMPLETE — ZERO ERRORS!")

            ui.fox("happy")
            ui.pulse_text("Your RTL8188EUS driver is now installed and ready! 🦊")

            cleanup_post_installation()
            print_wifite_diagnostic_guide()

            # Auto-reboot countdown with animated bar (never unwarned reboot in plain/non-TTY mode)
            ui.wipe_transition("⚡ REBOOT COUNTDOWN")
            if not IS_TTY:
                ui.info("Auto-reboot skipped (plain/non-TTY mode) — please reboot manually to load the new driver.")
            else:
                if isinstance(ui, RichPrinter):
                    ui.console.print()
                    ui.console.print("  [bold bright_yellow]⚡ A reboot is recommended to load the new driver.[/bold bright_yellow]")
                    ui.console.print("  [dim]The system will reboot in 10 seconds. Press Ctrl+C to cancel.[/dim]")
                    ui.console.print()
                else:
                    print("\n  ⚡ A reboot is recommended. The system will reboot in 10 seconds. Press Ctrl+C to cancel.")
                    print()

                if ui.countdown_bar(10, scale_fast=False):
                    subprocess.run(["reboot"])
                else:
                    ui.info("Reboot cancelled — you can reboot manually later.")
        else:
            _preserve_build_dir = True
            ui.fox("sad")
            ui.warn("Installation could not be completed even after auto-repair.")
            if _blacklist_updated and not _find_custom_ko_files(get_kernel_release()):
                ui.warn(
                    f"Note: {BLACKLIST_FILE} blacklisted stock r8188eu/rtl8xxxu, and no 8188eu.ko is installed yet. "
                    "Re-run after resolving the error above (or remove those lines if you want to restore stock drivers)."
                )
            if os.path.isdir(CLONE_DIR):
                ui.info(f"Preserved build directory for debugging: {CLONE_DIR}")
            ui.info("Run diagnostics anytime with: sudo python3 install_rtl8188eus.py --diagnose")
            ui.info("Please check the error output above and report an issue at:")
            ui.info("  https://github.com/cid-moosa/KALI-FOX/issues")

        sys.exit(0 if not any_failed else 1)
    except KeyboardInterrupt:
        _preserve_build_dir = True
        ui.warn("Interrupted by user")
        if os.path.isdir(CLONE_DIR):
            ui.info(f"Preserved build directory for debugging: {CLONE_DIR}")
        sys.exit(130)


if __name__ == "__main__":
    _bootstrap_rich()
    if not RICH_AVAILABLE:
        if PREVIEW_MODE or DIAGNOSE_MODE:
            print(
                "\n[INFO] Running in plain-text mode ('rich' is not installed).\n"
                "       Install 'rich' (apt install python3-rich or pip install rich)\n"
                "       for full animated TUI output.\n"
            )
        else:
            print(
                "\n[WARN] The 'rich' library could not be auto-installed.\n"
                "       The installer will work fine with plain text output,\n"
                "       but for the best experience you can install it manually:\n\n"
                "         apt install python3-rich\n"
                "       or\n"
                "         pip install rich\n"
            )
    main()
