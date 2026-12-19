# Goobs WiFi Scanner

A lightweight 802.11 Wireless Network Scanner and Analysis Tool for Windows devices. Goobs WiFi Scanner is designed as a modern replacement for Homedale, providing a user-friendly GUI for wireless network analysis.

Goobs WiFi Scanner helps IT Technicians perform simple analysis of retail wireless networks. It's particularly useful for:

- Locating dead-zones and areas of poor coverage.
- Identifying co-channel interference.
- Optimizing wireless network placement and configuration.
- Troubleshooting connectivity issues.

**Current Version:** see `version` in `pyproject.toml`

**Release Date:** 2026.08.15

The desktop interface uses PySide6 (Qt) and runs the network, public-IP, and
speed-test operations on bounded background workers.

| **SSID** | **Broadcast MAC** | **Signal Strength** | **Channel** |
| --- | --- | --- | --- |
| Data | a1:b2:c3:e4:f6:78 | Percentage/100 | Data |

## Quick Start

Run from a PowerShell window in the repository root:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python main.py
```

Run the test suite:

```powershell
.\venv\Scripts\Activate.ps1
python -m pytest --quiet
```

Build the Windows executable:

```powershell
.\venv\Scripts\Activate.ps1
python build_app.py
deactivate
```

The build creates both:

- `dist\Goobs-WiFi-Scanner-<version>.exe` for versioned releases
- `dist\Goobs-WiFi-Scanner.exe` as the stable local shortcut target

## Repair the desktop shortcut

Update an existing shortcut to the stable executable:

```powershell
$repository = (Get-Location).Path
$desktop = [Environment]::GetFolderPath("Desktop")
$shortcutPath = Join-Path $desktop "Goobs-WiFi-Scanner.lnk"
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = Join-Path $repository "dist\Goobs-WiFi-Scanner.exe"
$shortcut.WorkingDirectory = $repository
$shortcut.IconLocation = Join-Path $repository "assets\icon.ico"
$shortcut.Save()
```

Run `python build_app.py` again after code updates, then relaunch from the
desktop shortcut. The stable executable remains unchanged in name across
versions.

## Branch promotion

Use **Actions → Promote Branch → Run workflow**:

1. Promote a feature branch to `nightly`.
2. Test `nightly`.
3. Promote `nightly` to `stable` for the release build; stable promotions are limited to once every 30 days.

Promotions are fast-forward-only, so the workflow stops instead of overwriting branch history when branches diverge. Emergency bypass is available for urgent stable releases.

### Screenshots

![GWS_Image](https://github.com/user-attachments/assets/f7a82210-8c43-47f5-90b8-c1bf56cf6e3f)

```txt
----------------------------------------
| File | Help |
----------------------------------------
| SSID          | MAC Address  | Signal | Channel |  ⬆⬇ Scrollbar
|--------------|--------------|--------|--------|
| WiFi-Home    | a1:b2:c3:e4:f6:68  | 67%    | 6      |
| Guest-Network| a1:b2:c3:e4:f6:69  | 45%    | 11     |
----------------------------------------
Reference:   [ INC000012345 ]
Department:  [ Mens Shoes   ]
[ Scan Wi-Fi ]
----------------------------------------
Last Updated: 14:35:21
```
