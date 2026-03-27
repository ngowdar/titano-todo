"""
Titano Todo Display — PyPortal Titano (CircuitPython 9.x)
Black background, IBM Plex Mono, color-coded todos with touch toggle.
Header bar: clock + weather.
"""

import time
import json
import board
import displayio
import terminalio
import gc

from adafruit_display_text import label
import adafruit_touchscreen

# Try loading custom font; fall back to built-in
try:
    from adafruit_bitmap_font import bitmap_font
    FONT_SM = bitmap_font.load_font("/fonts/IBMPlexMono-14.bdf")
    FONT_LG = bitmap_font.load_font("/fonts/IBMPlexMono-18.bdf")
    FONT_LOADED = True
except Exception:
    FONT_SM = terminalio.FONT
    FONT_LG = terminalio.FONT
    FONT_LOADED = False

# ── Network Setup ────────────────────────────────────────────────

from adafruit_esp32spi import adafruit_esp32spi
import adafruit_connection_manager
import adafruit_requests
import busio
import digitalio

try:
    from secrets import secrets
except ImportError:
    raise RuntimeError("Missing secrets.py! Copy secrets.py.example → secrets.py")

# PyPortal Titano ESP32 SPI pins
esp32_cs = digitalio.DigitalInOut(board.ESP_CS)
esp32_ready = digitalio.DigitalInOut(board.ESP_BUSY)
esp32_reset = digitalio.DigitalInOut(board.ESP_RESET)

spi = busio.SPI(board.SCK, board.MOSI, board.MISO)
esp = adafruit_esp32spi.ESP_SPIcontrol(spi, esp32_cs, esp32_ready, esp32_reset)

pool = adafruit_connection_manager.get_radio_socketpool(esp)
ssl_context = adafruit_connection_manager.get_radio_ssl_context(esp)
requests = adafruit_requests.Session(pool, ssl_context)


def connect_wifi():
    """Connect to WiFi, retry on failure."""
    if esp.is_connected:
        return
    print("Connecting to WiFi...")
    for attempt in range(5):
        try:
            esp.connect_AP(secrets["ssid"], secrets["password"])
            print(f"Connected! IP: {esp.pretty_ip(esp.ip_address)}")
            return
        except Exception as e:
            print(f"WiFi attempt {attempt+1} failed: {e}")
            time.sleep(2)
    print("WiFi connection failed after 5 attempts")


# ── Display Setup ────────────────────────────────────────────────

display = board.DISPLAY
display.rotation = 0  # Landscape: 480x320

# Touchscreen calibration for Titano (landscape)
ts = adafruit_touchscreen.Touchscreen(
    board.TOUCH_XL, board.TOUCH_XR,
    board.TOUCH_YD, board.TOUCH_YU,
    calibration=((5200, 59000), (5800, 57000)),
    size=(480, 320),
)

# Color palette
COLORS = {
    "green":   0x00FF88,
    "cyan":    0x00DDFF,
    "orange":  0xFF8800,
    "yellow":  0xFFDD00,
    "magenta": 0xFF44CC,
    "red":     0xFF3333,
    "white":   0xEEEEEE,
    "blue":    0x4488FF,
}
DONE_COLOR = 0x555555
HEADER_BG = 0x111111
HEADER_FG = 0x00DDFF
BLACK = 0x000000

# Layout constants
HEADER_H = 36
TODO_START_Y = HEADER_H + 8
LINE_H = 28 if FONT_LOADED else 20
MAX_VISIBLE = (320 - TODO_START_Y) // LINE_H
LEFT_MARGIN = 12

# ── State ────────────────────────────────────────────────────────

todos = []
weather = None
last_fetch = 0
POLL_INTERVAL = 30  # seconds
last_touch = 0
TOUCH_DEBOUNCE = 0.4  # seconds


def fetch_display():
    """Fetch display data from server."""
    global todos, weather, last_fetch
    try:
        url = f"{secrets['server_url']}/api/display?key={secrets['api_key']}"
        resp = requests.get(url, timeout=10)
        data = resp.json()
        resp.close()
        todos = data.get("todos", [])
        weather = data.get("header", {}).get("weather")
        last_fetch = time.monotonic()
        gc.collect()
    except Exception as e:
        print(f"Fetch error: {e}")


def toggle_todo(todo_id):
    """Send toggle request to server."""
    try:
        url = f"{secrets['server_url']}/api/todos/{todo_id}/toggle?key={secrets['api_key']}"
        resp = requests.post(url, timeout=5)
        resp.close()
        return True
    except Exception as e:
        print(f"Toggle error: {e}")
        return False


