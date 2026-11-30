"""使用 Pillow 替代 ManimGL 渲染直播封面。"""

from functools import lru_cache
import logging
import math
import os
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

CANVAS_WIDTH = 1920
CANVAS_HEIGHT = 1080
FRAME_HEIGHT = 8.0
PX_PER_UNIT = CANVAS_HEIGHT / FRAME_HEIGHT  # 135.0

# 对应原 Safe(y=-2.5).rec (aspect_ratio=4/3) 的像素坐标
SAFE_WIDTH = CANVAS_HEIGHT * (4.0 / 3.0)  # 1440.0
SAFE_HEIGHT = (FRAME_HEIGHT / 2.0 - (-2.5)) * PX_PER_UNIT  # 877.5
SAFE_LEFT = (CANVAS_WIDTH - SAFE_WIDTH) / 2.0  # 240.0
SAFE_RIGHT = SAFE_LEFT + SAFE_WIDTH  # 1680.0
SAFE_TOP = 0.0
SAFE_BOTTOM = SAFE_HEIGHT  # 877.5
SAFE_CENTER_X = CANVAS_WIDTH / 2.0  # 960.0
SAFE_CENTER_Y = SAFE_HEIGHT / 2.0  # 438.75

MAX_CONTENT_WIDTH = SAFE_WIDTH - PX_PER_UNIT  # 1305.0
MAX_CONTENT_HEIGHT = SAFE_HEIGHT - PX_PER_UNIT  # 742.5

BASE_FONT_SIZE = 100
LINE_BUFF_RATIO = 0.45
STROKE_WIDTH = 5

TEMPLATE_NAME_HEIGHT = 250.0
TEMPLATE_TIME_HEIGHT = 190.0
TEMPLATE_REPLAY_HEIGHT = 135.0
TEMPLATE_LINE_GAP = 65.0

YEAR_FONT_SIZE = 200
YEAR_UNDERLINE_BUFF = 14.0
YEAR_UNDERLINE_WIDTH = 7
YEAR_NEXT_TO_BUFF = 34.0

_PRIMARY_FONT_FAMILY = "WenYue XinQingNianTi (Authorization Required)"
_YEAR_FONT_FAMILY = "Freestyle Script"


def _edge_value(edge):
    try:
        edge = int(edge)
    except (TypeError, ValueError) as exc:
        raise ValueError("cover.edge 必须是 -1、0 或 1") from exc
    if edge not in (-1, 0, 1):
        raise ValueError("cover.edge 必须是 -1、0 或 1")
    return edge


def _parse_color(color):
    rgb = ImageColor.getrgb(str(color))
    if len(rgb) == 4:
        return rgb
    return (*rgb[:3], 255)


def _candidate_font_dirs():
    dirs = []
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        dirs.append(Path(local_app_data) / "Microsoft" / "Windows" / "Fonts")
    dirs.append(Path.home() / "AppData" / "Local" / "Microsoft" / "Windows" / "Fonts")
    windir = os.environ.get("WINDIR", r"C:\Windows")
    dirs.append(Path(windir) / "Fonts")
    return dirs


def _find_font_by_matplotlib(family_names):
    try:
        from matplotlib import font_manager

        targets = {name.lower() for name in family_names}
        for entry in font_manager.fontManager.ttflist:
            if entry.name.lower() in targets and Path(entry.fname).is_file():
                return entry.fname
    except Exception as exc:
        logger.debug("通过 matplotlib 查找字体失败: %s", exc)
    return None


@lru_cache(maxsize=4)
def _resolve_font_path(kind):
    if kind == "year":
        filenames = ("FREESCPT.TTF", "freescpt.ttf")
        families = (_YEAR_FONT_FAMILY,)
        fallbacks = ()
    else:
        filenames = ("WenYue-XinQingNianTi-W8-J-2.otf",)
        families = (_PRIMARY_FONT_FAMILY, "WenYue XinQingNianTi")
        fallbacks = ("msyhbd.ttc", "simhei.ttf", "msyh.ttc")

    font_dirs = _candidate_font_dirs()
    for directory in font_dirs:
        for name in filenames:
            candidate = directory / name
            if candidate.is_file():
                return str(candidate)

    matched = _find_font_by_matplotlib(families)
    if matched:
        return matched

    if kind == "year":
        logger.warning("未找到年份字体 Freestyle Script，回退到主字体")
        return _resolve_font_path("primary")

    for directory in font_dirs:
        for name in fallbacks:
            candidate = directory / name
            if candidate.is_file():
                logger.warning("未找到主字体 WenYue XinQingNianTi，回退到 %s", candidate)
                return str(candidate)

    logger.warning("未找到任何本地 TrueType 字体，回退到 Pillow 默认字体")
    return None


