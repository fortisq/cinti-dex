"""What went wrong with the coder's code, in words a model can act on.

Turns compiler logs, crash output and script errors into a short report: only
the errors in the game's own code, the lines they point at, and what such a
message usually means on this engine version.
"""

from __future__ import annotations

import re
from pathlib import Path

# (pattern in the message, advice). Every line about Bevy was checked on 0.20.1.
RUST_HINTS: tuple[tuple[str, str], ...] = (
    (r"\bEvent(Reader|Writer)\b|\badd_event\b|\bsend_event\b",
     "Buffered events are called messages: `#[derive(Message)]`, `app.add_message::<T>()`, "
     "`MessageReader<T>` / `MessageWriter<T>`, `.write(..)`."),
    (r"\b(Pbr|Camera3d|Camera2d|Node|Text|Button|Scene|Spatial|DirectionalLight|PointLight|"
     r"MaterialMesh|Transform|Visibility|Audio)Bundle\b",
     "There are no bundles: spawn a tuple of components, for example "
     "`(Mesh3d(mesh), MeshMaterial3d(material), Transform::from_xyz(..))` or `(Node { .. }, "
     "BackgroundColor(..))`."),
    (r"unresolved import `bevy::|could not find `\w+` in `bevy`",
     "Remove that import first: `use bevy::prelude::*;` has nearly everything, also `With`, "
     "`Without`, `Or`, `Changed`, `Added`, `Vec3`, `Ray3d` and `InfinitePlane3d`."),
    (r"found `Dir3`", "`*direction` turns a `Dir3` into a `Vec3`."),
    (r"found (?:enum )?`Option<_>`", "That function returns a Result: use `let Ok(x) = .. else`."),
    (r"can't compare `&",
     "Query items are references. In a loop write `*side != Side::Mine`; inside `filter(|(_, side)| "
     "..)` they are references to references: `**side`."),
    (r"`Style`", "`Style` is now `Node`."),
    (r"\bdespawn_(recursive|descendants)\b",
     "`despawn()` already removes the children; `despawn_children()` removes only them."),
    (r"\bdelta_seconds\b|\belapsed_seconds\b", "Use `time.delta_secs()` / `time.elapsed_secs()`."),
    (r"no (?:method|function)[^\n]*`(get_single|get_single_mut)`",
     "Use `query.single()` / `query.single_mut()`; both return a Result."),
    (r"`rgba?`[^\n]*`(?:bevy::prelude::)?Color`|Color::rgba?\b",
     "Use `Color::srgb(..)` / `Color::srgba(..)`."),
    (r"\bStateScoped\b", "Use `DespawnOnExit(Phase::X)`."),
    (r"\bshadows_enabled\b", "The field is `shadow_maps_enabled`."),
    (r"\bScalingMode\b", "`use bevy::camera::ScalingMode;`"),
    (r"\bSceneRoot\b", "Use the host's `spawn_model(&mut commands, role, transform)`."),
    (r"\bAmbientLight\b", "The resource for the whole world is `GlobalAmbientLight`; "
     "`AmbientLight` is a component of a camera."),
    (r"expected `FontSize`", "Write `FontSize::Px(22.0)`."),
    (r"`BorderRadius`[^\n]*(?:Component|Bundle)", "`border_radius` is a field of `Node`."),
    (r"`(?:rand|rand_chacha|noise|bevy_rand)`",
     "Only `bevy` and `serde_json` exist; write a small random number generator yourself."),
    (r"valid system configuration|IntoScheduleConfigs|IntoSystem\b|SystemParamFunction",
     "This means one of these: a parameter that is not a system parameter (for example `&Query` "
     "or a plain value), more than 16 parameters, more than 20 systems in one tuple, a function "
     "that is called instead of named, or `.chain()` / `.run_if()` in the wrong place."),
    (r"is not a `Bundle`|the trait `Bundle`",
     "Everything in a spawned tuple must be a component (`#[derive(Component)]`) and a tuple holds "
     "at most 15; nest tuples for more. An Option is not a component: insert it with `if let`."),
    (r"E0(499|502|505|506|596|597|716)\]",
     "Borrowing: copy what you need out first (`let place = transform.translation;`), or collect "
     "entities and values into a Vec in a first loop and change things in a second one."),
    (r"E0583\]|file not found for module",
     "Every `mod name;` in src/game.rs needs a file src/game/name.rs in your reply or already "
     "there. Files in src/game/ do not declare modules of their own."),
    (r"E0603\]", "Items other files use must be `pub`, also the fields of a struct."),
    (r"E0(432|433|425)\][^\0]*?super::super|unresolved import `super::",
     "In src/game/x.rs `super::` is the game module; host items are `crate::Name`."),
)
CRASH_HINTS: tuple[tuple[str, str], ...] = (
    (r"B0001",
     "Two parameters of that system reach the same component and one is mutable. Give the "
     "queries filters that exclude each other (`Without<Enemy>` on one, `With<Enemy>` on the "
     "other), or use one query, or a ParamSet. `Query<&mut Transform, With<DexCamera>>` next to "
     "`Query<&Transform, With<Unit>>` also needs `Without<DexCamera>` on the second."),
    (r"B0002|conflicts with a previous Res", "The same resource is asked for twice in one system, "
     "once mutable. Ask for it once. `MessageReader<T>` and `MessageWriter<T>` of the same type in "
     "one system are such a case: split the system."),
    (r"Resource does not exist",
     "Add `app.init_resource::<T>()` or `app.insert_resource(..)` in the plugin. A resource "
     "inserted by a Startup system is missing for systems that run before it."),
    (r"has duplicate components",
     "One spawned or inserted tuple holds the same component twice (the message lists its parts, "
     "for example two `Node`s). A helper function may already bring it. Keep one; "
     "`Node { top: px(16), ..panel() }` adds to the node a helper returns."),
    (r"Message not initialized", "Add `app.add_message::<T>()` in the plugin."),
    (r"Entity despawned|is invalid; its index",
     "A command was used on an entity that is already gone. Use `try_insert`, `try_remove` and "
     "`try_despawn`, and look an entity up with `query.get(entity)` before using it."),
    (r"No entities fit the query|Multiple entities fit",
     "A system returned the error of `single()` with `?`. Use `let Ok(x) = query.single() else "
     "{ return };`."),
    (r"index out of bounds", "Use `.get(i)` or check the length first."),
    (r"on a `None` value|on an `Err` value", "Replace `unwrap()` / `expect()` with `let .. else`."),
    (r"divide by zero|remainder with a divisor of zero", "Check the divisor, or use `.max(1)`."),
    (r"must be normalized|is_normalized|must be finite|is_finite",
     "A direction of length zero was used. Use `normalize_or_zero()`, `Dir3::new(..)` with "
     "`let Ok`, and skip when two points are the same."),
    (r"min > max|assertion failed: min <= max", "The limits of a `clamp` are the wrong way round."),
    (r"[Ss]tack overflow|overflowed its stack", "A function calls itself without an end."),
)