def get_clock():
    """Get current time string from ESP32 RTC + timezone offset."""
    try:
        t = esp.get_time()
        # t is a tuple: (year, month, day, hour, minute, second, weekday, yearday)
        hour = (t[3] + secrets.get("timezone_offset", -5)) % 24
        minute = t[4]
        ampm = "AM" if hour < 12 else "PM"
        display_hour = hour % 12
        if display_hour == 0:
            display_hour = 12
        return f"{display_hour}:{minute:02d} {ampm}"
    except Exception:
        return "??:??"


# ── Rendering ────────────────────────────────────────────────────

def build_display():
    """Build and show the full display."""
    group = displayio.Group()

    # Background
    bg_bitmap = displayio.Bitmap(480, 320, 1)
    bg_palette = displayio.Palette(1)
    bg_palette[0] = BLACK
    group.append(displayio.TileGrid(bg_bitmap, pixel_shader=bg_palette))

    # Header background
    hdr_bitmap = displayio.Bitmap(480, HEADER_H, 1)
    hdr_palette = displayio.Palette(1)
    hdr_palette[0] = HEADER_BG
    group.append(displayio.TileGrid(hdr_bitmap, pixel_shader=hdr_palette, x=0, y=0))

    # Clock (left)
    clock_str = get_clock()
    clock_label = label.Label(
        FONT_LG, text=clock_str, color=HEADER_FG,
        x=LEFT_MARGIN, y=HEADER_H // 2
    )
    group.append(clock_label)

    # Weather (right)
    if weather:
        weather_str = f"{weather['temp_f']}F {weather['icon']}"
        weather_label = label.Label(
            FONT_SM, text=weather_str, color=0xFFDD00,
            x=300, y=HEADER_H // 2
        )
        group.append(weather_label)

    # Separator line
    sep_bitmap = displayio.Bitmap(480, 2, 1)
    sep_palette = displayio.Palette(1)
    sep_palette[0] = 0x333333
    group.append(displayio.TileGrid(sep_bitmap, pixel_shader=sep_palette, x=0, y=HEADER_H))

    # Todos
    visible = todos[:MAX_VISIBLE]
    for i, todo in enumerate(visible):
        y = TODO_START_Y + (i * LINE_H) + LINE_H // 2

        if todo["done"]:
            check = "[x] "
            color = DONE_COLOR
            text = strikethrough(todo["text"])
        else:
            check = "[ ] "
            color = COLORS.get(todo.get("color", "green"), COLORS["green"])
            text = todo["text"]

        # Truncate long text
        max_chars = 34 if FONT_LOADED else 42
        display_text = check + text
        if len(display_text) > max_chars:
            display_text = display_text[:max_chars - 1] + "~"

        todo_label = label.Label(
            FONT_SM, text=display_text, color=color,
            x=LEFT_MARGIN, y=y
        )
        group.append(todo_label)

    # "No todos" message
    if not todos:
        empty_label = label.Label(
            FONT_LG, text="All clear!", color=0x00FF88,
            x=160, y=160
        )
        group.append(empty_label)

    display.root_group = group
    gc.collect()


def strikethrough(text):
    """Simulate strikethrough with dashes for done items."""
    # CircuitPython fonts don't support strikethrough, so we dim + lowercase
    return text.lower()


def handle_touch():
    """Check for touch and toggle the tapped todo."""
    global last_touch
    point = ts.touch_point
    if point is None:
        return

    now = time.monotonic()
    if now - last_touch < TOUCH_DEBOUNCE:
        return
    last_touch = now

    x, y = point[0], point[1]

    # Only handle touches in the todo area
    if y < TODO_START_Y:
        return

    # Figure out which todo was tapped
    idx = (y - TODO_START_Y) // LINE_H
    if 0 <= idx < len(todos) and idx < MAX_VISIBLE:
        todo = todos[idx]
        print(f"Touch: toggling #{todo['id']} '{todo['text']}'")
        if toggle_todo(todo["id"]):
            # Optimistic update
            todo["done"] = not todo["done"]
            build_display()


# ── Main Loop ────────────────────────────────────────────────────

def main():
    connect_wifi()

    # Initial sync of time
    try:
        esp.get_time()
    except Exception:
        pass

    # Initial fetch
    fetch_display()
    build_display()

    while True:
        # Poll server
        now = time.monotonic()
        if now - last_fetch >= POLL_INTERVAL:
            fetch_display()
            build_display()

        # Handle touch
        handle_touch()

        time.sleep(0.05)  # 50ms loop


main()