def _apply_font_weight(font, font_weight):
    if font_weight is None:
        return font
    try:
        axes = font.get_variation_axes()
    except Exception:
        axes = None
    if not axes:
        return font
    values = []
    for idx, axis in enumerate(axes):
        name = axis.get("name", "")
        if isinstance(name, bytes):
            name = name.decode("utf-8", errors="ignore")
        if name.lower() == "weight" or idx == 0:
            lo = axis.get("minimum", font_weight)
            hi = axis.get("maximum", font_weight)
            values.append(max(lo, min(hi, float(font_weight))))
        else:
            values.append(axis.get("default", 0))
    try:
        font.set_variation_by_axes(values)
    except Exception as exc:
        logger.debug("设置可变字重失败: %s", exc)
    return font


@lru_cache(maxsize=32)
def _resolve_custom_font(font_spec):
    spec = str(font_spec or "").strip()
    if not spec:
        return None

    direct = Path(spec)
    if direct.is_file():
        return str(direct)

    for directory in _candidate_font_dirs():
        candidate = directory / spec
        if candidate.is_file():
            return str(candidate)

    matched = _find_font_by_matplotlib((spec,))
    if matched:
        return matched

    logger.warning("未找到指定的封面字体 %r，回退到默认字体", spec)
    return None


def _load_font(kind, size, font_path=None, font_weight=None):
    size = max(1, int(round(size)))
    path = _resolve_custom_font(font_path) if font_path else None
    if not path:
        path = _resolve_font_path(kind)
    if path:
        font = ImageFont.truetype(path, size=size)
        if kind == "primary":
            font = _apply_font_weight(font, font_weight)
        return font
    return ImageFont.load_default(size=size)


def _measure_text(text, font):
    if not text:
        return (0, 0, 0, 0), 0.0, 0.0
    bbox = font.getbbox(text)
    width = float(max(0, bbox[2] - bbox[0]))
    height = float(max(0, bbox[3] - bbox[1]))
    return bbox, width, height


def _aligned_left_x(width, edge, left_bound, center_x, right_bound):
    if edge == -1:
        return left_bound
    if edge == 1:
        return right_bound - width
    return center_x - width / 2.0


def _create_canvas(image_path, frame_opacity, transparent=False):
    base_color = (0, 0, 0, 0) if transparent else (0, 0, 0, 255)
    canvas = Image.new("RGBA", (CANVAS_WIDTH, CANVAS_HEIGHT), base_color)
    if not image_path:
        return canvas

    opacity = float(frame_opacity)
    if opacity <= 0:
        return canvas

    with Image.open(image_path) as src:
        rgba = src.convert("RGBA")
        target_w = max(1, round(rgba.width * (CANVAS_HEIGHT / rgba.height)))
        resized = rgba.resize((target_w, CANVAS_HEIGHT), Image.Resampling.LANCZOS)

    if opacity < 1.0:
        r, g, b, a = resized.split()
        a = a.point(lambda p: int(round(p * opacity)))
        resized = Image.merge("RGBA", (r, g, b, a))

    layer = Image.new("RGBA", (CANVAS_WIDTH, CANVAS_HEIGHT), (0, 0, 0, 0))
    paste_x = (CANVAS_WIDTH - resized.width) // 2
    layer.paste(resized, (paste_x, 0))
    return Image.alpha_composite(canvas, layer)


