"""Convert a local portrait photo into Catppuccin-tinted dark and light ASCII art."""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from collections import deque
from dataclasses import dataclass
from pathlib import Path

# Ramps ordered from subtle/sparse to dense/heavy.
DARK_RAMP = " .:-=+*#%@"
LIGHT_RAMP = " .:-=+*#%@"


@dataclass(frozen=True)
class PortraitSpan:
    """A contiguous run of ASCII characters sharing a Catppuccin CSS class."""

    text: str
    css_class: str


@dataclass(frozen=True)
class PortraitRow:
    """One horizontal line of coalesced ASCII portrait spans."""

    spans: list[PortraitSpan]

    @property
    def plain_text(self) -> str:
        return "".join(span.text for span in self.spans)


@dataclass(frozen=True)
class PortraitArt:
    """Dual-mode Catppuccin ASCII portrait representation."""

    cols: int
    dark_rows: list[PortraitRow]
    light_rows: list[PortraitRow]


def coalesce_spans(cells: list[tuple[str, str]]) -> list[PortraitSpan]:
    """Merge adjacent (char, css_class) cells with matching style into spans."""
    if not cells:
        return []
    spans: list[PortraitSpan] = []
    cur_chars: list[str] = []
    cur_class = "" if cells[0][1] == "bg" else cells[0][1]

    for ch, raw_cls in cells:
        cls = "" if raw_cls == "bg" else raw_cls
        if cls == cur_class:
            cur_chars.append(ch)
            continue
        spans.append(PortraitSpan(text="".join(cur_chars), css_class=cur_class))
        cur_chars = [ch]
        cur_class = cls

    if cur_chars:
        spans.append(PortraitSpan(text="".join(cur_chars), css_class=cur_class))
    return spans


def _luma(r: int, g: int, b: int) -> float:
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0


