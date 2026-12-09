"""build-ttf.py: convert the bundled CFF .otf house faces to TrueType outlines for embedding in .drawio files.

drawio exports PDF through Chromium, which writes CFF-outline fonts as Type 3 (rejected by some paper checkers) and
TrueType-outline fonts as CID TrueType. The conversion keeps every table but the outlines (names, metrics, cmap,
kerning): cubic curves become quadratic within 1 font unit (1/1000 em), contours reversed to TrueType winding.

usage: uv run --no-project --with fonttools python build-ttf.py ../texgyrecursor-regular.otf ... (writes <stem>.ttf here)
"""
import sys
from pathlib import Path
from fontTools.ttLib import TTFont, newTable
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen


def convert(src, dst):
    f = TTFont(src)
    gs, order = f.getGlyphSet(), f.getGlyphOrder()
    glyf = newTable("glyf")
    glyf.glyphOrder, glyf.glyphs = order, {}
    for g in order:
        pen = TTGlyphPen(None)
        gs[g].draw(Cu2QuPen(pen, max_err=1.0, reverse_direction=True))
        glyf[g] = pen.glyph()
    f["glyf"], f["loca"] = glyf, newTable("loca")
    hmtx = f["hmtx"]
    for g in order:     # TrueType renderers place a glyph by its lsb, which must equal the outline's xMin
        gl = glyf[g]
        gl.recalcBounds(glyf)
        hmtx[g] = (hmtx[g][0], gl.xMin if gl.numberOfContours else 0)
    m = f["maxp"] = newTable("maxp")
    m.tableVersion = 0x00010000
    for k in ("maxPoints", "maxContours", "maxCompositePoints", "maxCompositeContours", "maxTwilightPoints", "maxStorage",
              "maxFunctionDefs", "maxInstructionDefs", "maxStackElements", "maxSizeOfInstructions", "maxComponentElements",
              "maxComponentDepth"):
        setattr(m, k, 0)
    m.maxZones = 1
    f["head"].glyphDataFormat = 0
    del f["CFF "]
    for t in ("VORG",):
        if t in f:
            del f[t]
    post = f["post"]
    post.formatType, post.extraNames, post.mapping, post.glyphOrder = 2.0, [], {}, order
    f.sfntVersion = "\x00\x01\x00\x00"
    f.save(dst)


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    for src in sys.argv[1:]:
        dst = here / (Path(src).stem + ".ttf")
        convert(src, dst)
        print("wrote", dst.name)