def _measure_stacked_lines(items, edge, font_path=None, font_weight=None):
    """按相对字号在基准字号下测量多行，再在最终字号下重新精确排版。"""
    base_items = []
    unit_ref_h = 0.0
    for text, color, rel_scale in items:
        font = _load_font("primary", BASE_FONT_SIZE * rel_scale, font_path=font_path, font_weight=font_weight)
        _, w, h = _measure_text(text, font)
        base_items.append((text, color, rel_scale, w, h))
        if rel_scale == 1.0 and h > 0:
            unit_ref_h = h

    if unit_ref_h <= 0:
        _, _, unit_ref_h = _measure_text(
            "直播回放",
            _load_font("primary", BASE_FONT_SIZE, font_path=font_path, font_weight=font_weight),
        )
        if unit_ref_h <= 0:
            unit_ref_h = float(BASE_FONT_SIZE)

    base_buff = LINE_BUFF_RATIO * unit_ref_h
    group_w = max((w for _, _, _, w, _ in base_items), default=0.0)
    non_empty_heights = [h for _, _, _, _, h in base_items if h > 0]
    if non_empty_heights:
        group_h = sum(non_empty_heights) + base_buff * max(0, len(non_empty_heights) - 1)
    else:
        group_h = 0.0

    if group_w <= 0 or group_h <= 0:
        return [], 0.0, 0.0

    fit_scale = min(MAX_CONTENT_WIDTH / group_w, MAX_CONTENT_HEIGHT / group_h)
    final_buff = base_buff * fit_scale

    # 使用最终字号重新构建字体并获取 tight bbox，确保绘制锐利且尺寸准确
    placed = []
    cur_y = 0.0
    max_w = 0.0
    for text, color, rel_scale, _, _ in base_items:
        font = _load_font(
            "primary",
            BASE_FONT_SIZE * rel_scale * fit_scale,
            font_path=font_path,
            font_weight=font_weight,
        )
        bbox, w, h = _measure_text(text, font)
        placed.append({
            "text": text,
            "color": _parse_color(color),
            "font": font,
            "bbox": bbox,
            "w": w,
            "h": h,
            "x": 0.0,
            "y": cur_y,
        })
        if w > max_w:
            max_w = w
        if h > 0:
            cur_y += h + final_buff

    total_h = max(0.0, cur_y - final_buff) if non_empty_heights else 0.0
    for item in placed:
        item["x"] = _aligned_left_x(item["w"], edge, 0.0, max_w / 2.0, max_w)
    return placed, max_w, total_h


def _draw_text_item(draw, item):
    if not item["text"]:
        return
    bbox = item["bbox"]
    draw.text(
        (item["x"] - bbox[0], item["y"] - bbox[1]),
        item["text"],
        font=item["font"],
        fill=item["color"],
        stroke_width=STROKE_WIDTH,
        stroke_fill=(0, 0, 0, 255),
    )


def _draw_tapered_underline(canvas, x, center_y, width, max_thickness, color):
    """绘制中间粗、两端渐细淡出的平滑渐变下划线。"""
    w = max(1, int(round(width)))
    pad_y = 2
    h = max(3, int(math.ceil(max_thickness)) + pad_y * 2)
    cy = h / 2.0
    r, g, b, base_a = color

    col_profiles = []
    for col in range(w):
        t = (col + 0.5) / w
        profile = math.sin(math.pi * t)
        half_h = (max_thickness / 2.0) * (profile ** 0.85)
        tip_alpha = min(1.0, (profile ** 0.45) * 1.15)
        col_profiles.append((half_h, tip_alpha))

    pixels = []
    for row in range(h):
        dist = abs((row + 0.5) - cy)
        for half_h, tip_alpha in col_profiles:
            cov = max(0.0, min(1.0, half_h + 0.5 - dist))
            a = int(round(base_a * cov * tip_alpha))
            pixels.append((r, g, b, a))

    patch = Image.new("RGBA", (w, h))
    patch.putdata(pixels)
    dest_x = int(round(x))
    dest_y = int(round(center_y - cy))
    canvas.alpha_composite(patch, dest=(dest_x, dest_y))


