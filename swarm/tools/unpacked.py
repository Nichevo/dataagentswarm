"""Unpacked: the files inside a zip or gz file, taken out so that they can be opened like any other."""
import gzip
import zipfile
from pathlib import Path

MOST = 4 << 30                                  # bytes that come out of one file. What claims to be small and is not, stops there
PIECE = 1 << 22


def copy(packed, target, room):
    """Writes what comes out of a packed file, and returns how much room is left. Below zero is too much."""
    with open(target, "wb") as out:
        while room >= 0 and (piece := packed.read(PIECE)):
            room -= len(piece)
            out.write(piece)
    return room


def unpack(file, to, wanted):
    """Takes every file with one of the `wanted` endings out of a zip or gz file, into a folder with the name of that file. Returns them. None if it does not open, has a password, or is too large."""
    there, out, room = to / file.name, [], MOST
    try:
        there.mkdir(parents=True, exist_ok=True)
        if file.suffix.lower() == ".gz":                        # sales.csv.gz holds sales.csv, and export.gz most likely a CSV file too
            inside = Path(file.stem).name
            with gzip.open(file) as packed:
                out.append(there / (inside if Path(inside).suffix.lower() in wanted else inside + ".csv"))
                room = copy(packed, out[0], room)
        else:
            with zipfile.ZipFile(file) as packed:
                for k, member in enumerate(packed.infolist()):
                    name = Path(member.filename.replace("\\", "/")).name                        # only the name, so that nothing is written outside the folder
                    if member.is_dir() or name.startswith((".", "~")) or "__MACOSX" in member.filename or Path(name).suffix.lower() not in wanted:
                        continue
                    out.append(there / (name if there / name not in out else f"{Path(name).stem} {k}{Path(name).suffix}"))
                    with packed.open(member) as inside:
                        room = copy(inside, out[-1], room)
        return out if room >= 0 else None
    except Exception:                           # damaged, with a password, or packed in a way that Python does not know
        return None
