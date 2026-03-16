# pylint: disable=consider-using-with

import base64
import os
import platform
import shutil
import subprocess
import threading
import time
import zipfile
from io import BytesIO

from loguru import logger
from PIL import Image as PILImage
import requests
from tqdm import tqdm

from clashroyalebuildabot.constants import ADB_DIR
from clashroyalebuildabot.constants import ADB_PATH
from clashroyalebuildabot.constants import EMULATOR_DIR
from clashroyalebuildabot.constants import SCREENSHOT_HEIGHT
from clashroyalebuildabot.constants import SCREENSHOT_WIDTH
from error_handling import WikifiedError

try:
    import av
except ImportError:
    av = None


class Emulator:
    def __init__(
        self,
        device_serial,
        ip,
        adb_executable=None,
        use_screenrecord=True,
    ):
        self.device_serial = device_serial
        self.ip = ip
        self.adb_path = self._resolve_adb_path(adb_executable)

        self.frame_thread = None
        self.video_thread = None
        self.frame = None
        self.frame_lock = threading.Lock()
        self.frame_updated_at = None
        self.codec = None
        self.decode_error_count = 0
        self.last_frame_age_sec = None
        self.last_screenshot_duration_sec = 0.0
        self.last_capture_mode = (
            "screenrecord" if use_screenrecord else "adb_screencap"
        )
        self.os_name = platform.system().lower()
        self.use_screenrecord = bool(use_screenrecord and av is not None)

        self._install_adb()
        self._restart_server()
        self.device_serial = self._get_valid_device_serial()
        self.width, self.height = self._get_width_and_height()
        if self.use_screenrecord:
            self.codec = av.codec.CodecContext.create("h264", "r")
            self._start_recording()
            self._start_updating_frame()
        else:
            if av is None and use_screenrecord:
                logger.warning(
                    "PyAV not installed, falling back to adb screencap mode."
                )
            else:
                logger.warning("Using adb screencap mode.")

    @staticmethod
    def _resolve_adb_path(adb_executable):
        if adb_executable:
            return os.path.normpath(adb_executable)

        if os.path.isfile(ADB_PATH):
            return ADB_PATH

        adb_in_path = shutil.which("adb")
        if adb_in_path:
            return os.path.normpath(adb_in_path)

        ldplayer_adb = os.path.normpath(r"D:\LDPlayer\LDPlayer9\adb.exe")
        if os.path.isfile(ldplayer_adb):
            return ldplayer_adb

        return ADB_PATH

    def _get_valid_device_serial(self):
        try:
            logger.info(
                f"Trying to connect to device '{self.device_serial}' from config."
            )
            self._run_command(["get-state"])
            logger.info(
                f"Successfully connected to the device '{self.device_serial}' from config."
            )
            return self.device_serial
        except Exception as e:
            logger.warning(
                f"Device '{self.device_serial}' not found or not accessible: {str(e)}"
            )
            logger.warning(
                "Trying to find a connected device via adb devices..."
            )

            try:
                devices_output = subprocess.check_output(
                    [self.adb_path, "devices"]
                ).decode("utf-8")
                available_devices = [
                    line.split()[0]
                    for line in devices_output.splitlines()
                    if "\tdevice" in line
                ]

                if not available_devices:
                    raise WikifiedError(
                        "006", "No connected devices found"
                    ) from e

                fallback_device_serial = available_devices[0]
                logger.info(
                    f"Using the first available device: {fallback_device_serial}"
                )
                return fallback_device_serial
            except subprocess.CalledProcessError as adb_error:
                logger.error(
                    f"Failed to execute adb devices: {str(adb_error)}"
                )
                raise WikifiedError(
                    "006", "Could not find a valid device to connect to."
                ) from adb_error

    def _start_recording(self):
        cmd = (
            f"""#!/bin/bash
            while true; do
                screenrecord --output-format=h264 --time-limit "179" """
            f"""--size "{self.width}x{self.height}" --bit-rate "5M" -
            done\n"""
        )
        cmd = base64.standard_b64encode(cmd.encode("utf-8")).decode("utf-8")
        cmd = ["echo", cmd, "|", "base64", "-d", "|", "sh"]
        cmd = " ".join(cmd) + "\n"
        self.video_thread = subprocess.Popen(
            [self.adb_path, "-s", self.device_serial, "shell", cmd],
            stderr=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            bufsize=0,
        )

    def _install_adb(self):
        if os.path.isfile(self.adb_path):
            return

        basename = f"platform-tools-latest-{self.os_name}.zip"
        zip_path = os.path.join(EMULATOR_DIR, basename)
        adb_url = f"https://dl.google.com/android/repository/{basename}"

        response = requests.get(adb_url, stream=True, timeout=60)
        response.raise_for_status()
        total_size = int(response.headers.get("content-length", 0))
        chunk_size = 1024 * 1024  # 1 MB chunks
        total_size_mb = total_size / chunk_size

        with open(zip_path, "wb") as file:
            with tqdm(
                unit="MB",
                desc="Downloading ADB",
                unit_scale=True,
                unit_divisor=1024,
                total=total_size_mb,
            ) as pbar:
                for chunk in response.iter_content(chunk_size=chunk_size):
                    if chunk:
                        size = file.write(chunk)
                        pbar.update(size / chunk_size)
        with zipfile.ZipFile(zip_path, "r") as zip_ref:
            zip_ref.extractall(EMULATOR_DIR)
        os.remove(zip_path)
        self.adb_path = ADB_PATH

    def _run_command(self, command, include_device=True):
        command = [
            self.adb_path,
            *(["-s", self.device_serial] if include_device else []),
            *command,
        ]
        logger.debug(" ".join(command))
        try:
            start_time = time.time()
            result = subprocess.run(
                command,
                cwd=EMULATOR_DIR,
                capture_output=True,
                check=True,
                text=True,
            )
            end_time = time.time()
            logger.debug(
                f"Command executed in {end_time - start_time} seconds"
            )
        except subprocess.CalledProcessError as e:
            logger.error(str(e))
            logger.error(f"stdout: {e.stdout}")
            logger.error(f"stderr: {e.stderr}")
            raise WikifiedError("007", "ADB command failed.") from e

        if result.returncode != 0:
            logger.error(f"Error executing command: {result.stderr}")
            raise WikifiedError(
                "007", "ADB command failed."
            ) from RuntimeError(result.stderr)

        return result.stdout

    def _restart_server(self):
        self._run_command(["kill-server"], include_device=False)
        self._run_command(["start-server"], include_device=False)

    def _update_frame(self):
        logger.debug("Starting to update frames...")
        for line in iter(self.video_thread.stdout.readline, b""):
            try:
                last_frame = self._get_last_frame(line)
                if not last_frame:
                    continue

                next_frame = last_frame.reformat(
                    width=SCREENSHOT_WIDTH,
                    height=SCREENSHOT_HEIGHT,
                    format="rgb24",
                ).to_image()
                frame_ts = time.time()
                with self.frame_lock:
                    self.frame = next_frame
                    self.frame_updated_at = frame_ts
                self.decode_error_count = 0
            except Exception as e:
                logger.error(f"Unexpected error in frame update: {str(e)}")
                self.decode_error_count += 1
                if self.decode_error_count >= 3:
                    logger.warning(
                        "Screenrecord decoding is unstable, falling back to adb screencap mode."
                    )
                    self._disable_screenrecord_mode()
                    return

    def _get_last_frame(self, line):
        if not line:
            return None

        if self.os_name == "windows":
            line = line.replace(b"\r\n", b"\n")

        packets = self.codec.parse(line)
        if not packets:
            return None

        frames = self.codec.decode(packets[-1])
        if not frames:
            return None
        return frames[-1]

    def _capture_screenshot_with_adb(self):
        command = [
            self.adb_path,
            "-s",
            self.device_serial,
            "exec-out",
            "screencap",
            "-p",
        ]
        logger.debug(" ".join(command))
        try:
            result = subprocess.run(
                command,
                cwd=EMULATOR_DIR,
                capture_output=True,
                check=True,
            )
        except subprocess.CalledProcessError as e:
            logger.error(str(e))
            raise WikifiedError("007", "ADB screenshot failed.") from e

        image = PILImage.open(BytesIO(result.stdout)).convert("RGB")
        return image.resize((SCREENSHOT_WIDTH, SCREENSHOT_HEIGHT))

    def _start_updating_frame(self):
        self.frame_thread = threading.Thread(target=self._update_frame)
        self.frame_thread.daemon = True
        self.frame_thread.start()

    def _disable_screenrecord_mode(self):
        self.use_screenrecord = False
        self.frame = None
        self.frame_updated_at = None
        self.last_capture_mode = "adb_screencap"
        self.decode_error_count = 0
        try:
            if self.video_thread is not None and self.video_thread.poll() is None:
                self.video_thread.terminate()
        except Exception as e:
            logger.debug(f"Failed to terminate screenrecord process cleanly: {e}")
        self.video_thread = None
        self.codec = None

    def _get_width_and_height(self):
        window_size = self._run_command(["shell", "wm", "size"]).strip()
        window_size = window_size.replace("Physical size: ", "")
        width, height = tuple(int(i) for i in window_size.split("x"))
        return width, height

    def stop_game(self):
        self._run_command(
            ["shell", "am", "force-stop", "com.supercell.clashroyale"]
        )

    def start_game(self):
        self._run_command(
            [
                "shell",
                "am",
                "start",
                "-n",
                "com.supercell.clashroyale/com.supercell.titan.GameApp",
            ]
        )

    def click(self, x, y):
        self._run_command(["shell", "input", "tap", str(x), str(y)])

    def take_screenshot(self) -> PILImage.Image:
        logger.debug("Starting to take screenshot...")
        started_at = time.time()
        if not self.use_screenrecord:
            screenshot = self._capture_screenshot_with_adb()
            self.last_screenshot_duration_sec = time.time() - started_at
            self.last_frame_age_sec = 0.0
            self.last_capture_mode = "adb_screencap"
            return screenshot

        while self.frame is None:
            time.sleep(0.01)
            continue

        with self.frame_lock:
            screenshot = self.frame.copy()
            if self.frame_updated_at is None:
                self.last_frame_age_sec = None
            else:
                self.last_frame_age_sec = max(
                    0.0, time.time() - self.frame_updated_at
                )
        self.last_screenshot_duration_sec = time.time() - started_at
        self.last_capture_mode = "screenrecord"
        return screenshot

    def load_deck(self, cards):
        id_str = ";".join([str(card.id_) for card in cards])
        slot_str = ";".join("0" for _ in range(len(cards)))
        url = "&".join(
            [
                f"https://link.clashroyale.com/en/?clashroyale://copyDeck?deck={id_str}",
                f"slots={slot_str}",
                "tt=159000000",
                "l=Royals",
                "id=JR2RU0L90",
            ]
        )

        self._run_command(
            [
                "shell",
                "am",
                "start",
                "-n",
                "com.android.chrome/com.google.android.apps.chrome.Main",
                "-d",
                f"'{url}'",
            ]
        )
        input("Press a key when you've finished copying the deck ")
