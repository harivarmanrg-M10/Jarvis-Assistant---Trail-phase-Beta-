import json
from datetime import date
from pathlib import Path
import psutil

try:
    from UI.themes import VOICE_PRESETS
except ImportError:
    from themes import VOICE_PRESETS

SETTINGS_PATH = Path(__file__).resolve().parent.parent / "settings.json"

DEFAULT_GAMES = [
    "valorant.exe",
    "cs2.exe",
    "r5apex.exe",
    "gta5.exe",
    "cyberpunk2077.exe",
    "eldenring.exe",
    "witcher3.exe",
    "fortniteclient-win64-shipping.exe",
    "overwatch.exe",
    "dota2.exe",
    "league of legends.exe",
    "cod.exe",
    "bg3.exe",
    "bg3_dx11.exe",
    "rdr2.exe",
    "forzahorizon5.exe",
]

DEFAULT_SETTINGS = {
    "theme": "Arc Cyan",
    "voice_label": "Ryan (UK — Classic Jarvis)",
    "daily_limit_minutes": 120,
    "used_seconds_today": 0,
    "last_reset_date": date.today().isoformat(),
    "game_mode_enabled": True,
    "game_executables": DEFAULT_GAMES,
}


class SettingsManager:
    def __init__(self, path: Path = SETTINGS_PATH):
        self.path = path
        self.data = dict(DEFAULT_SETTINGS)
        self._unsaved_ticks = 0
        self.load()

    def load(self):
        if self.path.exists():
            try:
                saved = json.loads(self.path.read_text(encoding="utf-8"))
                self.data.update(saved)
            except (json.JSONDecodeError, OSError):
                pass
        self._check_midnight_reset()
        self.save()

    def save(self):
        try:
            self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
            self._unsaved_ticks = 0
        except OSError as e:
            print(f"[Settings] Warning: could not save settings.json: {e}")

    def _check_midnight_reset(self):
        today = date.today().isoformat()
        if self.data.get("last_reset_date") != today:
            self.data["used_seconds_today"] = 0
            self.data["last_reset_date"] = today

    def tick_second(self) -> bool:
        """Increment daily usage by 1s. Returns True if daily limit is reached."""
        self._check_midnight_reset()
        self.data["used_seconds_today"] += 1
        self._unsaved_ticks += 1

        # Persist to disk every 10 seconds to minimize SSD writes
        if self._unsaved_ticks >= 10:
            self.save()

        limit_mins = self.data.get("daily_limit_minutes", 0)
        if limit_mins > 0 and self.data["used_seconds_today"] >= limit_mins * 60:
            self.save()
            return True
        return False

    def usage_percent(self) -> int:
        limit_mins = self.data.get("daily_limit_minutes", 0)
        if limit_mins <= 0:
            return 0
        pct = int((self.data["used_seconds_today"] / (limit_mins * 60)) * 100)
        return min(100, max(0, pct))

    def remaining_text(self) -> str:
        limit_mins = self.data.get("daily_limit_minutes", 0)
        if limit_mins <= 0:
            return "Unlimited"
        rem_secs = max(0, (limit_mins * 60) - self.data["used_seconds_today"])
        mins, secs = divmod(rem_secs, 60)
        return f"{mins}m {secs:02d}s left"

    def get_voice_id(self) -> str:
        label = self.data.get("voice_label", "Ryan (UK — Classic Jarvis)")
        return VOICE_PRESETS.get(label, "en-GB-RyanNeural")

    def detect_running_game(self) -> str | None:
        """Returns the executable name of a running game, or None."""
        if not self.data.get("game_mode_enabled", True):
            return None
        watchlist = {exe.lower() for exe in self.data.get("game_executables", [])}
        if not watchlist:
            return None

        for proc in psutil.process_iter(["name"]):
            try:
                name = proc.info.get("name")
                if name and name.lower() in watchlist:
                    return name
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        return None