def _fit_single_line(
    text,
    color,
    target_h,
    max_w=MAX_CONTENT_WIDTH,
    font_path=None,
    font_weight=None,
):
    """按固定目标高度排版单行文字，仅在超过 max_w 时独立等比缩窄。"""
    rgba = _parse_color(color)
    if not text:
        return {
            "text": "",
            "color": rgba,
            "font": None,
            "bbox": (0, 0, 0, 0),
            "w": 0.0,
            "h": 0.0,
            "x": 0.0,
            "y": 0.0,
        }

    base_font = _load_font(
        "primary", BASE_FONT_SIZE, font_path=font_path, font_weight=font_weight
    )
    _, w0, h0 = _measure_text(text, base_font)
    if w0 <= 0 or h0 <= 0:
        return {
            "text": "",
            "color": rgba,
            "font": None,
            "bbox": (0, 0, 0, 0),
            "w": 0.0,
            "h": 0.0,
            "x": 0.0,
            "y": 0.0,
        }

    scale = target_h / h0
    if max_w > 0 and w0 * scale > max_w:
        scale = max_w / w0

    final_font = _load_font(
        "primary",
        BASE_FONT_SIZE * scale,
        font_path=font_path,
        font_weight=font_weight,
    )
    bbox, w, h = _measure_text(text, final_font)
    return {
        "text": text,
        "color": rgba,
        "font": final_font,
        "bbox": bbox,
        "w": w,
        "h": h,
        "x": 0.0,
        "y": 0.0,
    }


def _save_image(image, output_dir, output_filename):
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / (output_filename or "cover.png")
    image.save(target, format="PNG")
    return str(target)


def render_template_cover(
    name,
    time,
    color,
    year,
    output_dir,
    image_path=None,
    frame_opacity=0.2,
    output_filename=None,
    edge=0,
    font_path=None,
    font_weight=None,
    year_font_path=None,
):
    """使用 Pillow 渲染主播名 + 日期 + 年份模板封面（固定基准字号 + 单行限宽）。"""
    edge = _edge_value(edge)
    canvas = _create_canvas(image_path, frame_opacity, transparent=False)

    year_str = str(year)
    year_font = _load_font("year", YEAR_FONT_SIZE, font_path=year_font_path)
    year_bbox, year_w, year_h = _measure_text(year_str, year_font)
    year_rgba = _parse_color(color)

    time_max_w = MAX_CONTENT_WIDTH - (year_w + YEAR_NEXT_TO_BUFF if year_w > 0 and year_h > 0 else 0.0)
    name_item = _fit_single_line(
        str(name), color, TEMPLATE_NAME_HEIGHT,
        max_w=MAX_CONTENT_WIDTH, font_path=font_path, font_weight=font_weight,
    )
    time_item = _fit_single_line(
        str(time), "#FFFFFF", TEMPLATE_TIME_HEIGHT,
        max_w=max(200.0, time_max_w), font_path=font_path, font_weight=font_weight,
    )
    replay_item = _fit_single_line(
        "直播回放", "#FFFFFF", TEMPLATE_REPLAY_HEIGHT,
        max_w=MAX_CONTENT_WIDTH, font_path=font_path, font_weight=font_weight,
    )

    placed = [name_item, time_item, replay_item]
    non_empty = [it for it in placed if it["w"] > 0 and it["h"] > 0]
    if not non_empty:
        raise ValueError("封面文字不能为空")

    group_w = max(it["w"] for it in placed)
    total_h = sum(it["h"] for it in non_empty) + TEMPLATE_LINE_GAP * (len(non_empty) - 1)
    cur_y = SAFE_CENTER_Y - total_h / 2.0
    for item in placed:
        item["x"] = _aligned_left_x(item["w"], edge, 0.0, group_w / 2.0, group_w)
        if item["h"] > 0:
            item["y"] = cur_y
            cur_y += item["h"] + TEMPLATE_LINE_GAP
        else:
            item["y"] = cur_y

    if year_w > 0 and year_h > 0:
        anchor_item = time_item if time_item["h"] > 0 else non_empty[0]
        anchor_right = anchor_item["x"] + anchor_item["w"]
        anchor_bottom = anchor_item["y"] + anchor_item["h"]
        year_group_h = year_h + YEAR_UNDERLINE_BUFF + YEAR_UNDERLINE_WIDTH
        year_x = anchor_right + YEAR_NEXT_TO_BUFF
        year_y = anchor_bottom - year_group_h
        underline_y = year_y + year_h + YEAR_UNDERLINE_BUFF + YEAR_UNDERLINE_WIDTH / 2.0
    else:
        year_x = time_item["x"]
        year_y = time_item["y"]
        underline_y = year_y

    # 整体 overlay 对齐到 safe_rec
    all_boxes = [
        (it["x"], it["y"], it["x"] + it["w"], it["y"] + it["h"])
        for it in (name_item, time_item, replay_item)
        if it["w"] > 0 or it["h"] > 0
    ]
    if year_w > 0 and year_h > 0:
        all_boxes.append((year_x, year_y, year_x + year_w, year_y + year_h + YEAR_UNDERLINE_BUFF + YEAR_UNDERLINE_WIDTH))

    overlay_left = min(b[0] for b in all_boxes)
    overlay_right = max(b[2] for b in all_boxes)
    overlay_w = overlay_right - overlay_left
    target_left = _aligned_left_x(overlay_w, edge, SAFE_LEFT, SAFE_CENTER_X, SAFE_RIGHT)
    shift_x = target_left - overlay_left

    for item in placed:
        item["x"] += shift_x
    year_x += shift_x

    draw = ImageDraw.Draw(canvas)
    # 先画 year_group，再画主文字组（与 self.add(year_group, group) 一致）
    if year_w > 0 and year_h > 0:
        _draw_text_item(draw, {
            "text": year_str,
            "color": year_rgba,
            "font": year_font,
            "bbox": year_bbox,
            "x": year_x,
            "y": year_y,
        })
        _draw_tapered_underline(
            canvas, year_x, underline_y, year_w, YEAR_UNDERLINE_WIDTH, year_rgba
        )
        draw = ImageDraw.Draw(canvas)

    for item in placed:
        _draw_text_item(draw, item)

    return _save_image(canvas, output_dir, output_filename)


