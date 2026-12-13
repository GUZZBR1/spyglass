"""GT rasterization must match COCO (pycocotools), not Pillow.

Run: python3 -m pytest benchmarks/test_quality.py  (needs pycocotools)
"""

from quality import gt_mask, size_bucket


def test_small_polygon_exact_pixels():
    # 2x2 square: COCO rasterizes to 4 px; Pillow polygon fill gives 9.
    ann = {"segmentation": [[0, 0, 2, 0, 2, 2, 0, 2]]}
    mask = gt_mask(ann, 4, 4)
    assert mask.sum() == 4
    assert mask[:2, :2].all() and not mask[2:, :].any() and not mask[:, 2:].any()


def test_near_size_threshold():
    # 32x32 square = exactly 1024 px = 32^2, the small/medium boundary:
    # COCO area puts it in medium; Pillow would inflate it to 33x33.
    ann = {"segmentation": [[0, 0, 32, 0, 32, 32, 0, 32]]}
    mask = gt_mask(ann, 40, 40)
    assert mask.sum() == 32 ** 2
    assert size_bucket(int(mask.sum())) == "medium"
    # One pixel narrower is genuinely small.
    ann = {"segmentation": [[0, 0, 31, 0, 31, 32, 0, 32]]}
    mask = gt_mask(ann, 40, 40)
    assert mask.sum() == 31 * 32
    assert size_bucket(int(mask.sum())) == "small"


def test_multi_part_polygon_merges():
    ann = {"segmentation": [[0, 0, 2, 0, 2, 2, 0, 2],
                            [4, 4, 6, 4, 6, 6, 4, 6]]}
    assert gt_mask(ann, 8, 8).sum() == 8


def test_rle_annotation():
    from pycocotools import mask as mask_utils
    import numpy as np

    m = np.zeros((4, 4), dtype=np.uint8)
    m[:2, :2] = 1
    rle = mask_utils.encode(np.asfortranarray(m))
    rle["counts"] = rle["counts"].decode()
    assert gt_mask({"segmentation": rle}, 4, 4).sum() == 4
