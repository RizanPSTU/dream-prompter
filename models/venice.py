"""
Venice AI models
Generation uses /image/generate, editing uses /image/edit with a paired
edit model. Constraints come from GET /api/v1/models?type=image|inpaint.
"""

from typing import Any

from i18n import _

from . import (
    VENICE,
    BaseModel,
    ModelCapability,
    OutputFormat,
    ParameterDefinition,
    ParameterMode,
    ParameterType,
    register_model,
)

GENERATE = [ParameterMode.GENERATE]


class VeniceModel(BaseModel):
    """A Venice generation model and/or its edit counterpart"""

    provider = VENICE

    def __init__(
        self,
        title: str,
        description: str,
        model_id: str | None,
        edit_model_id: str | None,
        aspect_ratios: list[str] | None = None,
        resolutions: list[str] | None = None,
        qualities: list[str] | None = None,
    ):
        self._title = title
        self._description = description
        self.model_id = model_id
        self.edit_model_id = edit_model_id
        self.aspect_ratios = aspect_ratios
        self.resolutions = resolutions
        self.qualities = qualities

    @property
    def capabilities(self) -> ModelCapability:
        if self.model_id and self.edit_model_id:
            return ModelCapability.BOTH
        if self.model_id:
            return ModelCapability.GENERATE
        return ModelCapability.EDIT

    @property
    def default_output_format(self) -> OutputFormat:
        return OutputFormat.PNG

    @property
    def description(self) -> str:
        return self._description

    @property
    def display_name(self) -> str:
        return f"{self._title} (Venice AI)"

    @property
    def max_file_size_mb(self) -> int:
        return 10

    @property
    def max_reference_images(self) -> int:
        # ponytail: /image/edit takes one image; references need
        # /image/multi-edit, add it when someone asks
        return 0

    @property
    def name(self) -> str:
        return f"venice/{self.model_id or self.edit_model_id}"

    @property
    def supported_mime_types(self) -> list[str]:
        return ["image/png", "image/jpeg", "image/webp"]

    def build_edit_input(
        self,
        prompt: str,
        main_image,
        reference_images: list | None = None,
        user_settings: dict[str, Any] | None = None,
        **kwargs,
    ) -> dict[str, Any]:
        """Body for /image/edit; the API base64-encodes `image` on send"""
        params = self.build_parameters_dict(user_settings)
        # Omitting aspect_ratio makes Venice keep the input's proportions
        body = {
            "model": self.edit_model_id,
            "prompt": prompt,
            "image": main_image,
            "safe_mode": not params["disable_safety_checker"],
        }
        if "resolution" in params:
            body["resolution"] = params["resolution"]
        return body

    def build_generation_input(
        self,
        prompt: str,
        reference_images: list | None = None,
        user_settings: dict[str, Any] | None = None,
        **kwargs,
    ) -> dict[str, Any]:
        """Body for /image/generate"""
        params = self.build_parameters_dict(user_settings)
        body = {
            "model": self.model_id,
            "prompt": prompt,
            "format": "png",
            # Generations are otherwise stamped with a Venice logo
            "hide_watermark": True,
            "safe_mode": not params["disable_safety_checker"],
        }
        for key in ("aspect_ratio", "resolution", "quality", "width", "height"):
            if key in params:
                body[key] = params[key]
        # Some models reject variants, so only send it when asked for
        if params["variants"] > 1:
            body["variants"] = params["variants"]
        return body

    def get_parameter_definitions(self) -> list[ParameterDefinition]:
        params = []
        if self.aspect_ratios:
            params.append(
                ParameterDefinition(
                    name="aspect_ratio",
                    param_type=ParameterType.CHOICE,
                    default_value="1:1",
                    label=_("Aspect Ratio"),
                    description=_("Aspect ratio of the generated image"),
                    choices=self.aspect_ratios,
                    supported_modes=GENERATE,
                )
            )
        elif self.model_id:
            # Models without aspect ratios render an exact canvas <= 1280
            for name, label in (("width", _("Width")), ("height", _("Height"))):
                params.append(
                    ParameterDefinition(
                        name=name,
                        param_type=ParameterType.INTEGER,
                        default_value=1024,
                        label=label,
                        min_value=256,
                        max_value=1280,
                        step=8,
                        supported_modes=GENERATE,
                    )
                )
        if self.resolutions:
            params.append(
                ParameterDefinition(
                    name="resolution",
                    param_type=ParameterType.CHOICE,
                    default_value=self.resolutions[0],
                    label=_("Resolution"),
                    description=_("Resolution of the generated image"),
                    choices=self.resolutions,
                )
            )
        if self.qualities:
            # /image/edit rejects quality, so it is generation only
            params.append(
                ParameterDefinition(
                    name="quality",
                    param_type=ParameterType.CHOICE,
                    default_value=self.qualities[-1],
                    label=_("Quality"),
                    description=_("The quality of the generated image"),
                    choices=self.qualities,
                    supported_modes=GENERATE,
                )
            )
        params += [
            ParameterDefinition(
                name="variants",
                param_type=ParameterType.INTEGER,
                default_value=1,
                label=_("Number of Images"),
                min_value=1,
                max_value=4,
                supported_modes=GENERATE,
            ),
            ParameterDefinition(
                name="disable_safety_checker",
                param_type=ParameterType.BOOLEAN,
                default_value=False,
                label=_("Disable Safety Checker"),
                description=_("Disable safety checker for generated images."),
            ),
        ]
        return params


