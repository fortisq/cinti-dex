# CLI Reference — Cinti DEX

```
python DEX/server/cli.py <command> [options]
```

## Commands

**scan** — Run a DEX scan of the USB assets folder.
```
python DEX/server/cli.py scan
```

**list** — List indexed assets.
```
python DEX/server/cli.py list
python DEX/server/cli.py list --category 3d
python DEX/server/cli.py list --source Synty --search dungeon
python DEX/server/cli.py list --limit 20
```

**get** — Get asset details by ID.
```
python DEX/server/cli.py get 42
```

**prompt** — Generate an AI placement prompt.
```
python DEX/server/cli.py prompt 42 --project unity
python DEX/server/cli.py prompt --batch 1,2,3 --project unreal
```

**add** — Manually add an asset (file must already be on the USB).
```
python DEX/server/cli.py add --file "Assets/Synty/Pack/models/door.fbx" --category 3d --source Synty --pack "Dungeon Pack"
```