def hints(table: tuple[tuple[str, str], ...], message: str, limit: int = 6) -> str:
    """The advice that fits a message, as a block to put below it."""
    found = [advice for pattern, advice in table if re.search(pattern, message)][:limit]
    return "\n\nWhat this usually means:\n" + "\n".join(f"- {line}" for line in found) if found else ""


def strip_code(engine: str, text: str) -> str:
    """Source without comments and string contents, so words in them are fine."""
    if engine == "bevy":
        pattern = (r'//[^\n]*|/\*.*?\*/|\bb?r(#*)".*?"\1|"(?:\\.|[^"\\])*"'
                   r"|'(?:\\.|[^'\\\n])'")
    else:
        pattern = r'""".*?"""|#[^\n]*|"(?:\\.|[^"\\\n])*"|' + r"'(?:\\.|[^'\\\n])*'"
    return re.sub(pattern, " ", text, flags=re.S)


def rust_errors(log: str, limit: int = 9000) -> str:
    """Only the error blocks of a cargo log; warnings are noise to the model.

    Every different error is shown in full before a second one of the same kind.
    What does not fit is listed with its place, so nothing that is wrong is left out.
    """
    blocks = re.split(r"\n(?=(?:error|warning)(?:\[|:))", "\n" + _plain(log))
    errors = [b.strip() for b in blocks if re.match(r"\s*error(\[|:)", b)]
    errors = [b for b in errors if not re.match(r"error: (could not compile|aborting due)", b)] \
        or errors
    errors = list(dict.fromkeys(errors))

    def label(block: str) -> str:
        """What rustc writes next to the place itself."""
        found = re.search(r"\^+ (.+)", block)
        return found[1].strip() if found else ""

    kinds = [(block.partition("\n")[0], label(block)) for block in errors]
    first = [n for n, kind in enumerate(kinds) if kind not in kinds[:n]]
    chosen, size = set(), 0
    for number in first + [n for n in range(len(errors)) if n not in first]:
        if not chosen or size + len(errors[number]) <= limit * 3 // 4:
            chosen.add(number)
            size += len(errors[number]) + 2
    text = "\n\n".join(errors[n] for n in sorted(chosen))
    rest = []
    for number, (title, detail) in enumerate(kinds):
        if number not in chosen:
            place = re.search(r"-->\s*(\S+)", errors[number])
            rest.append(title + (f" at {place[1]}" if place else "")
                        + (f" ({detail})" if detail else ""))
    if rest:
        text += "\n\nAlso:\n" + "\n".join(rest)
    return text[:limit]


