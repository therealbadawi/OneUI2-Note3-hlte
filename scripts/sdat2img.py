#!/usr/bin/env python3
"""Convert Android sparse data OTA images (transfer.list + new.dat) to raw ext4 images."""

import os
import sys

BLOCK_SIZE = 4096


def parse_ranges(src: str) -> list[tuple[int, int]]:
    vals = [int(x) for x in src.split(",")]
    if len(vals) != vals[0] + 1:
        raise ValueError(f"Invalid range set: {src!r}")
    return [(vals[i], vals[i + 1]) for i in range(1, len(vals), 2)]


def parse_transfer_list(path: str) -> tuple[int, list[tuple[str, list[tuple[int, int]]]]]:
    with open(path, "r", encoding="utf-8") as f:
        version = int(f.readline().strip())
        _new_blocks = int(f.readline().strip())
        if version >= 2:
            f.readline()  # stash entries
            f.readline()  # max stash blocks

        commands = []
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            parts = line.split(" ", 1)
            cmd = parts[0]
            if cmd in ("erase", "new", "zero"):
                commands.append((cmd, parse_ranges(parts[1])))
            elif not cmd[0].isdigit():
                raise ValueError(f"Unsupported transfer.list command: {cmd!r}")
    return version, commands


def sdat2img(transfer_list: str, new_dat: str, out_img: str) -> None:
    version, commands = parse_transfer_list(transfer_list)
    max_block = 0
    for _, ranges in commands:
        for _, end in ranges:
            if end > max_block:
                max_block = end

    os.makedirs(os.path.dirname(os.path.abspath(out_img)), exist_ok=True)
    with open(new_dat, "rb") as src, open(out_img, "wb") as dst:
        for cmd, ranges in commands:
            if cmd == "new":
                for start, end in ranges:
                    dst.seek(start * BLOCK_SIZE)
                    remaining = (end - start) * BLOCK_SIZE
                    while remaining > 0:
                        chunk = src.read(min(remaining, 4 << 20))
                        if not chunk:
                            raise EOFError(f"Unexpected EOF in {new_dat}")
                        dst.write(chunk)
                        remaining -= len(chunk)
        if max_block > 0:
            dst.truncate(max_block * BLOCK_SIZE)

    print(
        f"sdat2img v{version}: wrote {out_img} ({os.path.getsize(out_img)} bytes / "
        f"{os.path.getsize(out_img) / (1024 * 1024):.1f} MiB)",
        flush=True,
    )


def main() -> int:
    if len(sys.argv) != 4:
        print("Usage: sdat2img.py <transfer.list> <new.dat> <output.img>", file=sys.stderr)
        return 2
    sdat2img(sys.argv[1], sys.argv[2], sys.argv[3])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