def _color_dist(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    dr = a[0] - b[0]
    dg = a[1] - b[1]
    db = a[2] - b[2]
    return math.sqrt(dr * dr + dg * dg + db * db)


def _compute_background_mask(
    pixels: list[list[tuple[int, int, int]]],
    width: int,
    height: int,
) -> list[list[bool]]:
    """Flood-fill studio wall pixels from borders while shielding warm skin tones."""
    border_samples = [
        pixels[0][0],
        pixels[0][width - 1],
        pixels[0][width // 2],
        pixels[min(height - 1, height // 4)][0],
        pixels[min(height - 1, height // 4)][width - 1],
    ]
    wall_ref = (
        sum(p[0] for p in border_samples) // len(border_samples),
        sum(p[1] for p in border_samples) // len(border_samples),
        sum(p[2] for p in border_samples) // len(border_samples),
    )

    is_bg = [[False] * width for _ in range(height)]
    if _luma(*wall_ref) < 0.55:
        return is_bg

    wall_rg = wall_ref[0] - wall_ref[1]
    queue: deque[tuple[int, int]] = deque()
    seeds = (
        [(x, 0) for x in range(width)]
        + [(0, y) for y in range(height)]
        + [(width - 1, y) for y in range(height)]
    )

    def _is_wall_like(px: tuple[int, int, int]) -> bool:
        # Studio walls stay neutral-cream (low R-G); illuminated skin shifts distinctly redder.
        if (px[0] - px[1]) - wall_rg > 8:
            return False
        return _color_dist(px, wall_ref) <= 64.0 and _luma(*px) >= 0.48

    for sx, sy in seeds:
        if not is_bg[sy][sx] and _is_wall_like(pixels[sy][sx]):
            is_bg[sy][sx] = True
            queue.append((sx, sy))

    while queue:
        cx, cy = queue.popleft()
        cur_px = pixels[cy][cx]
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < width and 0 <= ny < height and not is_bg[ny][nx]:
                cand = pixels[ny][nx]
                if _is_wall_like(cand) and _color_dist(cand, cur_px) <= 26.0:
                    is_bg[ny][nx] = True
                    queue.append((nx, ny))

    # Strip 1px anti-aliased wall-bleed crust next to background on dark outlines.
    cleaned = [row[:] for row in is_bg]
    for y in range(height):
        for x in range(width):
            if is_bg[y][x]:
                continue
            r, g, b = pixels[y][x]
            if (r - g) - wall_rg > 12 or _luma(r, g, b) < 0.25:
                continue
            has_bg_neighbor = any(
                0 <= nx < width and 0 <= ny < height and is_bg[ny][nx]
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
            )
            if has_bg_neighbor and _color_dist((r, g, b), wall_ref) <= 85.0:
                cleaned[y][x] = True
    return cleaned


def _classify_tone(
    r: int,
    g: int,
    b: int,
    y_frac: float,
    norm_luma: float,
    edge_strength: float,
) -> str:
    """Assign a cohesive Catppuccin portrait tone class to a foreground pixel."""
    warmth = r - b
    skin_like = warmth >= 22 and (r - g) >= 16 and norm_luma >= 0.30 and y_frac <= 0.72
    if skin_like:
        return "p-skin"
    if edge_strength >= 0.38 and y_frac <= 0.72:
        return "p-accent"
    if y_frac < 0.48:
        return "p-hair"
    if warmth >= 18 and y_frac >= 0.65 and norm_luma >= 0.20:
        return "p-accent"
    return "p-suit"


def build_portrait_from_rgb(
    rgb_bytes: bytes,
    width: int,
    height: int,
    cols: int = 42,
    rows: int = 29,
) -> PortraitArt:
    """Convert raw 8-bit RGB bytes into Catppuccin dark/light ASCII portraits."""
    expected_len = width * height * 3
    if len(rgb_bytes) != expected_len:
        raise ValueError(f"Expected {expected_len} RGB bytes, got {len(rgb_bytes)}")

    src_pixels: list[list[tuple[int, int, int]]] = []
    for py in range(height):
        row_px: list[tuple[int, int, int]] = []
        base = py * width * 3
        for px in range(width):
            off = base + px * 3
            row_px.append((rgb_bytes[off], rgb_bytes[off + 1], rgb_bytes[off + 2]))
        src_pixels.append(row_px)

    # Mask background at full source resolution before cell pooling to prevent edge halos.
    src_bg = _compute_background_mask(src_pixels, width, height)

    cell_rgb: list[list[tuple[int, int, int]]] = []
    cell_bg = [[False] * cols for _ in range(rows)]
    for row_idx in range(rows):
        y0 = int(row_idx * height / rows)
        y1 = max(y0 + 1, int((row_idx + 1) * height / rows))
        row_colors: list[tuple[int, int, int]] = []
        for col_idx in range(cols):
            x0 = int(col_idx * width / cols)
            x1 = max(x0 + 1, int((col_idx + 1) * width / cols))
            r_sum = g_sum = b_sum = fg_count = total = 0
            for py in range(y0, y1):
                for px in range(x0, x1):
                    total += 1
                    if not src_bg[py][px]:
                        pr, pg, pb = src_pixels[py][px]
                        r_sum += pr
                        g_sum += pg
                        b_sum += pb
                        fg_count += 1
            if fg_count * 2 < total:
                cell_bg[row_idx][col_idx] = True
                row_colors.append((0, 0, 0))
            else:
                row_colors.append((r_sum // fg_count, g_sum // fg_count, b_sum // fg_count))
        cell_rgb.append(row_colors)

    fg_lumas = sorted(
        _luma(*cell_rgb[y][x])
        for y in range(rows)
        for x in range(cols)
        if not cell_bg[y][x]
    )
    if fg_lumas:
        lo = fg_lumas[max(0, int(len(fg_lumas) * 0.03))]
        hi = fg_lumas[min(len(fg_lumas) - 1, int(len(fg_lumas) * 0.97))]
    else:
        lo, hi = 0.0, 1.0
    span = max(hi - lo, 0.05)

    # Normalized luminance grid + local contrast / edge magnitude for facial feature clarity.
    norm_grid = [[0.0] * cols for _ in range(rows)]
    for y in range(rows):
        for x in range(cols):
            if not cell_bg[y][x]:
                norm_grid[y][x] = min(1.0, max(0.0, (_luma(*cell_rgb[y][x]) - lo) / span))

    dark_rows: list[PortraitRow] = []
    light_rows: list[PortraitRow] = []

    for y in range(rows):
        y_frac = y / max(rows - 1, 1)
        dark_cells: list[tuple[str, str]] = []
        light_cells: list[tuple[str, str]] = []
        for x in range(cols):
            if cell_bg[y][x]:
                dark_cells.append((" ", "bg"))
                light_cells.append((" ", "bg"))
                continue

            r, g, b = cell_rgb[y][x]
            norm = norm_grid[y][x]

            # Local contrast against foreground neighbors sharpens glasses, eyes, eyebrows, smile.
            nbrs = [
                norm_grid[ny][nx]
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                if 0 <= nx < cols and 0 <= ny < rows and not cell_bg[ny][nx]
            ]
            local_mean = sum(nbrs) / len(nbrs) if nbrs else norm
            local_diff = local_mean - norm
            edge_strength = min(1.0, abs(local_diff) * 3.0)
            tone_cls = _classify_tone(r, g, b, y_frac, norm, edge_strength)

            # Dark mode: emphasize inner facial creases (eyes/glasses/smile) while keeping hair/suit textured.
            dark_detail = max(0.0, min(1.0, norm - 0.72 * max(0.0, local_diff)))
            dark_val = 0.22 + 0.78 * (dark_detail ** 0.88)
            dark_idx = min(len(DARK_RAMP) - 1, max(1, int(round(dark_val * (len(DARK_RAMP) - 1)))))
            dark_cells.append((DARK_RAMP[dark_idx], tone_cls))

            # Light mode: invert luminance with sharpened facial edge contrast.
            light_detail = max(0.0, min(1.0, (1.0 - norm) + 0.65 * max(0.0, local_diff)))
            light_val = 0.16 + 0.84 * (light_detail ** 0.90)
            light_idx = min(len(LIGHT_RAMP) - 1, max(1, int(round(light_val * (len(LIGHT_RAMP) - 1)))))
            light_cells.append((LIGHT_RAMP[light_idx], tone_cls))

        dark_rows.append(PortraitRow(spans=coalesce_spans(dark_cells)))
        light_rows.append(PortraitRow(spans=coalesce_spans(light_cells)))

    return PortraitArt(cols=cols, dark_rows=dark_rows, light_rows=light_rows)


def generate_portrait_from_image(
    photo_path: Path,
    cols: int = 42,
    rows: int = 29,
) -> PortraitArt:
    """Decode and tightly crop a head-and-collar portrait via ImageMagick."""
    if not photo_path.exists():
        raise FileNotFoundError(f"Photo not found: {photo_path}")
    magick_bin = shutil.which("magick") or shutil.which("convert")
    if not magick_bin:
        raise RuntimeError("ImageMagick ('magick' or 'convert') is required to convert photos")

    id_res = subprocess.run(
        [magick_bin, "identify", "-format", "%w %h", str(photo_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    src_w, src_h = (int(part) for part in id_res.stdout.strip().split())

    # Tight head-and-shoulders framing centered slightly right of frame midpoint.
    crop_w = int(src_w * 0.60)
    crop_h = min(src_h - int(src_h * 0.17), int(crop_w / 0.70))
    crop_x = max(0, min(src_w - crop_w, int(src_w * 0.53) - crop_w // 2))
    crop_y = max(0, int(src_h * 0.17))

    sample_w = cols * 4
    sample_h = rows * 4
    ppm_res = subprocess.run(
        [
            magick_bin,
            str(photo_path),
            "-auto-orient",
            "-crop",
            f"{crop_w}x{crop_h}+{crop_x}+{crop_y}",
            "+repage",
            "-resize",
            f"{sample_w}x{sample_h}!",
            "-modulate",
            "100,115,100",
            "-depth",
            "8",
            "ppm:-",
        ],
        check=True,
        capture_output=True,
    )

    raw = ppm_res.stdout
    header_end = _find_ppm_p6_data_offset(raw)
    rgb = raw[header_end:]
    return build_portrait_from_rgb(rgb, width=sample_w, height=sample_h, cols=cols, rows=rows)


def _find_ppm_p6_data_offset(ppm: bytes) -> int:
    """Parse ASCII P6 header tokens (magic, width, height, maxval) safely."""
    tokens = 0
    idx = 0
    length = len(ppm)
    while idx < length and tokens < 4:
        byte = ppm[idx]
        if byte == 35:  # '#' comment line
            newline = ppm.find(b"\n", idx)
            idx = length if newline == -1 else newline + 1
        elif byte in (9, 10, 13, 32):
            idx += 1
        else:
            while idx < length and ppm[idx] not in (9, 10, 13, 32):
                idx += 1
            tokens += 1
            if tokens == 4:
                return idx + 1
    raise ValueError("Invalid PPM P6 header from ImageMagick")


def _rows_to_json(rows: list[PortraitRow]) -> list[list[list[str]]]:
    return [[[span.text, span.css_class] for span in row.spans] for row in rows]


def _rows_from_json(payload: list[list[list[str]]]) -> list[PortraitRow]:
    return [
        PortraitRow(spans=[PortraitSpan(text=t, css_class=c) for t, c in row])
        for row in payload
    ]


def save_portrait(portrait: PortraitArt, path: Path) -> None:
    """Persist generated dark/light ASCII spans as JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "cols": portrait.cols,
        "dark_rows": _rows_to_json(portrait.dark_rows),
        "light_rows": _rows_to_json(portrait.light_rows),
    }
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def load_portrait(path: Path) -> PortraitArt:
    """Load persisted ASCII portrait spans from JSON."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return PortraitArt(
        cols=int(data["cols"]),
        dark_rows=_rows_from_json(data["dark_rows"]),
        light_rows=_rows_from_json(data["light_rows"]),
    )