def _plain(text: str) -> str:
    """Without colour codes, Windows line ends and where this PC keeps its crates."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", text).replace("\r\n", "\n")
    return re.sub(r"[A-Za-z]:[^\s:]*?[\\/]registry[\\/]src[\\/][^\\/]+[\\/]", "", text)


# A borrowed component in a query: its name, and whether it is changed.
_BORROWED = re.compile(r"&\s*(?:'\w+\s+)?(mut\s+)?([\w:]+)")


def conflicts(files: dict[str, str]) -> list[str]:
    """Bevy systems that ask twice for the same data, once to change it.

    Bevy ends such a program at the start and may not say which system it was.
    This follows its rule for plain queries, resources and messages, which is
    good enough to name suspects.
    """
    found = []
    for name, text in files.items():
        code = strip_code("bevy", text)
        for match in re.finditer(r"\bfn\s+(\w+)\s*(?:<[^>(]*>)?\s*\(", code):
            queries, borrowed = [], []
            for parameter in _split(code[match.end():]):
                kind = re.search(r":\s*(?:\w+::)*(\w+)\s*<(.*)>\s*$", parameter, re.S)
                if not kind:
                    continue
                inside = [part for part in _split(kind[2] + ")") if not part.startswith("'")]
                label = " ".join(parameter.split()).removeprefix("mut ").split(":")[0]
                if kind[1] == "Query" and inside:
                    uses = [(bool(m), c.rsplit("::", 1)[-1]) for m, c in _BORROWED.findall(inside[0])]
                    needed = re.sub(r"\bOption\s*<[^<>]*>", "", inside[0])
                    filters = re.sub(r"\bOr\s*<\s*\(.*?\)\s*>", "", " ".join(inside), flags=re.S)
                    queries.append((label, {c for m, c in uses if m}, {c for _m, c in uses},
                                    {c.rsplit("::", 1)[-1] for _m, c in _BORROWED.findall(needed)}
                                    | set(re.findall(r"\bWith\s*<\s*(\w+)", filters)),
                                    set(re.findall(r"\bWithout\s*<\s*(\w+)", filters))))
                elif kind[1] in ("Res", "ResMut", "MessageReader", "MessageWriter") and inside:
                    group = "message" if kind[1].startswith("Message") else "resource"
                    borrowed.append((label, group + " " + inside[-1].strip(),
                                     kind[1] in ("ResMut", "MessageWriter")))
            for index, (first, writes, all_, has, lacks) in enumerate(queries):
                for second, writes_2, all_2, has_2, lacks_2 in queries[index + 1:]:
                    shared = (writes & all_2) | (writes_2 & all_)
                    if shared and not (lacks & has_2 or lacks_2 & has):
                        found.append(f"- `{match[1]}` in {name}: `{first}` and `{second}` both reach "
                                     f"{', '.join(sorted(shared))}")
            for index, (first, what, changes) in enumerate(borrowed):
                for second, what_2, changes_2 in borrowed[index + 1:]:
                    if what == what_2 and (changes or changes_2):
                        found.append(f"- `{match[1]}` in {name}: `{first}` and `{second}` both use "
                                     f"the {what}")
    return found


def _split(text: str) -> list[str]:
    """The parts between commas, up to the bracket that closes the text."""
    parts, depth, start = [], 0, 0
    for index, char in enumerate(text):
        if char in "<([{":
            depth += 1
        elif char in ">)]}" and depth:
            depth -= 1
        elif char in ",)" and not depth:
            parts.append(text[start:index].strip())
            start = index + 1
            if char == ")":
                break
    return [part for part in parts if part]


def suspects(root: Path) -> str:
    """conflicts() for the game code on disk, one line each."""
    paths = [root / "src" / "game.rs", *sorted((root / "src" / "game").glob("*.rs"))]
    return "\n".join(conflicts({path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
                                for path in paths if path.is_file()}))


def crash_report(output: str, root: Path, limit: int = 5000) -> str:
    """The panic in a Bevy game's output, with the game code it points at."""
    text = _plain(output)
    first = re.search(r"(?m)^.*panicked at ", text)
    text = text[first.start():] if first else text[-limit:]
    text = re.sub(r"(?m)^note: run with `RUST_BACKTRACE.*\n?", "", text)
    text = text[:limit].strip()
    for path, line in dict.fromkeys(re.findall(r"(src[\\/]game[\w\\/]*\.rs):(\d+)", text)):
        excerpt = _excerpt(root / path.replace("\\", "/"), int(line))
        if excerpt:
            text += f"\n\n{path} around line {line}:\n{excerpt}"
    named = suspects(root) if re.search(r"B000[12]", text) else ""
    if named:
        text += "\n\nSystems that look like it:\n" + named
    elif re.search(r"system `?<Enable the debug feature", text):
        text += ("\n\nBevy did not record the name of the system in this build. Look first at the "
                 "systems, resources and messages you added or changed last.")
    return text + hints(CRASH_HINTS, text)


