"""One builder for the clean-machine guest verification scripts.

WSL and Docker guests run the same protocol: unpack the artifact, locate its
executable, record ELF/ldd evidence, run the engine's headless smoke test, and
emit the GUEST / SMOKE / LOG / LDD marker blocks parsed by ``wsl_guest``.

The executable is taken from the build record's ``executable_entries`` when the
record has one, otherwise it is discovered by ELF magic. No product name is
hardcoded here.
"""

from __future__ import annotations

import shlex

ENGINES = ("unity", "godot", "bevy")
MODES = ("wsl", "docker")

# The headless invocation each engine understands. ``{smoke}`` is the smoke
# JSON path the engine writes; Unity reports through its log instead.
_RUN = {
    "unity": 'xvfb-run -a "./$EXE" -batchmode -nographics -quit -logFile /tmp/player.log',
    "godot": 'DEX_SMOKE_OUT={smoke} "./$EXE" --headless --quit',
    "bevy": '"./$EXE" --smoke-out {smoke}',
}


def executable_from_record(record: dict | None) -> str | None:
    """The artifact's executable member, as recorded by packaging.inspect_zip."""
    inspection = ((record or {}).get("artifact") or {}).get("inspection") or {}
    for entry in inspection.get("executable_entries") or ():
        name = str(entry).replace("\\", "/").rsplit("/", 1)[-1].strip()
        if name:
            return name
    return None


def _find_executable(engine: str, executable: str | None) -> str:
    lines = ['EXE=""']
    if executable:
        lines.append(f"EXE={shlex.quote(executable)}")
    elif engine == "godot":
        # Godot Linux templates export an ``*.x86_64`` binary.
        lines.append('EXE=$(ls *.x86_64 2>/dev/null | head -1)')
    lines.append('if [ -z "$EXE" ]; then')
    lines.append('  for f in *; do')
    # Shared libraries and Unity data folders are ELF too; skip them.
    lines.append('    case "$f" in *.so|*.so.*|*.data|*.pck) continue;; esac')
    lines.append('    [ -f "$f" ] || continue')
    lines.append(
        '    if [ "$(head -c 4 "$f" 2>/dev/null | od -An -tx1 | tr -d \' \\n\')" '
        '= "7f454c46" ]; then'
    )
    lines.append('      EXE="$f"')
    lines.append('      break')
    lines.append('    fi')
    lines.append('  done')
    lines.append('fi')
    lines.append('test -n "$EXE"')
    lines.append('test -f "$EXE"')
    return "\n".join(lines)


def build(engine: str = "unity", *, mode: str = "wsl", timeout: int = 60,
          executable: str | None = None) -> str:
    """Return the guest shell script for ``engine`` on ``mode``."""
    if engine not in ENGINES:
        raise ValueError(f"engine must be one of {', '.join(ENGINES)}")
    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    timeout = int(timeout)

    if mode == "wsl":
        prelude = """rm -rf /tmp/dexclean /tmp/player.log /tmp/ldd.txt
mkdir -p /tmp/dexclean
cd /tmp/dexclean
for mount in /mnt/c /mnt/d /mnt/e /mnt/f /mnt/g; do
  umount "$mount" 2>/dev/null || umount -l "$mount" 2>/dev/null || true
done
unzip -q /tmp/outpost.zip"""
    else:
        prelude = """cd /tmp/dexbundle
unzip -q *.zip"""
    smoke_entry = f"{engine}-smoke.json"
    smoke_path = f'"$PWD/{smoke_entry}"'

    run = _RUN[engine].replace("{smoke}", smoke_path)

    guest_lines = [
        "echo GUEST_BEGIN",
        "echo HOST:$(hostname)",
        "echo KERNEL:$(uname -srm)",
        'echo OS:$(. /etc/os-release && echo "$PRETTY_NAME")',
        "echo PACKAGES:$(dpkg -l 2>/dev/null | wc -l)",
        "echo ROOT_FREE_KB:$(df -Pk / | awk 'NR==2 {print $4}')",
        "if mountpoint -q /mnt/c 2>/dev/null; then echo AUTOMOUNT:true; "
        "else echo AUTOMOUNT:false; fi",
    ]
    if mode == "wsl":
        guest_lines.append(
            "echo WSL_CONF:$(tr '\\n' ';' < /etc/wsl.conf 2>/dev/null || true)"
        )
    else:
        guest_lines.append(
            "echo NETWORK:$(ip -o link show 2>/dev/null | grep -v ' lo ' | wc -l)"
        )
    guest_lines.append("echo GUEST_END")

    blocks = [
        "set -e",
        prelude,
        _find_executable(engine, executable),
        "chmod +x \"$EXE\"",
        "echo ARTIFACT_OK",
        'file "$EXE"',
        "set +e",
        'readelf -h "$EXE" 2>/dev/null | grep -E \'Class|Machine|Type\'',
        "set -e",
        "set +e",
        'ldd "$EXE" >/tmp/ldd.txt 2>&1',
        "echo LDD_EXIT:$?",
        "set -e",
        "set +e",
        f"timeout -k 5 {timeout} {run}",
        "echo RUN_EXIT:$?",
        "set -e",
        "\n".join(guest_lines),
    ]
    if engine in ("godot", "bevy"):
        blocks.extend([
            "echo SMOKE_BEGIN",
            f"cat {smoke_entry.format(engine=engine)} 2>/dev/null || true",
            "echo SMOKE_END",
        ])
    blocks.extend([
        "echo LOG_BEGIN",
        "cat /tmp/player.log 2>/dev/null || true",
        "echo LOG_END",
        "echo LDD_BEGIN",
        "cat /tmp/ldd.txt 2>/dev/null || true",
        "echo LDD_END",
    ])
    return "\n".join(blocks) + "\n"
