"""
ORB Feature Matching & Visual Clustering Engine (T1.2).

Enforces Adobe Stock's "Max 3 Variations per Concept" rule automatically
across raw batch files using OpenCV ORB keypoints + BFMatcher + Lowe's ratio test.
Also measures batch concept diversity (number of distinct visual clusters).
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import cv2
import numpy as np
from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 250_000_000


def extract_orb_features(
    image_path: Path,
    max_dim: int = 512,
    nfeatures: int = 500,
) -> Tuple[int, Optional[np.ndarray]]:
    """Load an image as bounded grayscale and extract ORB keypoints and descriptors."""
    with Image.open(image_path) as raw_img:
        transposed = ImageOps.exif_transpose(raw_img)
        has_alpha = transposed.mode in ("RGBA", "LA") or (
            transposed.mode == "P" and "transparency" in transposed.info
        )
        if has_alpha:
            rgba = transposed.convert("RGBA")
            white_bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            img = Image.alpha_composite(white_bg, rgba).convert("L")
        else:
            img = transposed.convert("L")
        w, h = img.size
        longest = max(w, h)
        if longest > max_dim and longest > 0:
            scale = max_dim / float(longest)
            nw = max(32, int(round(w * scale)))
            nh = max(32, int(round(h * scale)))
            img = img.resize((nw, nh), Image.Resampling.BILINEAR)
        gray = np.array(img)

    orb = cv2.ORB_create(nfeatures=int(nfeatures))
    keypoints, descriptors = orb.detectAndCompute(gray, None)
    return len(keypoints or []), descriptors


def count_orb_good_matches(
    desc1: Optional[np.ndarray],
    desc2: Optional[np.ndarray],
    ratio_test: float = 0.75,
) -> int:
    """Count matching ORB descriptors passing Lowe's ratio test."""
    if desc1 is None or desc2 is None or len(desc1) < 2 or len(desc2) < 2:
        return 0
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
    knn = matcher.knnMatch(desc1, desc2, k=2)
    good = 0
    for pair in knn:
        if len(pair) == 2:
            m, n = pair
            if m.distance < ratio_test * n.distance:
                good += 1
    return good


def cluster_and_limit_variations(
    image_paths: List[Path],
    quality_scores: Optional[Dict[Path, float]] = None,
    max_per_cluster: int = 3,
    min_good_matches: int = 25,
    ratio_test: float = 0.75,
    min_match_ratio: float = 0.18,
) -> Dict[str, Any]:
    """
    Group visually related images in a batch via ORB feature matching and retain
    at most `max_per_cluster` highest-scoring variations per cluster.
    """
    ordered = list(image_paths)
    n = len(ordered)
    if n == 0:
        return {
            "kept": [],
            "excess_rejected": [],
            "clusters": [],
            "concept_count": 0,
        }

    scores = quality_scores or {}
    features: List[Tuple[int, Optional[np.ndarray]]] = []
    for p in ordered:
        try:
            features.append(extract_orb_features(p))
        except Exception:
            features.append((0, None))

    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int):
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    for i in range(n):
        kp_i, desc_i = features[i]
        if kp_i < 10 or desc_i is None:
            continue
        for j in range(i + 1, n):
            kp_j, desc_j = features[j]
            if kp_j < 10 or desc_j is None:
                continue
            min_kp = min(kp_i, kp_j)
            good = count_orb_good_matches(desc_i, desc_j, ratio_test=ratio_test)
            if good >= min_good_matches and (good / float(min_kp)) >= min_match_ratio:
                union(i, j)

    groups_by_root: Dict[int, List[Path]] = {}
    for idx, p in enumerate(ordered):
        root = find(idx)
        groups_by_root.setdefault(root, []).append(p)

    clusters: List[List[Path]] = []
    kept_set = set()
    excess_rejected: List[Dict[str, Any]] = []
    limit = max(1, int(max_per_cluster))

    for cid, root in enumerate(sorted(groups_by_root.keys()), start=1):
        members = groups_by_root[root]
        ranked = sorted(
            members,
            key=lambda p: (-float(scores.get(p, 0.0)), p.name),
        )
        clusters.append(ranked)
        keep = ranked[:limit]
        drop = ranked[limit:]
        for k in keep:
            kept_set.add(k)
        kept_names = [k.name for k in keep]
        for d in drop:
            excess_rejected.append(
                {
                    "path": d,
                    "cluster_id": cid,
                    "cluster_size": len(ranked),
                    "kept_names": kept_names,
                    "quality_score": float(scores.get(d, 0.0)),
                }
            )

    kept = [p for p in ordered if p in kept_set]
    return {
        "kept": kept,
        "excess_rejected": excess_rejected,
        "clusters": clusters,
        "concept_count": len(clusters),
    }