def _excerpt(path: Path, line: int, around: int = 4) -> str:
    try:
        lines = path.read_text(encoding="utf-8").split("\n")
    except OSError:
        return ""
    start = max(0, line - 1 - around)
    return "\n".join(f"{number:5} {'>' if number == line else ' '} {text}"
                     for number, text in enumerate(lines[start:line + around], start + 1))


def godot_errors(log: str, limit: int = 6000) -> str:
    """Error entries that point at the game code, each with its stack lines."""
    lines = log.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    index = 0
    while index < len(lines):
        if re.match(r"\s*(SCRIPT ERROR|USER ERROR|ERROR|Parse Error)", lines[index]):
            block = [lines[index]]
            while (index + 1 < len(lines) and re.match(r"\s+\S", lines[index + 1])
                   and "ERROR" not in lines[index + 1]):
                index += 1
                block.append(lines[index])
            text = "\n".join(block)
            if "res://game/" in text and text not in out:
                out.append(text)
        index += 1
    return "\n".join(out)[:limit]


def godot_source(errors: str, root: Path, limit: int = 6) -> str:
    """The game code around every place the errors name."""
    places = list(dict.fromkeys(re.findall(r"res://(game/[\w/]+\.gd):(\d+)", errors)))[:limit]
    return "".join(f"\n\n{path} around line {line}:\n{excerpt}" for path, line in places
                   if (excerpt := _excerpt(root / path, int(line))))
