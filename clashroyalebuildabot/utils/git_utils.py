import subprocess

from loguru import logger


def check_and_pull_updates() -> None:
    try:
        subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as e:
        stderr = (e.stderr or "").lower()
        if "not a git repository" in stderr:
            logger.debug("Git metadata not available. Skipping update checks.")
            return
        logger.debug(f"Skipping update checks: {e.stderr}")
        return
