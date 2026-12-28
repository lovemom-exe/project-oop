"""Script độc lập chạy trên CPU Kaggle, mỗi PLY có thư mục cảnh riêng."""

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile


def render_batch(data: Path, output: Path) -> None:
    from office3d.web.app import ARTIFACT_NAMES
    from office3d.web.plans import export_cloud

    settings = json.loads((data / "batch.json").read_text())
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for index in range(settings["count"]):
            with TemporaryDirectory() as directory:
                room = Path(directory)
                source = room / "source.ply"
                shutil.copyfile(data / f"room-{index}.ply", source)
                with source.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                try:
                    export_cloud(source, settings["up"])
                except Exception as error:
                    print(f"Phòng {index}: {type(error).__name__}")
                    continue
                archive.writestr(f"{index}/sha256", digest)
                for name in ARTIFACT_NAMES:
                    archive.write(room / name, f"{index}/{name}")


if __name__ == "__main__":
    (wheel,) = Path("/kaggle/input").rglob("office3d-*.whl")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", str(wheel)], check=True)
    render_batch(wheel.parent, Path("/kaggle/working/rooms.zip"))
