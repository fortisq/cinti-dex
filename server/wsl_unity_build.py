"""Guest-compiled Unity Linux builds inside fresh WSL2 rootfs.

This is the true guest-compilation backend: a golden rootfs contains the Unity
Linux editor and dependencies, a project source archive is injected, and
ProjectBuilder.BuildLinux runs inside the guest. The resulting player directory
is zipped in the guest and copied back as the artifact.

Licensing: the caller supplies a Unity entitlement/license file. Without a valid
Linux-capable license Unity exits before building.
"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from wsl_clean import WslBackend
import engine_capture
import wsl_guest

SCHEMA = "cinti-dex.wsl-unity-build/1"
DEFAULT_BASE = os.environ.get("DEX_WSL_UNITY_BASE", r"G:\WSL\dexunity-base.tar.gz")
DEFAULT_ENTITLEMENT = os.environ.get(
    "DEX_UNITY_ENTITLEMENT",
    str(Path(os.environ.get("LOCALAPPDATA", "")) /
        "Unity" / "licenses" / "UnityEntitlementLicense.xml"),
)
DEFAULT_LICENSE = os.environ.get("DEX_UNITY_LICENSE", "")
UNITY_PATH = "/opt/unity/Editor/Unity"
PROJECT_FILES = ("Assets", "ProjectSettings", "Packages")


class WslUnityBuildError(RuntimeError):
    pass


from dex_util import utcnow as _utcnow
import dex_util

def _sha256(path: Path) -> str:
    return dex_util.hash_file(path)


def product_slug(project_dir: str | Path, product: str | None = None) -> str:
    """Zip/executable stem for a project, derived instead of hardcoded."""
    return engine_capture.slug(product or Path(project_dir).name)


def project_archive(project_dir: Path, destination: Path) -> dict:
    entries = []
    with tarfile.open(destination, "w:gz") as archive:
        for name in PROJECT_FILES:
            source = project_dir / name
            if source.exists():
                archive.add(source, arcname=name)
                entries.append(name)
    return {"path": str(destination), "bytes": destination.stat().st_size,
            "entries": entries}


def guest_script(timeout: int = 900, executable: str | None = None) -> str:
    find_exe = """EXE=""
