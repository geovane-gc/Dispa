from .models import AlignmentSpec, Display, RelativeEdge, round_half_away


def _aligned_origin(ref_min: float, ref_span: float, target_span: float,
                    spec: AlignmentSpec, min_shared: float) -> float:
    """Origin along the shared edge that lines the two anchors up, kept touching by `min_shared` points."""
    raw = ref_min + spec.reference_anchor * ref_span - spec.target_anchor * target_span
    effective_shared = min(min_shared, min(target_span, ref_span) * 0.5)
    lowest = ref_min - target_span + effective_shared
    highest = ref_min + ref_span - effective_shared
    return min(max(raw, lowest), highest)


def compute_origin(reference: Display, target: Display, spec: AlignmentSpec,
                   min_shared_edge_points: float = 64) -> tuple[int, int]:
    """Origin for `target` so its anchor on the touching edge meets the reference's, with no gap or overlap."""
    if spec.edge.is_horizontal_arrangement:
        x = reference.x - target.width if spec.edge is RelativeEdge.LEFT else reference.x + reference.width
        y = _aligned_origin(reference.y, reference.height, target.height, spec, min_shared_edge_points)
    else:
        y = reference.y - target.height if spec.edge is RelativeEdge.TOP else reference.y + reference.height
        x = _aligned_origin(reference.x, reference.width, target.width, spec, min_shared_edge_points)
    return (round_half_away(x), round_half_away(y))


def infer_spec(reference: Display, target: Display) -> AlignmentSpec:
    """The edge and anchors that describe the current arrangement, so the UI starts from reality."""
    dx = (target.x + target.width / 2) - (reference.x + reference.width / 2)
    dy = (target.y + target.height / 2) - (reference.y + reference.height / 2)
    norm_x = dx / max(1, (reference.width + target.width) * 0.5)
    norm_y = dy / max(1, (reference.height + target.height) * 0.5)

    if abs(norm_x) >= abs(norm_y):
        edge = RelativeEdge.LEFT if dx < 0 else RelativeEdge.RIGHT
    else:
        edge = RelativeEdge.TOP if dy < 0 else RelativeEdge.BOTTOM

    if edge.is_horizontal_arrangement:
        ref_min, ref_span, target_min, target_span = reference.y, reference.height, target.y, target.height
    else:
        ref_min, ref_span, target_min, target_span = reference.x, reference.width, target.x, target.width
    seam_min = max(ref_min, target_min)
    seam_max = min(ref_min + ref_span, target_min + target_span)
    seam = (seam_min + seam_max) / 2 if seam_max > seam_min else ref_min + ref_span / 2
    return AlignmentSpec(edge, (seam - ref_min) / max(1, ref_span), (seam - target_min) / max(1, target_span))
