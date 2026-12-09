import subprocess
import time


def send_to_pane(pane: str, text: str, delay: float = 0.5) -> None:
    """Type text into a tmux pane, then press Enter. Raise if the pane does not exist."""
    # "--" ends options, so text starting with "-" is typed, not parsed as a flag.
    subprocess.run(["tmux", "send-keys", "-t", pane, "-l", "--", text], check=True)
    time.sleep(delay)  # Enter sent too fast leaves the text unsubmitted in Claude's input box
    subprocess.run(["tmux", "send-keys", "-t", pane, "Enter"], check=True)
