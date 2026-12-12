#!/usr/bin/env python3
"""Build prebuilt/vendor.img and prebuilt/odm.img directly from unpacked proprietary/.

Self-contained pure Python 3 builder with zero external Python dependencies;
only requires `mkfs.erofs` in PATH (e.g. `apt install erofs-utils` on Ubuntu
or `nix shell nixpkgs#erofs-utils` on NixOS).

Packs `proprietary/vendor` -> `prebuilt/vendor.img` and
`proprietary/odm` -> `prebuilt/odm.img` by streaming a deterministic POSIX PAX
tarball into `mkfs.erofs --tar=f -zlz4hc,9 -T 1230768000` with exact uid, gid,
mode, and `SCHILY.xattr.security.selinux` (without trailing NUL) restored from
`metadata/{vendor,odm}_meta.txt`.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
PROPRIETARY_DIR = REPO_ROOT / "proprietary"
METADATA_DIR = REPO_ROOT / "metadata"
PREBUILT_DIR = REPO_ROOT / "prebuilt"

FIXED_MTIME = 1230768000
DEFAULT_SELINUX_CTX = "u:object_r:vendor_file:s0"

# CRITICAL: Root directory "." of BOTH vendor.img and odm.img MUST use
# uid=0, gid=2000, mode=0o755, security.selinux=u:object_r:vendor_file:s0
# (NEVER odm_file).
ROOT_META = (0, 2000, 0o755, "u:object_r:vendor_file:s0")

# Explicit metadata defaults for the 4 added T508N files.
EXTRA_META: dict[str, tuple[int, int, int, str]] = {
    "/vendor/lib/libt508n_cam_shim.so": (0, 0, 0o644, "u:object_r:vendor_file:s0"),
    "/vendor/lib64/libt508n_gsp_shim.so": (0, 0, 0o644, "u:object_r:vendor_file:s0"),
    "/vendor/usr/keylayout/sprd-keypad.kl": (0, 0, 0o644, "u:object_r:vendor_keylayout_file:s0"),
    "/vendor/usr/keylayout/gpio-keys.kl": (0, 0, 0o644, "u:object_r:vendor_keylayout_file:s0"),
}


def load_metadata(meta_file: Path) -> dict[str, tuple[int, int, int, str]]:
    """Parse `path|uid|gid|octal_mode|selinux_ctx` metadata lines."""
    entries: dict[str, tuple[int, int, int, str]] = {}
    for lineno, raw in enumerate(meta_file.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        parts = line.split("|")
        if len(parts) != 5:
            raise ValueError(f"{meta_file}:{lineno}: expected 5 '|'-separated fields, got {len(parts)}")
        path, uid_s, gid_s, mode_s, ctx = parts
        ctx = ctx.rstrip("\x00")
        if not ctx or ctx == "?":
            ctx = DEFAULT_SELINUX_CTX
        entries[path] = (int(uid_s), int(gid_s), int(mode_s, 8), ctx)
    return entries


def make_tarinfo(
    name: str,
    typeflag: bytes,
    uid: int,
    gid: int,
    mode: int,
    selinux_ctx: str,
    *,
    size: int = 0,
    linkname: str = "",
) -> tarfile.TarInfo:
    """Create a deterministic POSIX PAX TarInfo with SELinux xattr and long path/linkpath support."""
    ti = tarfile.TarInfo(name=name)
    ti.type = typeflag
    ti.uid = uid
    ti.gid = gid
    ti.mode = mode
    ti.mtime = FIXED_MTIME
    ti.size = size
    ti.uname = ""
    ti.gname = ""

    pax_headers: dict[str, str] = {
        "SCHILY.xattr.security.selinux": selinux_ctx.rstrip("\x00"),
    }
    if len(name.encode("utf-8")) > 99:
        pax_headers["path"] = name
    if typeflag == tarfile.SYMTYPE:
        ti.linkname = linkname
        if len(linkname.encode("utf-8")) > 99:
            pax_headers["linkpath"] = linkname

    ti.pax_headers = pax_headers
    return ti


def iter_tree(root_dir: Path) -> list[Path]:
    """Return all descendants of root_dir in deterministic top-down sorted order."""
    entries: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root_dir, followlinks=False):
        dirnames.sort()
        filenames.sort()
        dp = Path(dirpath)
        for name in sorted(dirnames + filenames):
            entries.append(dp / name)
    return entries


def build_partition_image(
    mkfs_erofs: str,
    partition: str,
    src_dir: Path,
    meta_file: Path,
    out_img: Path,
) -> tuple[int, int]:
    """Pack src_dir into out_img via POSIX PAX tar piped to mkfs.erofs --tar=f."""
    if not src_dir.is_dir():
        raise FileNotFoundError(f"Source directory not found: {src_dir}")
    if not meta_file.is_file():
        raise FileNotFoundError(f"Metadata file not found: {meta_file}")

    mount_point = f"/{partition}"
    meta = load_metadata(meta_file)
    for k, v in EXTRA_META.items():
        if k.startswith(f"{mount_point}/"):
            meta.setdefault(k, v)

    out_img.parent.mkdir(parents=True, exist_ok=True)
    tmp_img = out_img.with_suffix(".img.tmp")
    if tmp_img.exists():
        tmp_img.unlink()

    cmd = [
        mkfs_erofs,
        "-zlz4hc,9",
        "-T",
        str(FIXED_MTIME),
        "--tar=f",
        str(tmp_img),
    ]
    print(f"=== Packing {partition} ({src_dir}) -> {out_img} ===")
    print("+", " ".join(cmd))

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    entry_count = 0
    fallback_count = 0

    try:
        with tarfile.open(fileobj=proc.stdin, mode="w|", format=tarfile.PAX_FORMAT) as tf:
            # 1. Root directory "." with explicit uid=0, gid=2000, mode=0755, vendor_file
            r_uid, r_gid, r_mode, r_ctx = ROOT_META
            tf.addfile(make_tarinfo(".", tarfile.DIRTYPE, r_uid, r_gid, r_mode, r_ctx))

            # 2. All files, directories, and symlinks under src_dir
            for item in iter_tree(src_dir):
                rel = item.relative_to(src_dir).as_posix()
                abs_path = f"{mount_point}/{rel}"

                if abs_path in meta:
                    uid, gid, mode, ctx = meta[abs_path]
                else:
                    fallback_count += 1
                    print(f"  [WARN] fallback metadata for {abs_path}", file=sys.stderr)
                    if item.is_symlink():
                        uid, gid, mode, ctx = 0, 0, 0o777, DEFAULT_SELINUX_CTX
                    elif item.is_dir():
                        uid, gid, mode, ctx = 0, 2000, 0o755, DEFAULT_SELINUX_CTX
                    else:
                        uid, gid, mode, ctx = 0, 0, 0o644, DEFAULT_SELINUX_CTX

                # Check symlink BEFORE is_dir() because os.walk puts symlinks-to-dirs in dirnames
                if item.is_symlink():
                    target = os.readlink(item)
                    ti = make_tarinfo(
                        rel,
                        tarfile.SYMTYPE,
                        uid,
                        gid,
                        mode,
                        ctx,
                        linkname=target,
                    )
                    tf.addfile(ti)
                elif item.is_dir():
                    ti = make_tarinfo(rel, tarfile.DIRTYPE, uid, gid, mode, ctx)
                    tf.addfile(ti)
                elif item.is_file():
                    size = item.stat().st_size
                    ti = make_tarinfo(rel, tarfile.REGTYPE, uid, gid, mode, ctx, size=size)
                    with item.open("rb") as fh:
                        tf.addfile(ti, fh)
                else:
                    raise RuntimeError(f"Unsupported file type: {item}")

                entry_count += 1
    except BrokenPipeError:
        pass
    finally:
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass

    rc = proc.wait()
    if rc != 0:
        if tmp_img.exists():
            tmp_img.unlink()
        raise subprocess.CalledProcessError(rc, cmd)

    tmp_img.replace(out_img)
    size_bytes = out_img.stat().st_size
    size_mib = size_bytes / (1024 * 1024)
    print(
        f"  [{partition}] wrote {entry_count} entries "
        f"({fallback_count} fallback warnings) -> {out_img.name}: "
        f"{size_bytes:,} bytes ({size_mib:.2f} MiB)"
    )
    return entry_count, fallback_count



def append_avb_hash_footer(img_path: Path, part_name: str) -> None:
    """Append a lightweight 128 KiB AVB hash footer when avbtool.py is present in AOSP tree."""
    script_dir = Path(__file__).resolve().parent
    candidates = [
        script_dir.parent.parent.parent / "external" / "avb" / "avbtool.py",
        Path("external/avb/avbtool.py"),
    ]
    avbtool = next((c for c in candidates if c.is_file()), None)
    if avbtool is None:
        return
    raw_sz = img_path.stat().st_size
    part_sz = ((raw_sz + 4095) // 4096) * 4096 + 131072
    cmd = [
        sys.executable, str(avbtool), "add_hash_footer",
        "--image", str(img_path),
        "--partition_name", part_name,
        "--partition_size", str(part_sz),
        "--hash_algorithm", "sha256",
    ]
    print(f"  [{part_name}] appending 128 KiB AVB hash footer (partition_size={part_sz:,})")
    subprocess.run(cmd, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build prebuilt/vendor.img and prebuilt/odm.img from unpacked proprietary/."
    )
    parser.add_argument(
        "--only",
        choices=("vendor", "odm"),
        help="Build only a single partition image instead of both.",
    )
    args = parser.parse_args()

    mkfs_erofs = shutil.which("mkfs.erofs")
    if not mkfs_erofs:
        print(
            "ERROR: `mkfs.erofs` not found in PATH.\n"
            "Install `erofs-utils` (Ubuntu: `sudo apt install erofs-utils`) "
            "or run via `nix shell nixpkgs#erofs-utils -c python3 build_prebuilt_images.py`.",
            file=sys.stderr,
        )
        return 1

    targets = (args.only,) if args.only else ("vendor", "odm")
    total_fallbacks = 0
    for part in targets:
        _, fallbacks = build_partition_image(
            mkfs_erofs=mkfs_erofs,
            partition=part,
            src_dir=PROPRIETARY_DIR / part,
            meta_file=METADATA_DIR / f"{part}_meta.txt",
            out_img=PREBUILT_DIR / f"{part}.img",
        )
        append_avb_hash_footer(PREBUILT_DIR / f"{part}.img", part)
        total_fallbacks += fallbacks

    if total_fallbacks:
        print(f"WARNING: {total_fallbacks} total fallback metadata entries used.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
