"""
Downloads the files this project uses and checks each one against the checksum
its authors published. A file that is already there and correct is not downloaded
again. All of them are public domain (CC0).
"""
import hashlib
import urllib.request
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Source:
    name: str
    file_id: int
    size: int
    md5: str

    @property
    def url(self) -> str:
        return f"https://ndownloader.figshare.com/files/{self.file_id}"


SOURCES = (
    # GaitRec: patients and healthy people walking over force plates, in Austria
    Source("GRF_metadata.csv", 22062960, 629_530, "49305e34d3402f1dd988bb9cd1e0fdc0"),
    Source("GRF_F_V_PRO_left.csv", 22063191, 136_725_253, "87b7d9ea3da49990880fc4432b38af73"),
    Source("GRF_F_V_PRO_right.csv", 22063119, 136_713_924, "b7307acdd09e2731eb3982025b419ba6"),
    Source("GRF_F_V_RAW_left.csv", 22063197, 254_589_160, "e659dc91ad9c6d15063c20a384f8ddcf"),
    Source("GRF_F_V_RAW_right.csv", 22063200, 253_659_212, "f596cd1a3df138beda9fd99125dbb0dd"),
    # Gutenberg Gait Database: healthy people only, from a second lab, in Germany
    Source("second_lab/GRF_metadata.csv", 26576495, 52_999, "d0c71e89b26970bd42fc718eb52e5c56"),
    Source("second_lab/GRF_F_V_PRO_left.csv", 26576489, 15_777_154, "0a903ae8e5015bea687709549f66188c"),
    Source("second_lab/GRF_F_V_PRO_right.csv", 26576493, 15_781_268, "0af2662357ef35560844cff082ba7984"),
    Source("second_lab/GRF_F_V_RAW_left.csv", 26576483, 24_900_799, "74f1a86af76b5ea12fe2e3113ea3d248"),
    Source("second_lab/GRF_F_V_RAW_right.csv", 26576491, 24_873_534, "d3ee422a169996df30051a8cd5d9dfb2"),
    # Movement tests filmed by two Azure Kinect cameras, in Beijing: body points and expert scores, no video
    Source("camera/skeletons.rar", 32895113, 994_977_754, "cc6c1f364ad640ae2e6311362a3fa894"),
    Source("camera/expert_scores.json", 32894366, 123_663, "7c20bae2321865f93826b13cc4c6062b"),
)


def is_good(path: Path, source: Source) -> bool:
    if not path.exists() or path.stat().st_size != source.size:
        return False
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "md5").hexdigest() == source.md5


def download(folder: Path, sources=SOURCES, opener=urllib.request.urlopen) -> None:
    for source in sources:
        target = folder / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        if is_good(target, source):
            print(f"{source.name}: already here and correct")
            continue
        print(f"{source.name}: downloading {source.size / 1e6:.0f} MB")
        part = target.with_suffix(".part")
        with opener(source.url, timeout=60) as response, part.open("wb") as handle:
            while chunk := response.read(1 << 20):
                handle.write(chunk)
        if not is_good(part, source):
            part.unlink()
            raise RuntimeError(f"{source.name} does not match its published checksum. Nothing was kept.")
        part.replace(target)
