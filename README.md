# 🦊 KALI-FOX

> **Origin:** Built as the dedicated **Kali Linux** version of [**PIPY-FOX**](https://github.com/cid-moosa/PIPY-FOX) (the original Parrot OS release).

**KALI-FOX** is a single-file Python 3 CLI automation script built for **Kali Linux** (Recommended OS: **Kali Linux**).  
It automates installing drivers for **TP-Link USB Wi-Fi adapters (V2 / V3 / V4)** (Realtek RTL8188EUS chipset).

The main goal of this automation is to install drivers that allow **monitor mode** and **packet injection** *where the driver and chipset support those features*.

> ⚠️ KALI-FOX does **not** create, modify, or own any drivers.  
> It only automates the installation process.  
> All rights, original copyrights, and responsibility for the drivers belong to their original authors (**aircrack-ng**, **gglluukk**, **lwfinger**).

---

## What this project does

- Uses **one Python file** (`install_rtl8188eus.py`)
- Runs fully in the terminal (CLI with finite Rich TUI animations and plain-text fallback)
- Installs Kali's official `realtek-rtl8188eus-dkms` driver, Realtek firmware (`firmware-realtek`), and required build/USB tools (`usbutils`, `rfkill`, `iw`, `iproute2`, `kmod`)
- Automatically cleans duplicate legacy `8188eu/<ver>` DKMS entries when Kali's `realtek-rtl8188eus` package is registered
- Blacklists incompatible stock drivers (`r8188eu` & `rtl8xxxu`) and refreshes `initramfs` when rules change
- Auto-repairs build warnings and API mismatches on modern Kali kernels (6.8+ / 7.x+) without breaking `Makefile` via `Kbuild`
- Deletes temporary build files (`/usr/src/rtl8188eus`, `/tmp/rtl8188eus`, `/tmp/8188eu`) on success while **preserving the `KALI-FOX` folder**
- Automatically enters **Health Check Mode** when the custom `8188eu` driver is already installed (12 deep checks + auto-heal + verification re-scan)
- Includes `--diagnose` read-only check when `lsusb` shows the adapter but `iwconfig` shows no `wlan0`
- Includes `--fix-monitor` tool to automatically configure Monitor Mode & Wifite
- Automatically reboots the system upon successful installation in interactive TTY mode (10s countdown; press `Ctrl+C` to cancel)

---

## Supported models

This project targets **TP-Link TL-WN722N V2 / V3 / V4** (Realtek RTL8188EUS chipset).

| USB ID (`lsusb`) | Chipset / Adapter | Driver |
|------------------|-------------------|--------|
| `2357:010c` | TP-Link TL-WN722N V2 / V3 / V4 (RTL8188EUS) | ✅ `8188eu` (supported) |
| `0bda:8179` | Realtek RTL8188EUS | ✅ `8188eu` (supported) |
| `0bda:0179` | Realtek RTL8188ETV | ✅ `8188eu` (supported) |
| `0cf3:9271` | TP-Link TL-WN722N **V1** (Atheros AR9271) | Native `ath9k_htc` (no install needed) |
| `0bda:f179` | Realtek RTL8188**FTV** | `rtl8188fu` (different driver) |
| `0bda:818b` | Realtek RTL8192EU | `8192eu` (different driver) |

---

## Requirements

- Kali Linux *(Recommended OS)*
- Python **3.8 or newer**
- Root / `sudo` access
- Internet connection (to download drivers, kernel headers & dependencies)

---

## Quick Start (Step-by-Step)

### STEP 1: Plug in the adapter and verify detection

Open a terminal and run:
```bash
lsusb
```
Look for `2357:010c` (TP-Link TL-WN722N V2/V3/V4) or `0bda:8179`.

### STEP 2: Clone the repository

```bash
git clone https://github.com/cid-moosa/KALI-FOX.git
cd KALI-FOX
```

### STEP 3: Run KALI-FOX

```bash
sudo python3 install_rtl8188eus.py
```

### STEP 4: Verify `wlan0` appears

```bash
iwconfig
```

### STEP 5: Enable Monitor Mode & Run Wifite (Optional)

```bash
sudo python3 install_rtl8188eus.py --fix-monitor
sudo wifite -i wlan0 --kill
```

---

## CLI Flags

| Flag | Description |
|------|-------------|
| `--fix-monitor`, `-m` | Configure Monitor Mode automatically and show Wifite troubleshooting tips |
| `--diagnose` | Read-only check when `lsusb` sees the adapter but `iwconfig` shows no `wlan0` (checks headers, DKMS duplicates, `8188eu.ko`, `blacklist 8188eu`, firmware, Secure Boot, USB ID, `dmesg`) |
| `--force-install` | Skip Health Check Mode and Strategy 0 DKMS reuse to run a fresh installation |
| `--no-update` | Skip the automatic fast-forward self-update check |
| `--fast` | Scale finite animation delays by `0.35x` for snappier runs (keeps the real 10s reboot countdown intact) |
| `--preview-animations` | Safely preview all finite animations without root, self-update, cleanup, or reboot |

---

## Troubleshooting: `lsusb` Shows Adapter, but `iwconfig` Shows No `wlan0`

If `iwconfig` prints only:
```text
lo        no wireless extensions.
eth0      no wireless extensions.
```

### 1. Pull Latest & Run Diagnostics (Single Command)

Run this from `~` on Kali Linux to pull the latest version and check the exact blocker:

```bash
([ -d ~/KALI-FOX/.git ] && git -C ~/KALI-FOX pull --ff-only || git clone https://github.com/cid-moosa/KALI-FOX.git ~/KALI-FOX) && sudo python3 ~/KALI-FOX/install_rtl8188eus.py --diagnose
```

### 2. One-Command Fix (Missing Kernel Headers & Duplicate DKMS Entries)

On Kali Linux rolling (e.g., `7.1.5+kali-amd64`), two common issues prevent `8188eu.ko` from building:
- **Missing matching kernel headers** (`dkms status` shows `: added` instead of `: installed`)
- **Duplicate DKMS registrations** (`8188eu/5.3.9` colliding with Kali's `realtek-rtl8188eus/...`)

Run this single command on Kali (works in both `zsh` and `bash`) to inspect `lsusb`, remove any stale duplicate `8188eu/5.3.9` DKMS entry, install matching headers (or upgrade to `linux-headers-amd64` if Kali rolled past your kernel), build via DKMS, load `8188eu`, and verify with `iwconfig`:

```bash
lsusb; sudo dkms remove -m 8188eu -v 5.3.9 --all 2>/dev/null || true; sudo apt update && if sudo apt install -y "linux-headers-$(uname -r)"; then sudo dkms autoinstall -k "$(uname -r)" && sudo depmod -a && sudo modprobe 8188eu && iwconfig; else sudo apt install -y linux-headers-amd64 && sudo apt full-upgrade -y && echo ">>> REBOOT REQUIRED: run 'sudo reboot', then re-run this command."; fi
```

- If it prints `>>> REBOOT REQUIRED`, run `sudo reboot`, then run the same command again after booting into the new kernel.
- Once `iwconfig` lists `wlan0` (or `wlan1`), you are ready to use it (or run `sudo python3 ~/KALI-FOX/install_rtl8188eus.py --fix-monitor`).

### 3. Other Common Causes

- **VMware / VirtualBox USB passthrough:** Attach the adapter directly to the Kali VM (`VM -> Removable Devices -> Connect`) instead of leaving it connected to Windows/macOS.
- **UEFI Secure Boot:** Unsigned out-of-tree `8188eu.ko` modules are rejected when Secure Boot is enabled (`Key was rejected by service`). Disable Secure Boot in BIOS/UEFI (or enroll a MOK key) and reboot.
- **Wrong USB chipset:** Check `lsusb` against the table above — e.g., `0bda:f179` (RTL8188FTV) requires `rtl8188fu`, not `8188eu`.

---

## Self-Update & Folder Safety

- KALI-FOX **never deletes its own repository folder**. Only temporary build directories (`/usr/src/rtl8188eus`, `/tmp/rtl8188eus`, `/tmp/8188eu`) are cleaned up after a successful installation (and `/usr/src/rtl8188eus` is preserved on failure for debugging).
- Auto-update runs `git` anchored to the script directory as `.git`'s non-root owner (via `sudo -u`) to avoid root-owned files in `.git/`, skips when tracked files have local edits, and uses fast-forward-only merges (`git merge --ff-only origin/master`).

---

## Author & Credits

- Created with ❤️ by **[cid-moosa](https://github.com/cid-moosa)**
- Driver Source Credits & Author Rights: [aircrack-ng](https://github.com/aircrack-ng/rtl8188eus) · [gglluukk](https://github.com/gglluukk/rtl8188eus) · [lwfinger](https://github.com/lwfinger/rtl8188eu)
- License: [MIT License](LICENSE)
