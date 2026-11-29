from __future__ import annotations

import sys
from pathlib import Path


def choose_url(config_file: Path) -> str:
    url = config_file.read_text(encoding="utf-8").strip() if config_file.exists() else ""
    if (url.startswith("https://") and "YOUR_PUBLIC_DOMAIN" not in url) or url.startswith("http://localhost") or url.startswith("http://127.0.0.1"):
        return url
    try:
        import tkinter as tk
        from tkinter import simpledialog, messagebox
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        url = simpledialog.askstring(
            "NEXI PUBLIC",
            "Add meg a NEXI PUBLIC weboldal címét (https://...):",
            parent=root,
        ) or ""
        root.destroy()
    except Exception:
        url = input("NEXI PUBLIC URL: ").strip()
    if not ((url.startswith("https://") and "YOUR_PUBLIC_DOMAIN" not in url) or url.startswith("http://localhost") or url.startswith("http://127.0.0.1")):
        raise ValueError("Biztonsági okból HTTPS cím szükséges (kivétel a helyi fejlesztői cím).")
    config_file.write_text(url, encoding="utf-8")
    return url


def main() -> None:
    import webview
    base_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    url = choose_url(base_dir / "nexi_public_url.txt")
    webview.create_window(
        "NEXI AI",
        url,
        width=1440,
        height=920,
        min_size=(960, 650),
        background_color="#090912",
    )
    webview.start(gui="edgechromium", debug=False)


if __name__ == "__main__":
    main()
