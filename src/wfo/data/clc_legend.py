"""CORINE Land Cover nomenclature: raster grid codes -> 3-digit CLC class codes.

The official CLC raster products (e.g. U2018_CLC2018_V2020_20u1.tif) store a
"grid code" 1..44 per pixel instead of the CLC code; 48 is NODATA. The
mapping below is the standard CLC legend shipped with the product
(CLC2018_CLC2018_V2018_20_QGIS.txt / clc_legend.csv): grid code k is the
k-th of the 44 level-3 classes in nomenclature order.
"""

GRID_CODE_TO_CLC = {
    1: 111, 2: 112, 3: 121, 4: 122, 5: 123, 6: 124, 7: 131, 8: 132, 9: 133, 10: 141, 11: 142,
    12: 211, 13: 212, 14: 213, 15: 221, 16: 222, 17: 223, 18: 231, 19: 241, 20: 242, 21: 243, 22: 244,
    23: 311, 24: 312, 25: 313, 26: 321, 27: 322, 28: 323, 29: 324, 30: 331, 31: 332, 32: 333, 33: 334, 34: 335,
    35: 411, 36: 412, 37: 421, 38: 422, 39: 423,
    40: 511, 41: 512, 42: 521, 43: 522, 44: 523,
}  # fmt: skip

# Grid codes that mean "no data" / "unclassified" in the CLC raster products.
GRID_CODE_NODATA = (48, 49, 50, 255)

CLC_CODES = frozenset(GRID_CODE_TO_CLC.values())

# Internal value for "no class" after decoding.
NODATA = 0
