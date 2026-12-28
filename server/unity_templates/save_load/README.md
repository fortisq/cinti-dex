# Save and load module

Vendored into the Unity adapter as the `save-load` gameplay module.

- Upstream: https://github.com/shapedbyrainstudios/save-load-system
- Module id: `MOD-shapedbyrainstudios-save-load-system`
- Capability: `save-load`
- Licence: MIT (see `LICENSE.md`)
- Fetched: 2026-12-01
- Files used: `DataPersistenceManager.cs`, `FileDataHandler.cs`,
  `IDataPersistence.cs`, `GameData.cs`, `AttributesData.cs`,
  `SerializableDictionary.cs`

DEX changes:

- `DataPersistenceManager` defaults to `outpost7-save.json` and the `default`
  profile so the first save works.
- `FileDataHandler.LoadAllProfiles` returns an empty map when the save directory
  does not exist.
- `GameData` adds the pilot's health, quest, enemy-health and enemy-dead fields.
- `GameBootstrap` implements `IDataPersistence` and stores a pending load until
  the player object exists.