import os
import time
import random
import threading
import subprocess
import urllib.request
import paho.mqtt.client as mqtt

IMAGE_URL = os.getenv("IMAGE_URL", "https://picsum.photos")
UPDATE_INTERVAL = int(os.getenv("UPDATE_INTERVAL", "60"))
_raw_timeout = int(os.getenv("OFFLINE_TIMEOUT", "0"))
OFFLINE_TIMEOUT = _raw_timeout if _raw_timeout > 0 else UPDATE_INTERVAL * 2
OFFLINE_TEXT = os.getenv("OFFLINE_TEXT", "CAMERA OFFLINE")

WIDTH = int(os.getenv("WIDTH", "720"))
HEIGHT = int(os.getenv("HEIGHT", "576"))

MQTT_HOST = os.getenv("MQTT_HOST", "")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER", "")
MQTT_PASS = os.getenv("MQTT_PASS", "")
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "camera/fake1/enable")
ALLOW_VALUES = [
    v.strip() for v in os.getenv("MQTT_ALLOW_VALUES", "1,true,ON,on").split(",")
]
STUB_TEXT = os.getenv("STUB_TEXT", "CAMERA DISABLED")

CURRENT_RAW = "/tmp/current.rgb"
TEMP_RAW = "/tmp/temp.rgb"
STUB_RAW = "/tmp/stub.rgb"
LAST_GOOD_IMG = "/tmp/last_good.img"

is_enabled = os.getenv("INITIAL_STATE", "false").lower() in (
    "1", "true", "yes", "on"
)
last_success_ts = 0.0
offline_shown = False

state_lock = threading.Lock()
file_lock = threading.Lock()

def create_stub():
    vf = (
        f"drawtext=text='{STUB_TEXT}':fontcolor=white:fontsize=42:"
        f"x=(w-text_w)/2:y=(h-text_h)/2,format=rgb24"
    )
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c=black:s={WIDTH}x{HEIGHT}:d=1",
        "-vf", vf, "-frames:v", "1", "-f", "rawvideo", STUB_RAW
    ], check=True)

def set_stub_active():
    global offline_shown
    offline_shown = False
    with file_lock:
        subprocess.run(["cp", "-f", STUB_RAW, TEMP_RAW], check=True)
        os.replace(TEMP_RAW, CURRENT_RAW)

def apply_offline_overlay():
    """Накладывает плашку OFFLINE_TEXT поверх последнего удачного кадра"""
    global offline_shown
    if offline_shown:
        return
    try:
        base_vf = (
            f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
            f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,"
            f"drawtext=text='{OFFLINE_TEXT}':fontcolor=white:fontsize=42:"
            f"box=1:boxcolor=black@0.8:boxborderw=16:"
            f"x=(w-text_w)/2:y=(h-text_h)/2,format=rgb24"
        )
        if os.path.isfile(LAST_GOOD_IMG):
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", LAST_GOOD_IMG, "-vf", base_vf,
                "-frames:v", "1", "-f", "rawvideo", TEMP_RAW
            ]
        else:
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", f"color=c=black:s={WIDTH}x{HEIGHT}:d=1",
                "-vf", base_vf, "-frames:v", "1", "-f", "rawvideo", TEMP_RAW
            ]
        subprocess.run(cmd, check=True)

        with file_lock:
            with state_lock:
                if not is_enabled:
                    return
            os.replace(TEMP_RAW, CURRENT_RAW)
            offline_shown = True
            print(f"[{time.strftime('%H:%M:%S')}] Камера недоступна > {OFFLINE_TIMEOUT}с, наложен текст '{OFFLINE_TEXT}'")
    except Exception as e:
        print(f"[{time.strftime('%H:%M:%S')}] Ошибка наложения текста недоступности: {e}")

def download_image():
    global last_success_ts, offline_shown
    with state_lock:
        if not is_enabled:
            return
    try:
        raw_dl = "/tmp/raw_download"
        if IMAGE_URL.startswith(("http://", "https://")):
            sep = "&" if "?" in IMAGE_URL else "?"
            rnd = f"{int(time.time() * 1000)}_{random.randint(100, 999)}"
            url = f"{IMAGE_URL}{sep}_t={rnd}"
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0",
                "Cache-Control": "no-cache"
            })
            with urllib.request.urlopen(req, timeout=15) as r, open(raw_dl, "wb") as f:
                f.write(r.read())
        elif os.path.isfile(IMAGE_URL):
            subprocess.run(["cp", "-f", IMAGE_URL, raw_dl], check=True)
        else:
            raise FileNotFoundError(f"Источник недоступен: {IMAGE_URL}")

        with state_lock:
            if not is_enabled:
                return

        vf = (
            f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
            f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,format=rgb24"
        )
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", raw_dl, "-vf", vf,
            "-frames:v", "1", "-f", "rawvideo", TEMP_RAW
        ], check=True)

        with file_lock:
            with state_lock:
                if not is_enabled:
                    return
            subprocess.run(["cp", "-f", raw_dl, LAST_GOOD_IMG], check=False)
            os.replace(TEMP_RAW, CURRENT_RAW)
            last_success_ts = time.monotonic()
            offline_shown = False
            print(f"[{time.strftime('%H:%M:%S')}] Картинка обновлена")
    except Exception as e:
        print(f"[{time.strftime('%H:%M:%S')}] Ошибка загрузки: {e}")
        if last_success_ts == 0.0:
            last_success_ts = time.monotonic()
        if (time.monotonic() - last_success_ts) >= OFFLINE_TIMEOUT:
            apply_offline_overlay()

def image_worker():
    while True:
        with state_lock:
            active = is_enabled
        if active:
            download_image()
        time.sleep(UPDATE_INTERVAL)

def on_connect(client, userdata, flags, rc):
    print(f"MQTT подключен (код {rc}), подписка на {MQTT_TOPIC}")
    client.subscribe(MQTT_TOPIC)

def on_message(client, userdata, msg):
    global is_enabled, last_success_ts, offline_shown
    payload = msg.payload.decode("utf-8", errors="ignore").strip()
    new_state = payload in ALLOW_VALUES
    with state_lock:
        if new_state != is_enabled:
            is_enabled = new_state
            print(f"[{time.strftime('%H:%M:%S')}] MQTT '{payload}' -> Показ: {is_enabled}")
            if not is_enabled:
                set_stub_active()
            else:
                last_success_ts = time.monotonic()
                offline_shown = False
                threading.Thread(target=download_image, daemon=True).start()

def start_mqtt():
    if not MQTT_HOST:
        print("MQTT_HOST не задан, работаем автономно")
        return
    client = mqtt.Client()
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASS)
    client.on_connect = on_connect
    client.on_message = on_message
    while True:
        try:
            client.connect(MQTT_HOST, MQTT_PORT, 60)
            client.loop_forever()
        except Exception as e:
            print(f"Ошибка MQTT: {e}, повтор через 5 сек...")
            time.sleep(5)

if __name__ == "__main__":
    create_stub()
    set_stub_active()
    if is_enabled:
        last_success_ts = time.monotonic()
        download_image()

    threading.Thread(target=image_worker, daemon=True).start()
    start_mqtt()
