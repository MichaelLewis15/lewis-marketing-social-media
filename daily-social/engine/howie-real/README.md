# Realistic Howie (Michael approved Dec 6, 2026)

Howie's exact design (same geometry, proportions and colors as the site's howie.js v1.6.0), rendered with Blender Cycles:
glossy coated plastic with micro surface variation, slight translucency on the white shell, studio lighting with cyan rim lights,
real reflections on the screen glass, chest screws, ear speaker slots, a crisp flat LM badge and a soft contact shadow.
Michael asked for it darker twice: keep `"exposure": -1.2` (Standard view transform) and screen emission 2.6.

Use these PNGs on every Lewis Marketing graphic that shows Howie (they replace ../howie3d/howie-cheer.png).
Videos still use the fast animated Howie (howie-tools) until the video engine is moved to this renderer.

Poses on hand (1080x1350, transparent): idle, wave, cheer, pointL, pointR, present, safety (hard hat + hi-vis vest, serious face; scam alerts).

New pose:
    pip install bpy==4.5.3            # Python 3.11
    python howie_real.py '{"out":"howie-real-wave.png","w":1080,"h":1350,"samples":96,"pose":"wave","mouth":"open","exposure":-1.2}'
Params: pose idle|wave|cheer|pointR|pointL|present, mouth smile|open|serious, outfit classic|safety, yaw, headYaw, headTilt, lean, exposure.
About 4 to 6 minutes per 1080x1350 image on 2 CPU cores. Do not use "hero": true (the rejected flying look that did not read as Howie).
