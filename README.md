# Titano Todo Display

Real-time to-do checklist on a PyPortal Titano, backed by a simple API on the VPS.

## Architecture

```
┌─────────────┐       poll every 30s       ┌──────────────┐
│   PyPortal   │ ◄──── GET /api/display ──── │  Flask API   │
│   Titano     │ ────► POST toggle ────────► │  (VPS)       │
│  (home WiFi) │                             │  port 7844   │
└─────────────┘                             └──────────────┘
                                                  ▲
                                            Lem edits todos
                                            via manage.py
                                            or API calls
```

## Server Setup (VPS)

```bash
cd titano-todo/server
pip install -r requirements.txt

# Set your API key (or leave default for testing)
export TITANO_API_KEY="your-secret-key"

# Run
python app.py
# Listens on 0.0.0.0:7844
```

### Managing Todos

```bash
python manage.py ls                          # list all
python manage.py add "Pack kitchen boxes"    # add (default: green)
python manage.py add "Cancel internet" -c orange
python manage.py done 3                      # toggle done
python manage.py rm 5                        # remove
python manage.py clear-done                  # remove completed
```

Available colors: `green`, `cyan`, `orange`, `yellow`, `magenta`, `red`, `white`, `blue`

## Titano Setup

### 1. CircuitPython Libraries

Copy these from the [Adafruit CircuitPython Bundle](https://circuitpython.org/libraries) to `/lib/` on CIRCUITPY:

- `adafruit_esp32spi/` (folder)
- `adafruit_connection_manager.mpy`
- `adafruit_requests.mpy`
- `adafruit_display_text/` (folder)
- `adafruit_touchscreen.mpy`
- `adafruit_bitmap_font/` (folder) — only if using custom font

### 2. Font (Optional but Recommended)

For IBM Plex Mono, convert TTF → BDF:

```bash
# Install converter
pip install fonttools adafruit-circuitpython-bitmap-font

# Or use otf2bdf (apt install otf2bdf)
otf2bdf -r 72 -p 14 IBMPlexMono-Medium.ttf -o IBMPlexMono-14.bdf
otf2bdf -r 72 -p 18 IBMPlexMono-Bold.ttf -o IBMPlexMono-18.bdf
```

Place `.bdf` files in `/fonts/` on CIRCUITPY. Falls back to built-in font if missing.

### 3. Configure

Copy `secrets.py.example` → `secrets.py` on CIRCUITPY, fill in WiFi + server details.

### 4. Deploy

Copy `code.py` to CIRCUITPY root. It auto-runs on boot.

## Touch Controls

Tap any todo item to toggle its done/undone state.
