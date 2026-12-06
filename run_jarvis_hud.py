
import asyncio
import os
import sys
import threading
from PySide6.QtWidgets import QApplication

from UI.settings_manager import SettingsManager
from UI.hud import JarvisHUD, HudBridge
import voice_jarvis


def start_voice_backend(bridge: HudBridge, settings: SettingsManager):
    """Runs the async voice_jarvis loop inside a background daemon thread."""
    try:
        asyncio.run(voice_jarvis.run_voice_jarvis(bridge=bridge, settings=settings))
    except Exception as e:
        print(f"[Voice Backend Error] {e}")
        bridge.shutdown_requested.emit("Voice backend crashed")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    settings = SettingsManager()
    bridge = HudBridge()

    hud = JarvisHUD(settings=settings, bridge=bridge)
    hud.show()

    voice_thread = threading.Thread(
        target=start_voice_backend,
        args=(bridge, settings),
        daemon=True,
    )
    voice_thread.start()

    exit_code = app.exec()
    settings.save()
    os._exit(exit_code)