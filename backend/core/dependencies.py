"""
Dependency checker — verifies that required system tools are available
in PATH before the server starts accepting requests.

Called once from main.py at startup.
"""

import shutil
import sys


REQUIRED_TOOLS = [
    {
        "name": "adb",
        "install_hint": (
            "Install Android SDK Platform Tools: "
            "https://developer.android.com/tools/releases/platform-tools"
        ),
        "required": True,
    },
]

OPTIONAL_TOOLS = [
    {
        "name": "frida",
        "install_hint": "pip install frida-tools  (needed for the Frida Bridge module)",
        "required": False,
    },
    {
        "name": "objection",
        "install_hint": "pip install objection  (needed for the Objection Bridge module)",
        "required": False,
    },
]


def check_dependencies() -> None:
    """
    Check all required and optional system tools.
    Exits with a clear error message if a required tool is missing.
    Prints a warning for missing optional tools.
    """
    print("Checking system dependencies...")

    for tool in REQUIRED_TOOLS:
        if shutil.which(tool["name"]) is None:
            print(f"\n[ERROR] Required tool not found: '{tool['name']}'")
            print(f"        {tool['install_hint']}")
            print("\nServer startup aborted.")
            sys.exit(1)
        else:
            print(f"  [OK] {tool['name']}")

    for tool in OPTIONAL_TOOLS:
        if shutil.which(tool["name"]) is None:
            print(f"  [WARN] Optional tool not found: '{tool['name']}'")
            print(f"         {tool['install_hint']}")
        else:
            print(f"  [OK] {tool['name']}")

    print("Dependency check passed.\n")
