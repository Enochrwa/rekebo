from app.modules.community.service.hills import hill_scene


def test_the_share_picture_draws_the_same_hills_as_the_web() -> None:
    """The numbers come from hillScene('kimironko-phones') in the design tokens."""
    scene = hill_scene("kimironko-phones")
    assert (scene.sun.cx, scene.sun.cy) == (275, 41)
    assert [(h.cx, h.cy, h.r) for h in scene.layers[0].hills] == [
        (-8, 171, 104),
        (226, 185, 125),
        (425, 158, 110),
    ]
    assert scene.trail == [(155, 156), (166, 138), (237, 119), (211, 101), (275, 82)]