if [ -d /root/project/Builds/Linux ]; then
  for f in /root/project/Builds/Linux/*; do
    [ -f "$f" ] || continue
    case "$f" in *.so|*.so.*|*.data|*.pck) continue;; esac
    if [ "$(head -c 4 "$f" 2>/dev/null | od -An -tx1 | tr -d ' \\n')" = "7f454c46" ]; then
      EXE="$f"
      break
    fi
  done
fi"""
    if executable:
        find_exe = f"EXE={shlex.quote('/root/project/Builds/Linux/' + executable)}"
    return f"""
set -e
rm -rf /root/project /tmp/outpost-linux.zip /root/build.log
for mount in /mnt/c /mnt/d /mnt/e /mnt/f /mnt/g; do
  umount "$mount" 2>/dev/null || umount -l "$mount" 2>/dev/null || true
done
mkdir -p /root/project
tar -xzf /tmp/project.tar.gz -C /root/project
mkdir -p /root/.local/share/unity3d/Unity /root/.config/unity3d/Unity \
  /root/.local/share/unity3d/Unity/licenses /root/.config/unity3d/Unity/licenses
if [ -f /tmp/UnityEntitlementLicense.xml ]; then
  cp /tmp/UnityEntitlementLicense.xml /root/.config/unity3d/Unity/licenses/UnityEntitlementLicense.xml
  cp /tmp/UnityEntitlementLicense.xml /root/.local/share/unity3d/Unity/licenses/UnityEntitlementLicense.xml
  cp /tmp/UnityEntitlementLicense.xml /root/.local/share/unity3d/Unity/UnityEntitlementLicense.xml
  cp /tmp/UnityEntitlementLicense.xml /root/.config/unity3d/Unity/UnityEntitlementLicense.xml
fi
if [ -f /tmp/Unity_lic.ulf ]; then
  cp /tmp/Unity_lic.ulf /root/.local/share/unity3d/Unity/Unity_lic.ulf
  cp /tmp/Unity_lic.ulf /root/.config/unity3d/Unity/Unity_lic.ulf
fi
export HOME=/root
export UNITY_PATH={UNITY_PATH}
cd /root/project
echo UNITY_BEGIN
set +e
timeout -k 10 {timeout} {UNITY_PATH} -batchmode -nographics -quit \
  -projectPath /root/project -executeMethod ProjectBuilder.BuildLinux \
  -logFile /root/build.log
echo UNITY_EXIT:$?
set -e
{find_exe}
echo BINARY:$(test -n "$EXE" && echo yes || echo no)
echo ZIP_BEGIN
if [ -d /root/project/Builds/Linux ]; then
  (cd /root/project/Builds/Linux && python3 -c "import os,zipfile; z=zipfile.ZipFile('/tmp/outpost-linux.zip','w',zipfile.ZIP_DEFLATED); [z.write(os.path.join(r,f), os.path.relpath(os.path.join(r,f),'.')) for r,d,fs in os.walk('.') for f in fs]; z.close()")
  echo ZIP_BYTES:$(stat -c %s /tmp/outpost-linux.zip)
else
  echo ZIP_BYTES:0
fi
echo ZIP_END
echo GUEST_BEGIN
echo HOST:$(hostname)
echo KERNEL:$(uname -srm)
echo OS:$(. /etc/os-release && echo "$PRETTY_NAME")
echo UNITY:$(test -x {UNITY_PATH} && echo executable || echo missing)
echo AUTOMOUNT:$(mountpoint -q /mnt/c && echo true || echo false)
echo GUEST_END
echo LOG_BEGIN
cat /root/build.log 2>/dev/null || true
echo LOG_END
"""


def run(project_dir: str | Path, *, base_image: str | Path = DEFAULT_BASE,
        entitlement: str | Path | None = DEFAULT_ENTITLEMENT,
        license_file: str | Path | None = DEFAULT_LICENSE or None,
        backend: WslBackend | None = None, keep: bool = False,
        timeout: int = 900, product: str | None = None) -> dict:
    project_dir = Path(project_dir)
    slug = product_slug(project_dir, product)
    base = Path(base_image)
    if not base.exists():
        raise WslUnityBuildError(f"Unity WSL base image not found: {base}")
    entitlement_path = Path(entitlement) if entitlement else None
    license_path = Path(license_file) if license_file else None
    backend = backend or WslBackend(timeout=timeout + 300)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    name = "dexunity-" + uuid.uuid4().hex[:10]
    root = Path(os.environ.get("DEX_WSL_INSTANCE_ROOT", tempfile.gettempdir())) / name
    evidence_dir = project_dir / "wsl-unity-build" / stamp
    evidence_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = evidence_dir / f"{slug}-linux-guest.zip"
    started = time.time()
    record = {
        "schema": SCHEMA,
        "run_id": stamp,
        "platform": "linux",
        "backend": "wsl2-unity-guest",
        "build_in_guest": True,
        "product": slug,
        "base_image": str(base),
        "base_image_sha256": _sha256(base),
        "project": str(project_dir),
        "distro": name,
        "started_at": _utcnow(),
        "finished_at": None,
        "duration_seconds": None,
        "ok": False,
        "error": "",
        "guest": {},
        "verification": {},
        "artifact": None,
        "license_injected": bool(license_path and license_path.exists()),
        "entitlement_injected": bool(entitlement_path and entitlement_path.exists()),
    }
    archive = None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "project.tar.gz"
            archive_info = project_archive(project_dir, archive)
            backend.create(name, root, base)
            backend.inject(name, archive.read_bytes(), "/tmp/project.tar.gz")
            if entitlement_path and entitlement_path.exists():
                backend.inject(name, entitlement_path.read_bytes(),
                               "/tmp/UnityEntitlementLicense.xml")
            if license_path and license_path.exists():
                backend.inject(name, license_path.read_bytes(), "/tmp/Unity_lic.ulf")
            code, output = backend.execute(name, guest_script(timeout),
                                           timeout=timeout + 180)
            parsed = wsl_guest.parse_guest(output, "unity")
            unity_exit = None
            zip_bytes = 0
            for line in output.splitlines():
                if line.startswith("UNITY_EXIT:"):
                    try:
                        unity_exit = int(line.split(":", 1)[1])
                    except ValueError:
                        unity_exit = None
                if line.startswith("ZIP_BYTES:"):
                    try:
                        zip_bytes = int(line.split(":", 1)[1])
                    except ValueError:
                        zip_bytes = 0
            build_ok = "BUILD_OK target=linux" in parsed["log"]
            record["verification"] = {
                "unity_exit": unity_exit,
                "build_ok": build_ok,
                "binary": "BINARY:yes" in output,
                "zip_bytes_reported": zip_bytes,
                "log_tail": parsed["log"][-4000:],
                "output_tail": output[-2000:] if not parsed["log"] else "",
            }
            record["guest"] = {
                "hostname": parsed["guest"].get("host"),
                "kernel": parsed["guest"].get("kernel"),
                "os": parsed["guest"].get("os"),
                "unity": parsed["guest"].get("unity"),
                "automount_disabled": parsed["guest"].get("automount") == "false",
            }
            record["project_archive"] = archive_info
            if zip_bytes > 0:
                data = backend.read_file(name, "/tmp/outpost-linux.zip")
                if data:
                    artifact_path.write_bytes(data)
                    record["artifact"] = {
                        "path": str(artifact_path),
                        "bytes": artifact_path.stat().st_size,
                        "sha256": _sha256(artifact_path),
                    }
            record["ok"] = bool(
                code == 0
                and unity_exit == 0
                and build_ok
                and record["artifact"]
                and record["artifact"]["bytes"] > 0
                and record["guest"].get("automount_disabled")
            )
            if not record["ok"]:
                record["error"] = "guest Unity build did not pass"
    except Exception as exc:  # noqa: BLE001
        record["error"] = str(exc)
    finally:
        record["finished_at"] = _utcnow()
        record["duration_seconds"] = round(time.time() - started, 2)
        (evidence_dir / "build.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        (project_dir / "wsl-unity-build" / "latest-linux.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        if not keep:
            try:
                backend.destroy(name, root)
            except Exception:  # noqa: BLE001
                pass
    return record


def latest_record(project_dir: str | Path, target: str = "linux") -> dict | None:
    path = Path(project_dir) / "wsl-unity-build" / f"latest-{target}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def run_checked(project_dir: str | Path, **kwargs) -> dict:
    record = run(project_dir, **kwargs)
    if not record.get("ok"):
        raise WslUnityBuildError(
            record.get("error") or "guest Unity build did not pass"
        )
    return record


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="WSL guest Unity Linux builder")
    parser.add_argument("--project", required=True)
    parser.add_argument("--base", default=DEFAULT_BASE)
    parser.add_argument("--entitlement", default=DEFAULT_ENTITLEMENT)
    parser.add_argument("--license", default=DEFAULT_LICENSE or None)
    parser.add_argument("--product", default=None,
                        help="product name; defaults to the project folder name")
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args(argv)
    record = run(args.project, base_image=args.base,
                 entitlement=args.entitlement, license_file=args.license,
                 keep=args.keep, product=args.product)
    print(json.dumps(record, indent=2))
    return 0 if record["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())