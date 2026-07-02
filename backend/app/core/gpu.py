"""
Detección de hardware disponible para inferencia.

Se hace de forma perezosa y defensiva: si torch no está instalado o falla
al importarse (por ejemplo, en una instalación mínima sin soporte de IA
todavía), la app debe seguir arrancando y simplemente reportar "cpu".
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Literal

DeviceType = Literal["cuda", "rocm", "cpu"]


@dataclass
class GpuInfo:
    device: DeviceType
    name: str | None
    vram_total_mb: int | None
    vram_free_mb: int | None
    cuda_available: bool
    torch_installed: bool

    def to_dict(self) -> dict:
        return asdict(self)


def detect_gpu() -> GpuInfo:
    try:
        import torch  # type: ignore
    except ImportError:
        return GpuInfo(
            device="cpu",
            name=None,
            vram_total_mb=None,
            vram_free_mb=None,
            cuda_available=False,
            torch_installed=False,
        )

    if torch.cuda.is_available():
        idx = 0
        props = torch.cuda.get_device_properties(idx)
        free_b, total_b = torch.cuda.mem_get_info(idx)
        return GpuInfo(
            device="cuda",
            name=props.name,
            vram_total_mb=int(total_b / (1024 * 1024)),
            vram_free_mb=int(free_b / (1024 * 1024)),
            cuda_available=True,
            torch_installed=True,
        )

    # ROCm se expone en PyTorch a través del mismo backend "cuda" cuando
    # se compiló con soporte ROCm; distinguimos por hip_version si existe.
    if getattr(torch.version, "hip", None):
        return GpuInfo(
            device="rocm",
            name="AMD GPU (ROCm)",
            vram_total_mb=None,
            vram_free_mb=None,
            cuda_available=False,
            torch_installed=True,
        )

    return GpuInfo(
        device="cpu",
        name=None,
        vram_total_mb=None,
        vram_free_mb=None,
        cuda_available=False,
        torch_installed=True,
    )
