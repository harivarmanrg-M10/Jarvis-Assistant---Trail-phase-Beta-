import os
import ctypes
from pathlib import Path
from fastmcp import FastMCP

mcp = FastMCP("jarvis-hands")

# Windows shell folder constants (CSIDL)
CSIDL_PERSONAL = 5      # Documents
CSIDL_DESKTOPDIRECTORY = 16  # Desktop

def resolve_target_folder(location: str) -> Path:
    """
    Resolve a target folder path on Windows using the Windows Shell API.

    Uses ctypes.windll.shell32.SHGetFolderPathW to locate real shell folders
    even when OneDrive sync is active. The 'location' argument must be one of:
      - "documents"   -> personal documents folder
      - "desktop"     -> desktop directory
      - "downloads"   -> %USERPROFILE%\Downloads
      - "workspace"   -> the jarvis-lite project directory (default)

    Returns a pathlib.Path object.
    """
    loc = location.lower().strip()

    if loc == "documents":
        # CSIDL_PERSONAL points to the Documents folder
        buf = ctypes.create_unicode_buffer(ctypes.wintypes.MAX_PATH)
        ctypes.windll.shell32.SHGetFolderPathW(None, CSIDL_PERSONAL, None, 0, buf)
        return Path(buf.value)

    if loc == "desktop":
        # CSIDL_DESKTOPDIRECTORY points to the Desktop folder
        buf = ctypes.create_unicode_buffer(ctypes.wintypes.MAX_PATH)
        ctypes.windll.shell32.SHGetFolderPathW(None, CSIDL_DESKTOPDIRECTORY, None, 0, buf)
        return Path(buf.value)

    if loc == "downloads":
        # Use the Windows known folder for Downloads via shell32 for consistency
        # Fallback to Path.home() / "Downloads" if shell32 call fails
        try:
            buf = ctypes.create_unicode_buffer(ctypes.wintypes.MAX_PATH)
            # SHGetFolderPathW CSIDL_DOWNLOADS = 0x0008, but using known folder is more reliable
            # We'll fall back to home/Downloads
            return Path.home() / "Downloads"
        except Exception:
            return Path.home() / "Downloads"

    # "workspace" or any unrecognized value -> project directory
    return Path(__file__).resolve().parent


@mcp.tool()
def list_workspace_files(directory: str = ".") -> str:
    """List all files and folders inside a given directory path."""
    try:
        items = os.listdir(directory)
        return "\n".join(items) if items else "The directory is empty."
    except Exception as e:
        return f"Error reading directory: {str(e)}"


@mcp.tool()
def create_note(filename: str, content: str, location: str = "workspace") -> str:
    """
    Create or overwrite a text or markdown file with the given content.

    The `location` parameter tells Jarvis which shell folder to save the file into.
    Accepted values (passed from the LLM / user):
      - "workspace"  (default) -> the jarvis-lite project directory
      - "documents"  -> Windows Documents folder (even if OneDrive synced)
      - "desktop"    -> Windows Desktop folder
      - "downloads"  -> Windows Downloads folder

    The filename is sanitized using os.path.basename to block path traversal,
    and the file is written using the resolved target folder path.

    Returns a plain-text confirmation containing the full saved path,
    e.g.  Saved notes.txt to C:\\Users\\harivarman\\OneDrive\\Documents\\notes.txt
    """
    safe_name = os.path.basename(filename)
    target_dir = resolve_target_folder(location)

    try:
        target_path = target_dir / safe_name
        target_path.write_text(content, encoding="utf-8")
        return f"Saved '{safe_name}' to {target_path}"
    except Exception as e:
        return f"Error saving file: {str(e)}"


if __name__ == "__main__":
    mcp.run(transport="stdio")