def render_text_cover(
    texts,
    colors,
    output_dir,
    image_path=None,
    frame_opacity=0.2,
    output_filename=None,
    edge=0,
    transparent=False,
    font_path=None,
    font_weight=None,
):
    """纵向排列一组文字，并缩放到安全区域。"""
    edge = _edge_value(edge)
    if isinstance(texts, str):
        texts = [texts]
    if isinstance(colors, str):
        colors = [colors]
    texts = [str(t) for t in (texts or [])]
    if not texts:
        raise ValueError("cover.texts 至少需要一项文字")

    colors = list(colors or ["#FFFFFF"])
    if len(colors) == 1:
        colors *= len(texts)
    if len(colors) != len(texts):
        raise ValueError("cover.colors 必须只传一个颜色，或与 cover.texts 数量一致")

    canvas = _create_canvas(image_path, frame_opacity, transparent=bool(transparent))
    items = [(text, col, 1.0) for text, col in zip(texts, colors)]
    placed, group_w, group_h = _measure_stacked_lines(
        items, edge, font_path=font_path, font_weight=font_weight
    )
    if group_w <= 0 or group_h <= 0:
        raise ValueError("cover.texts 不能全为空")

    target_left = _aligned_left_x(group_w, edge, SAFE_LEFT, SAFE_CENTER_X, SAFE_RIGHT)
    target_top = SAFE_CENTER_Y - group_h / 2.0
    for item in placed:
        item["x"] += target_left
        item["y"] += target_top

    draw = ImageDraw.Draw(canvas)
    for item in placed:
        _draw_text_item(draw, item)

    return _save_image(canvas, output_dir, output_filename)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="用 Pillow 渲染封面（调试用）")
    parser.add_argument("name")
    parser.add_argument("output_dir")
    parser.add_argument("--time", default="")
    parser.add_argument("--color", default="#83C167")
    parser.add_argument("--year", default="2026")
    parser.add_argument("--edge", type=int, choices=(-1, 0, 1), default=0)
    args = parser.parse_args()
    out = render_template_cover(
        args.name, args.time, args.color, args.year, args.output_dir,
        edge=args.edge,
    )
    print(out)
