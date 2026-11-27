"""
Quality ratings and prices shown in the model picker. Refresh by hand.

Ratings: Arena scores from arena.ai (formerly LMArena), higher is better.
Text-to-Image board of 2026-11-21 and Single Image Edit board of
2026-11-16; the two boards use separate scales.

Prices: USD per output image at the plugin's default settings, from
Replicate's model pages and Venice's /models list on 2026-11-27. A "+"
means inputs add to it (charged per input megapixel or input image).
"""

# Model name: (generate rating, edit rating, generate price, edit price)
MODEL_INFO = {
    "black-forest-labs/flux-2-pro": (1153, 1248, "$0.03", "$0.045+"),
    "bytedance/seedream-5-pro": (1247, 1392, "$0.09", "$0.09"),
    "google/imagen-4": (1128, None, None, None),
    "google/nano-banana": (1148, 1292, "$0.039", "$0.039"),
    "google/nano-banana-2": (1256, 1387, "$0.067", "$0.067"),
    "google/nano-banana-pro": (1246, 1391, "$0.15", "$0.15"),
    "openai/gpt-image-1.5": (1236, None, "$0.136", None),
    "openai/gpt-image-2": (1382, None, "$0.128", None),
    "openai/gpt-image-2.5-sunburst": (1429, 1519, "$0.25", "$0.25"),
    "qwen/qwen-image-2-pro": (1190, 1303, "$0.075", "$0.075"),
    "qwen/qwen-image-edit-2511": (None, 1233, None, "$0.03"),
    "stability-ai/stable-diffusion-3.5-large-turbo": (
        None,
        None,
        "$0.04",
        "$0.04",
    ),
    "xai/grok-imagine-image-2": (1318, 1437, "$0.08", "$0.08+"),
    "venice/firered-image-edit": (None, None, None, "$0.04"),
    "venice/flux-2-max": (1161, 1262, "$0.09", "$0.12"),
    "venice/gpt-image-2": (1382, 1462, "$0.26", "$0.34"),
    "venice/gpt-image-2-5-sunburst": (1429, 1519, "$0.07", "$0.08"),
    "venice/grok-imagine-image-2-0": (1318, 1437, "$0.07", "$0.08"),
    "venice/nano-banana-pro": (1246, 1391, "$0.18", "$0.18"),
    "venice/qwen-image-2-pro": (1190, 1303, "$0.10", "$0.10"),
    "venice/seedream-v5-pro": (1247, 1392, "$0.06", "$0.06"),
    # Not on the arena.ai boards yet
    "venice/seedream-v5-5": (None, None, "$0.026", "$0.036"),
    "venice/z-image-turbo": (1082, None, "$0.01", None),
}
