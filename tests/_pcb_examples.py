from __future__ import annotations

from pathlib import Path
import shutil


STM32F4_REV2_PCB_PATH = (
    Path(__file__).resolve().parents[1] / "testdata" / "STM32F4_REV2.kicad_pcb"
)


def copy_stm32f4_rev2_pcb(tmp_path: Path, name: str = "board.kicad_pcb") -> Path:
    target = tmp_path / name
    shutil.copy(STM32F4_REV2_PCB_PATH, target)
    return target
