"""The website owns its outputs. Its parent SDK supplies measured inputs."""
from pathlib import Path
import subprocess
import sys

WEBSITE = Path(__file__).resolve().parents[1]
SITE = WEBSITE / 'site'
SDK = WEBSITE.parent
sys.path.insert(0, str(SDK / 'scripts'))


def website_git(*args):
    return subprocess.check_output(['git', '-C', WEBSITE, *args], text=True).strip()
