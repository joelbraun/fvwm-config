"""CoW 0.4 accepts only a family at fixed 12px. Use its fill-image cells."""
import cairo


def build(source, directory, large):
    width, height, font, top = (150, 38, 17, 32) if large else (120, 30, 14, 26)
    spec = source.read_text().replace("cell 120 30", f"cell {width} {height}")
    for i, title in enumerate(("Desktop", "Selected", "Find", "System", "Help")):
        image = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        ctx = cairo.Context(image)
        ctx.select_font_face("Nimbus Sans", cairo.FONT_SLANT_ITALIC, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(font)
        x, y, w, h, *_ = ctx.text_extents(title)
        ctx.move_to(round((width-w)/2-x), round((height-h)/2-y))
        ctx.show_text(title)
        path = directory / (title + ".png")
        image.write_to_png(str(path))
        spec = spec.replace(f'-x 124 -y {26+i*30}"',
                            f'-x {width+4} -y {top+i*height}" image "{path}" image_position fill icon_only true')
    (directory / "toolchest").write_text(spec)