WIDE = ["1:1", "5:4", "4:3", "3:2", "16:9", "21:9"]
TALL = ["4:5", "3:4", "2:3", "9:16"]

for _model in (
    VeniceModel(
        "Nano Banana Pro",
        _("Google's state of the art image generation and editing model"),
        "nano-banana-pro",
        "nano-banana-pro-edit",
        WIDE + ["4:1", "8:1"] + TALL + ["1:4", "1:8"],
        ["1K", "2K", "4K"],
    ),
    VeniceModel(
        "GPT Image 2",
        _("OpenAI's next generation image generation model"),
        "gpt-image-2",
        "gpt-image-2-edit",
        WIDE + TALL + ["9:21"],
        ["1K", "2K", "4K"],
        ["low", "medium", "high"],
    ),
    VeniceModel(
        "GPT Image 2.5 Sunburst",
        _(
            "OpenAI's image generation and editing model with precise "
            "editing control"
        ),
        "gpt-image-2-5-sunburst",
        "gpt-image-2-5-sunburst-edit",
        WIDE + TALL + ["9:21"],
        ["1K", "2K", "4K"],
        ["low", "medium", "high"],
    ),
    VeniceModel(
        "Grok Imagine Image 2",
        _("xAI's general-purpose image generation and editing model"),
        "grok-imagine-image-2-0",
        "grok-imagine-image-2-0-edit",
        ["1:1", "4:3", "3:2", "16:9", "2:1", "19.5:9", "20:9", "21:9", "5:2"]
        + ["3:4", "2:3", "9:16", "1:2", "9:19.5", "9:20"],
        ["1K", "2K"],
        ["low", "medium"],
    ),
    VeniceModel(
        "Qwen Image 2 Pro",
        _("Qwen's next-generation model with enhanced text rendering"),
        "qwen-image-2-pro",
        "qwen-image-2-pro-edit",
        ["1:1", "3:2", "16:9", "21:9", "9:16", "2:3", "3:4", "4:5"],
    ),
    VeniceModel(
        "Seedream 5 Pro",
        _("ByteDance's flagship model for sharp 1K and 2K images"),
        "seedream-v5-pro",
        "seedream-v5-pro-edit",
        WIDE + TALL + ["9:21"],
        ["1K", "2K"],
    ),
    VeniceModel(
        "Seedream 5.5",
        _(
            "ByteDance's model with improved realism and text rendering, "
            "up to 4K"
        ),
        "seedream-v5-5",
        "seedream-v5-5-edit",
        ["1:1", "4:3", "3:2", "16:9", "21:9", "3:4", "2:3", "9:16"],
        ["1K", "1.5K", "2K", "4K"],
    ),
    VeniceModel(
        "Flux 2 Max",
        _("High-quality image generation and editing model"),
        "flux-2-max",
        "flux-2-max-edit",
        ["1:1", "3:2", "16:9", "21:9", "9:16", "2:3", "3:4", "4:5"],
    ),
    VeniceModel(
        "Z-Image Turbo",
        _("Fast, private image generation model"),
        "z-image-turbo",
        None,
    ),
    VeniceModel(
        "FireRed Image Edit",
        _("Private, low-cost image editing model"),
        None,
        "firered-image-edit",
    ),
):
    register_model(_model)
