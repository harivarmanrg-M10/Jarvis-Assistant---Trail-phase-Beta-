THEMES = {
    "Arc Cyan": {
        "bg": "rgba(7, 13, 25, 232)",
        "panel_bg": "rgba(10, 18, 34, 240)",
        "border": "#00F0FF",
        "accent": "#00F0FF",
        "text": "#E2F1FF",
        "muted": "#64748B",
        "button_bg": "rgba(0, 240, 255, 28)",
        "button_hover": "rgba(0, 240, 255, 65)",
    },
    "Stealth Obsidian": {
        "bg": "rgba(12, 12, 16, 238)",
        "panel_bg": "rgba(18, 18, 24, 245)",
        "border": "#475569",
        "accent": "#E2E8F0",
        "text": "#F8FAFC",
        "muted": "#64748B",
        "button_bg": "rgba(226, 232, 240, 22)",
        "button_hover": "rgba(226, 232, 240, 50)",
    },
    "Amber Tactical": {
        "bg": "rgba(20, 13, 6, 235)",
        "panel_bg": "rgba(28, 18, 8, 242)",
        "border": "#FFB800",
        "accent": "#FFB800",
        "text": "#FEF3C7",
        "muted": "#92400E",
        "button_bg": "rgba(255, 184, 0, 28)",
        "button_hover": "rgba(255, 184, 0, 65)",
    },
}

VOICE_PRESETS = {
    "Ryan (UK — Classic Jarvis)": "en-GB-RyanNeural",
    "Guy (US — Deep Tactical)": "en-US-GuyNeural",
    "Aria (US — Crisp Assistant)": "en-US-AriaNeural",
}


def build_stylesheet(theme_name: str) -> str:
    t = THEMES.get(theme_name, THEMES["Arc Cyan"])
    return f"""
        QFrame#HudContainer {{
            background-color: {t["bg"]};
            border: 1px solid {t["border"]};
            border-radius: 18px;
        }}
        QFrame#ControlPanel {{
            background-color: {t["panel_bg"]};
            border-top: 1px solid {t["border"]};
            border-bottom-left-radius: 17px;
            border-bottom-right-radius: 17px;
        }}
        QLabel#StateLabel {{
            color: {t["accent"]};
            font-family: "Consolas", "Segoe UI", monospace;
            font-size: 13px;
            font-weight: bold;
            letter-spacing: 1.5px;
        }}
        QLabel#SubLabel {{
            color: {t["muted"]};
            font-family: "Consolas", "Segoe UI", monospace;
            font-size: 10px;
        }}
        QLabel.SectionTitle {{
            color: {t["text"]};
            font-family: "Segoe UI", sans-serif;
            font-size: 11px;
            font-weight: 600;
        }}
        QComboBox, QSpinBox {{
            background-color: rgba(255, 255, 255, 12);
            color: {t["text"]};
            border: 1px solid {t["border"]};
            border-radius: 6px;
            padding: 4px 8px;
            font-size: 12px;
        }}
        QComboBox QAbstractItemView {{
            background-color: #0B1120;
            color: {t["text"]};
            selection-background-color: {t["button_hover"]};
        }}
        QCheckBox {{
            color: {t["text"]};
            font-size: 12px;
            spacing: 8px;
        }}
        QProgressBar {{
            background-color: rgba(255, 255, 255, 15);
            border: 1px solid {t["muted"]};
            border-radius: 4px;
            height: 8px;
            text-align: center;
        }}
        QProgressBar::chunk {{
            background-color: {t["accent"]};
            border-radius: 3px;
        }}
        QPushButton {{
            background-color: {t["button_bg"]};
            color: {t["text"]};
            border: 1px solid {t["border"]};
            border-radius: 6px;
            padding: 5px 10px;
            font-family: "Consolas", monospace;
            font-size: 11px;
        }}
        QPushButton:hover {{
            background-color: {t["button_hover"]};
        }}
        QPushButton#QuitBtn {{
            border-color: #EF4444;
            color: #FCA5A5;
            background-color: rgba(239, 68, 68, 30);
        }}
        QPushButton#QuitBtn:hover {{
            background-color: rgba(239, 68, 68, 80);
        }}
    """