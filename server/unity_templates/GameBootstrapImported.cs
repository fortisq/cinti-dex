using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

#if UNITY_WEBGL && !UNITY_EDITOR
using System.Runtime.InteropServices;
#endif

public class GameBootstrap : MonoBehaviour, IDataPersistence
{
    static readonly string[][] TextureMap = new string[][] {
__TEXTURE_MAP__
    };
    [Serializable]
    class LegacySaveData
    {
        public float px;
        public float py;
        public float pz;
        public int health;
        public int quest;
    }

    [Serializable]
    class AnchorData
    {
        public string role;
        public string name;
        public float[] position;
        public float rotation_y;
        public float scale;
    }

    [Serializable]
    class FireLightData
    {
        public float[] position;
        public float[] color;
        public float intensity;
        public float range;
    }

    [Serializable]
    class LightingData
    {
        public float[] sun_rotation;
        public float sun_intensity;
        public float[] ambient;
        public float[] background;
        public float fog_density;
        public float[] fill_rotation;
        public float fill_intensity;
        public float[] fill_color;
        public FireLightData fire;
    }

    [Serializable]
    class PathData
    {
        public float width;
        public float from_z;
        public float to_z;
        public float[] tint;
    }

    [Serializable]
    class CompositionData
    {
        public string schema;
        public string layout;
        public bool authored;
        public AnchorData[] anchors;
        public LightingData lighting;
        public PathData path;
    }

    [Serializable]
    class Diagnostics
    {
        public float x;
        public float z;
        public int health;
        public int enemyHealth;
        public int quest;
        public bool enemyDead;
        public int attacks;
        public bool animator;
    }

    [Serializable]
    class PilotActor
    {
        public float x;
        public float y;
        public float z;
        public int health;
        public bool visible;
        public bool dead;
    }

    [Serializable]
    class PilotActions
    {
        public string approach;
        public string interact;
        public string attack;
        public string retreat;
        public string wait;
        public string select;
        public string save;
        public string load;
    }

    [Serializable]
    class PilotState
    {
        public string game;
        public string objective;
        public int quest;
        public int crates_remaining;
        public int attacks;
        public PilotActor player;
        public PilotActor enemy;
        public float distance_to_objective;
        public float distance_to_enemy;
        public PilotActions actions;
        public bool rts_selection_available;
        public int rts_selected;
        public RtsSelectionProbe.UnitSnapshot[] rts_units;
        public bool save_load_available;
        public bool save_has_data;
        public string save_profile;
    }

    GameObject player;
    GameObject enemy;
    GameObject cameraGo;
    GameObject[] crates = new GameObject[0];
    Texture2D atlas;
    Texture2D groundTexture;
    readonly Dictionary<string, Texture2D> textureLookup = new Dictionary<string, Texture2D>();
    AudioClip swingClip;
    AudioClip hitClip;
    AudioClip clickClip;
    AudioClip windClip;
    AudioSource sfxSource;
    Animation playerAnim;
    Animation enemyAnim;
    AnimationClip playerIdle;
    AnimationClip playerWalk;
    AnimationClip playerRun;
    AnimationClip playerAttack;
    AnimationClip enemyIdle;
    AnimationClip enemyWalk;
    AnimationClip enemyAttack;
    OutpostAnimatorConfig animatorConfig;
    Animator playerAnimator;
    Animator enemyAnimator;
    float playerAttackUntil = 0f;
    float enemyAttackUntil = 0f;
    int health = 100;
    int enemyHealth = 60;
    int quest = 0;
    bool enemyDead = false;
    float enemyCooldown = 0f;
    string message = "";
    float messageUntil = 0f;
    int attackCount = 0;
    float diagnosticsTimer = 0f;
    RtsSelectionProbe rtsProbe;
    GameData pendingSaveData;
    Vector3 pilotDirection = Vector3.zero;
    float pilotDirectionUntil = 0f;
    Vector3 pilotGoal = Vector3.zero;
    float pilotGoalUntil = 0f;
    float pilotStopDistance = 0f;
    bool pilotAttack = false;
    bool pilotInteract = false;

#if UNITY_WEBGL && !UNITY_EDITOR
    [DllImport("__Internal")]
    static extern void DEX_PublishState(string json);
#endif
    Light fireLight;
    float fireBaseIntensity = 2.4f;
    Vector3 questBoardPosition = new Vector3(0f, 0f, 6.4f);
    Vector3 playerSpawnPosition = new Vector3(0f, 0f, -9f);
    string screenshotPath;
    string screenshotMode = "final";
    string sequenceDir;
    string sequenceCaptureMode = "render";
    int sequenceCount = 6;
    float sequenceFps = 4f;
    bool sequenceMode;
    readonly List<GameObject> crateList = new List<GameObject>();
    static readonly Vector3 CameraOffset = new Vector3(0f, 4.2f, -7.5f);

    static GameObject LoadModel(string resource)
    {
        if (string.IsNullOrEmpty(resource)) return null;
        return Resources.Load<GameObject>(resource);
    }

    static Texture2D LoadTexture(string resource)
    {
        if (string.IsNullOrEmpty(resource)) return null;
        return Resources.Load<Texture2D>(resource);
    }

    static AudioClip LoadAudio(string resource)
    {
        if (string.IsNullOrEmpty(resource)) return null;
        return Resources.Load<AudioClip>(resource);
    }

    static AnimationClip FindClip(AnimationClip[] clips, params string[] tokens)
    {
        foreach (string token in tokens)
        {
            string lowerToken = token.ToLowerInvariant();
            foreach (AnimationClip clip in clips)
            {
                if (clip != null && clip.name.ToLowerInvariant().Contains(lowerToken))
                {
                    return clip;
                }
            }
        }
        return null;
    }

    static void PlayAnim(Animation anim, AnimationClip clip, float fade = 0.15f)
    {
        if (anim == null || clip == null) return;
        if (!anim.IsPlaying(clip.name))
        {
            anim.CrossFade(clip.name, fade);
        }
    }

    void SetupCharacterAnimation(GameObject go, bool isPlayer)
    {
        RuntimeAnimatorController controller = animatorConfig == null ? null :
            (isPlayer ? animatorConfig.playerController : animatorConfig.enemyController);
        if (animatorConfig != null && controller != null)
        {
            Animator animator = go.GetComponent<Animator>();
            if (animator == null) animator = go.AddComponent<Animator>();
            animator.runtimeAnimatorController = controller;
            Avatar avatar = isPlayer ? animatorConfig.playerAvatar : animatorConfig.enemyAvatar;
            if (avatar != null) animator.avatar = avatar;
            animator.applyRootMotion = false;
            if (isPlayer) playerAnimator = animator;
            else enemyAnimator = animator;
            Debug.Log("ANIMATOR_RUNTIME " + go.name + " avatar=" + (avatar != null));
            return;
        }

        AnimationClip[] clips = Resources.LoadAll<AnimationClip>("Outpost/Animations");
        if (clips == null || clips.Length == 0) return;
        Animation anim = go.GetComponent<Animation>();
        if (anim == null) anim = go.AddComponent<Animation>();
        foreach (AnimationClip clip in clips)
        {
            if (clip == null) continue;
            clip.wrapMode = WrapMode.Loop;
            if (anim.GetClip(clip.name) == null) anim.AddClip(clip, clip.name);
        }
        AnimationClip idle = FindClip(clips, "idle_standing", "idle");
        AnimationClip walk = FindClip(clips, "walk");
        AnimationClip run = FindClip(clips, "run");
        AnimationClip attack = FindClip(clips, "attack_lightcombo01a", "attack");
        if (attack != null) attack.wrapMode = WrapMode.Once;
        if (isPlayer)
        {
            playerAnim = anim;
            playerIdle = idle;
            playerWalk = walk;
            playerRun = run;
            playerAttack = attack;
        }
        else
        {
            enemyAnim = anim;
            enemyIdle = idle;
            enemyWalk = walk;
            enemyAttack = attack;
        }
        PlayAnim(anim, idle, 0f);
    }

    void SetCharacterMotion(bool isPlayer, bool moving, bool running)
    {
        Animator animator = isPlayer ? playerAnimator : enemyAnimator;
        if (animator != null)
        {
            float speed = moving ? (running ? 2f : 1f) : 0f;
            animator.SetFloat("Speed", speed);
            animator.SetBool("Moving", moving);
            animator.SetBool("Running", running);
            return;
        }
        Animation anim = isPlayer ? playerAnim : enemyAnim;
        AnimationClip idle = isPlayer ? playerIdle : enemyIdle;
        AnimationClip walk = isPlayer ? playerWalk : enemyWalk;
        AnimationClip run = isPlayer ? playerRun : null;
        if (moving) PlayAnim(anim, running && run != null ? run : walk);
        else PlayAnim(anim, idle, 0.2f);
    }

    void TriggerCharacterAttack(bool isPlayer)
    {
        Animator animator = isPlayer ? playerAnimator : enemyAnimator;
        if (animator != null)
        {
            animator.SetTrigger("Attack");
            return;
        }
        PlayAnim(isPlayer ? playerAnim : enemyAnim,
                 isPlayer ? playerAttack : enemyAttack, 0.05f);
    }

    static Material MakeMaterial(Texture2D texture, Color tint)
    {
        Shader shader = Shader.Find("Standard");
        if (shader == null) shader = Shader.Find("Universal Render Pipeline/Lit");
        if (shader == null) shader = Shader.Find("Sprites/Default");
        Material material = new Material(shader);
        if (texture != null) material.mainTexture = texture;
        material.color = tint;
        return material;
    }

    Texture2D LoadTextureCached(string resource)
    {
        if (string.IsNullOrEmpty(resource)) return null;
        if (textureLookup.TryGetValue(resource, out Texture2D cached)) return cached;
        Texture2D loaded = Resources.Load<Texture2D>(resource);
        if (loaded != null) textureLookup[resource] = loaded;
        return loaded;
    }

    Texture2D TextureForMaterial(string materialName)
    {
        string lower = (materialName ?? "").ToLowerInvariant();
        for (int i = 0; i < TextureMap.Length; i++)
        {
            string key = TextureMap[i][0];
            if (!string.IsNullOrEmpty(key) && lower.Contains(key))
            {
                Texture2D matched = LoadTextureCached(TextureMap[i][1]);
                if (matched != null) return matched;
            }
        }
        return atlas;
    }

    void ApplyMaterial(GameObject go, Color tint)
    {
        if (go == null) return;
        foreach (Renderer renderer in go.GetComponentsInChildren<Renderer>())
        {
            string materialName = renderer.sharedMaterial != null ? renderer.sharedMaterial.name : "";
            renderer.material = MakeMaterial(TextureForMaterial(materialName), tint);
        }
    }

    GameObject SpawnModel(string resource, string fallbackName, Vector3 position,
                          Quaternion rotation, Vector3 scale, Color tint,
                          bool logMissing = true)
    {
        GameObject prefab = LoadModel(resource);
        GameObject instance;
        if (prefab != null)
        {
            instance = Instantiate(prefab, position, rotation);
            instance.name = fallbackName;
            instance.transform.localScale = scale;
            ApplyMaterial(instance, tint);
        }
        else
        {
            instance = new GameObject(fallbackName);
            instance.transform.position = position;
            instance.transform.rotation = rotation;
            instance.transform.localScale = scale;
            if (logMissing)
            {
                Debug.LogError("Missing imported model for " + fallbackName);
            }
        }
        return instance;
    }

    static Vector3 ToVector3(float[] values, Vector3 fallback)
    {
        if (values == null || values.Length < 3) return fallback;
        return new Vector3(values[0], values[1], values[2]);
    }

    static Color ToColor(float[] values, Color fallback)
    {
        if (values == null || values.Length < 3) return fallback;
        return new Color(values[0], values[1], values[2], 1f);
    }

    static CompositionData LoadComposition()
    {
        TextAsset asset = Resources.Load<TextAsset>("Outpost/composition");
        if (asset == null) return null;
        try
        {
            return JsonUtility.FromJson<CompositionData>(asset.text);
        }
        catch (Exception error)
        {
            Debug.LogError("Invalid authored composition: " + error.Message);
            return null;
        }
    }

    static string ResourceForRole(string role)
    {
        switch ((role ?? "").ToLowerInvariant())
        {
            case "player": return "__PLAYER_RES__";
            case "enemy": return "__ENEMY_RES__";
            case "banner": return "__BANNER_RES__";
            case "crate": return "__CRATE_RES__";
            case "tree": return "__TREE_RES__";
            case "rock": return "__ROCK_RES__";
            default: return "";
        }
    }

    static AnchorData Anchor(string role, string name, float x, float z,
                             float rotationY = 0f, float scale = 1f)
    {
        return new AnchorData
        {
            role = role,
            name = name,
            position = new float[] { x, 0f, z },
            rotation_y = rotationY,
            scale = scale,
        };
    }

    static AnchorData[] FallbackAnchors()
    {
        var anchors = new List<AnchorData>
        {
            Anchor("player", "Player", 0f, -2f, 180f),
            Anchor("enemy", "Enemy", 4f, 5f, 180f),
            Anchor("banner", "OutpostBanner", 0f, 10f),
        };
        for (int i = 0; i < 3; i++)
            anchors.Add(Anchor("crate", "SupplyCrate" + i, -4f + i * 2.2f, 3f + i * 1.5f, i * 35f));
        for (int i = 0; i < 8; i++)
        {
            float angle = i * Mathf.PI * 2f / 8f;
            anchors.Add(Anchor("tree", "Pine" + i, Mathf.Cos(angle) * 18f,
                               Mathf.Sin(angle) * 18f, i * 47f));
        }
        for (int i = 0; i < 4; i++)
            anchors.Add(Anchor("rock", "Rock" + i, -10f + i * 6f, -9f, i * 60f));
        return anchors.ToArray();
    }

    void BuildGround()
    {
        var ground = new GameObject("Ground");
        ground.transform.position = Vector3.zero;
        var filter = ground.AddComponent<MeshFilter>();
        var renderer = ground.AddComponent<MeshRenderer>();
        var mesh = new Mesh();
        float half = 26f;
        float repeat = 8.5f;
        mesh.vertices = new Vector3[]
        {
            new Vector3(-half, 0f, -half),
            new Vector3(-half, 0f, half),
            new Vector3(half, 0f, half),
            new Vector3(half, 0f, -half)
        };
        mesh.uv = new Vector2[]
        {
            new Vector2(0f, 0f), new Vector2(0f, repeat),
            new Vector2(repeat, repeat), new Vector2(repeat, 0f)
        };
        mesh.triangles = new int[] { 0, 1, 2, 0, 2, 3 };
        mesh.RecalculateNormals();
        filter.mesh = mesh;
        renderer.material = MakeMaterial(groundTexture, Color.white);
        var collider = ground.AddComponent<MeshCollider>();
        collider.sharedMesh = mesh;
    }

    void BuildPath(PathData path)
    {
        if (path == null || groundTexture == null) return;
        var go = new GameObject("AuthoredPath");
        var filter = go.AddComponent<MeshFilter>();
        var renderer = go.AddComponent<MeshRenderer>();
        float halfWidth = Mathf.Max(0.5f, path.width * 0.5f);
        float z0 = path.from_z;
        float z1 = path.to_z;
        var mesh = new Mesh();
        mesh.vertices = new Vector3[]
        {
            new Vector3(-halfWidth, 0.01f, z0),
            new Vector3(halfWidth, 0.01f, z0),
            new Vector3(halfWidth, 0.01f, z1),
            new Vector3(-halfWidth, 0.01f, z1)
        };
        float repeats = Mathf.Max(1f, (z1 - z0) / 2f);
        mesh.uv = new Vector2[]
        {
            new Vector2(0f, 0f), new Vector2(1f, 0f),
            new Vector2(1f, repeats), new Vector2(0f, repeats)
        };
        mesh.triangles = new int[] { 0, 3, 2, 0, 2, 1 };
        mesh.RecalculateNormals();
        filter.mesh = mesh;
        renderer.material = MakeMaterial(groundTexture, ToColor(path.tint, Color.white));
    }

    static Mesh UnitCubeMesh()
    {
        Vector3[] vertices =
        {
            new Vector3(-0.5f, -0.5f, -0.5f),
            new Vector3(0.5f, -0.5f, -0.5f),
            new Vector3(0.5f, 0.5f, -0.5f),
            new Vector3(-0.5f, 0.5f, -0.5f),
            new Vector3(-0.5f, -0.5f, 0.5f),
            new Vector3(0.5f, -0.5f, 0.5f),
            new Vector3(0.5f, 0.5f, 0.5f),
            new Vector3(-0.5f, 0.5f, 0.5f),
        };
        int[] triangles =
        {
            0, 1, 2, 0, 2, 3, 4, 6, 5, 4, 7, 6,
            4, 5, 1, 4, 1, 0, 3, 2, 6, 3, 6, 7,
            1, 5, 6, 1, 6, 2, 4, 0, 3, 4, 3, 7,
        };
        Mesh mesh = new Mesh();
        mesh.name = "DexUnitCube";
        mesh.vertices = vertices;
        mesh.triangles = triangles;
        mesh.RecalculateNormals();
        mesh.RecalculateBounds();
        return mesh;
    }

    void BuildFallbackBanner(GameObject root)
    {
        Mesh cube = UnitCubeMesh();
        GameObject pole = new GameObject("BannerPole");
        pole.transform.SetParent(root.transform, false);
        pole.transform.localPosition = new Vector3(0f, 1.5f, 0f);
        pole.transform.localScale = new Vector3(0.12f, 3f, 0.12f);
        pole.AddComponent<MeshFilter>().sharedMesh = cube;
        pole.AddComponent<MeshRenderer>().material =
            MakeMaterial(atlas, new Color(0.42f, 0.30f, 0.16f));

        GameObject cloth = new GameObject("BannerCloth");
        cloth.transform.SetParent(root.transform, false);
        cloth.transform.localPosition = new Vector3(0.55f, 2.15f, 0f);
        cloth.transform.localScale = new Vector3(1.1f, 0.8f, 0.03f);
        cloth.AddComponent<MeshFilter>().sharedMesh = cube;
        cloth.AddComponent<MeshRenderer>().material =
            MakeMaterial(atlas, new Color(0.72f, 0.18f, 0.16f));
    }

    void SpawnAnchor(AnchorData anchor)
    {
        if (anchor == null || string.IsNullOrEmpty(anchor.role)) return;
        string role = anchor.role.ToLowerInvariant();
        Vector3 position = ToVector3(anchor.position, Vector3.zero);
        Quaternion rotation = Quaternion.Euler(0f, anchor.rotation_y, 0f);
        float scale = anchor.scale <= 0.0001f ? 1f : anchor.scale;
        string name = string.IsNullOrEmpty(anchor.name) ? role : anchor.name;
        GameObject go = SpawnModel(ResourceForRole(role), name, position, rotation,
                                   Vector3.one * scale, Color.white,
                                   role != "banner");
        switch (role)
        {
            case "player":
                player = go;
                playerSpawnPosition = position;
                var playerCollider = go.AddComponent<CapsuleCollider>();
                playerCollider.height = 1.8f;
                playerCollider.radius = 0.4f;
                playerCollider.center = new Vector3(0f, 0.9f, 0f);
                SetupCharacterAnimation(go, true);
                sfxSource = go.AddComponent<AudioSource>();
                sfxSource.spatialBlend = 0f;
                sfxSource.volume = 0.8f;
                break;
            case "enemy":
                enemy = go;
                var enemyCollider = go.AddComponent<CapsuleCollider>();
                enemyCollider.height = 1.8f;
                enemyCollider.radius = 0.45f;
                enemyCollider.center = new Vector3(0f, 0.9f, 0f);
                SetupCharacterAnimation(go, false);
                break;
            case "banner":
                questBoardPosition = position;
                if (go.GetComponentInChildren<Renderer>() == null)
                {
                    BuildFallbackBanner(go);
                }
                break;
            case "crate":
                go.AddComponent<BoxCollider>();
                crateList.Add(go);
                break;
        }
    }

    void BuildScene(CompositionData composition)
    {
        crateList.Clear();
        if (composition != null && composition.authored &&
            composition.anchors != null && composition.anchors.Length > 0)
        {
            Debug.Log("AUTHORED_LAYOUT " + composition.layout +
                      " anchors=" + composition.anchors.Length);
            foreach (AnchorData anchor in composition.anchors) SpawnAnchor(anchor);
        }
        else
        {
            Debug.LogWarning("AUTHORED_LAYOUT missing; using fallback layout");
            foreach (AnchorData anchor in FallbackAnchors()) SpawnAnchor(anchor);
        }
        crates = crateList.ToArray();
    }

    void ApplyLighting(LightingData lighting)
    {
        Color ambient = lighting != null
            ? ToColor(lighting.ambient, new Color(0.38f, 0.41f, 0.46f))
            : new Color(0.38f, 0.41f, 0.46f);
        Color background = lighting != null
            ? ToColor(lighting.background, new Color(0.44f, 0.52f, 0.58f))
            : new Color(0.44f, 0.52f, 0.58f);
        RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Flat;
        RenderSettings.ambientLight = ambient;
        RenderSettings.fog = true;
        RenderSettings.fogMode = FogMode.ExponentialSquared;
        RenderSettings.fogDensity = lighting != null ? lighting.fog_density : 0.012f;
        RenderSettings.fogColor = background;

        var sun = new GameObject("Sun");
        var light = sun.AddComponent<Light>();
        light.type = LightType.Directional;
        light.intensity = lighting != null ? lighting.sun_intensity : 1.35f;
        light.color = new Color(1f, 0.95f, 0.86f);
        light.shadows = LightShadows.Soft;
        sun.transform.rotation = Quaternion.Euler(lighting != null
            ? ToVector3(lighting.sun_rotation, new Vector3(42f, -28f, 0f))
            : new Vector3(42f, -28f, 0f));

        var fill = new GameObject("FillLight");
        var fillLight = fill.AddComponent<Light>();
        fillLight.type = LightType.Directional;
        fillLight.intensity = lighting != null ? lighting.fill_intensity : 0.28f;
        fillLight.color = lighting != null
            ? ToColor(lighting.fill_color, new Color(0.55f, 0.65f, 0.85f))
            : new Color(0.55f, 0.65f, 0.85f);
        fillLight.shadows = LightShadows.None;
        fill.transform.rotation = Quaternion.Euler(lighting != null
            ? ToVector3(lighting.fill_rotation, new Vector3(18f, 150f, 0f))
            : new Vector3(18f, 150f, 0f));

        if (lighting != null && lighting.fire != null)
        {
            var fire = new GameObject("QuestBoardFire");
            fire.transform.position = ToVector3(lighting.fire.position, questBoardPosition + Vector3.up * 1.6f);
            fireLight = fire.AddComponent<Light>();
            fireLight.type = LightType.Point;
            fireLight.color = ToColor(lighting.fire.color, new Color(1f, 0.68f, 0.36f));
            fireLight.intensity = lighting.fire.intensity;
            fireLight.range = lighting.fire.range;
            fireLight.shadows = LightShadows.None;
            fireBaseIntensity = lighting.fire.intensity;
        }
    }

    void Start()
    {
        Application.targetFrameRate = 60;
        QualitySettings.vSyncCount = 0;
        atlas = LoadTexture("__ATLAS_RES__");
        groundTexture = LoadTexture("__GROUND_RES__");
        if (groundTexture != null) groundTexture.wrapMode = TextureWrapMode.Repeat;
        animatorConfig = Resources.Load<OutpostAnimatorConfig>("Outpost/Animator/OutpostAnimator");

        BuildGround();
        CompositionData composition = LoadComposition();
        ApplyLighting(composition != null ? composition.lighting : null);
        BuildPath(composition != null ? composition.path : null);
        BuildScene(composition);

        cameraGo = new GameObject("Main Camera");
        cameraGo.tag = "MainCamera";
        var cam = cameraGo.AddComponent<Camera>();
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = RenderSettings.fog
            ? RenderSettings.fogColor
            : new Color(0.44f, 0.52f, 0.58f);
        if (player != null)
        {
            cameraGo.transform.position = player.transform.position + CameraOffset;
            cameraGo.transform.LookAt(player.transform.position + Vector3.up * 1.15f);
        }
        if (pendingSaveData != null)
        {
            ApplyLoadedData(pendingSaveData);
            pendingSaveData = null;
        }

        swingClip = LoadAudio("__SWING_RES__");
        hitClip = LoadAudio("__HIT_RES__");
        clickClip = LoadAudio("__CLICK_RES__");
        windClip = LoadAudio("__WIND_RES__");
        if (windClip != null)
        {
            AudioSource windSource = cameraGo.AddComponent<AudioSource>();
            windSource.clip = windClip;
            windSource.loop = true;
            windSource.spatialBlend = 0f;
            windSource.volume = 0.28f;
            windSource.Play();
        }

        message = "Recover the supplies, then report to the quest board.";
        messageUntil = Time.time + 7f;
        if (__RTS_SELECTION__)
        {
            rtsProbe = gameObject.AddComponent<RtsSelectionProbe>();
        }
        ConfigureScreenshot();
    }

    void ConfigureScreenshot()
    {
        string[] args = Environment.GetCommandLineArgs();
        for (int i = 0; i < args.Length - 1; i++)
        {
            if (args[i] == "-dex-screenshot")
            {
                screenshotPath = args[i + 1];
            }
            else if (args[i] == "-dex-screenshot-mode")
            {
                screenshotMode = args[i + 1].ToLowerInvariant();
            }
            else if (args[i] == "-dex-sequence-dir")
            {
                sequenceDir = args[i + 1];
            }
            else if (args[i] == "-dex-sequence-count")
            {
                int.TryParse(args[i + 1], out sequenceCount);
            }
            else if (args[i] == "-dex-sequence-mode")
            {
                sequenceCaptureMode = args[i + 1].ToLowerInvariant();
            }
            else if (args[i] == "-dex-sequence-fps")
            {
                float.TryParse(args[i + 1], out sequenceFps);
            }
        }
        if (!string.IsNullOrEmpty(sequenceDir))
        {
            sequenceCount = Mathf.Clamp(sequenceCount, 2, 60);
            sequenceFps = Mathf.Clamp(sequenceFps, 1f, 30f);
            Time.captureFramerate = 30;
            StartCoroutine(CaptureSequence());
        }
        else if (!string.IsNullOrEmpty(screenshotPath))
        {
            // Deterministic frame stepping and a frozen pose make regression
            // comparisons reproducible across rebuilds.
            Time.captureFramerate = 30;
            StartCoroutine(CaptureScreenshot());
        }
    }

    IEnumerator CaptureScreenshot()
    {
        Screen.SetResolution(1280, 720, false);
        for (int i = 0; i < 40; i++) yield return new WaitForEndOfFrame();
        if (rtsProbe != null)
        {
            rtsProbe.SelectUnitForScreenshot(0);
            yield return new WaitForEndOfFrame();
        }
        if (playerAnimator != null) playerAnimator.speed = 0f;
        if (enemyAnimator != null) enemyAnimator.speed = 0f;
        string folder = Path.GetDirectoryName(screenshotPath);
        if (!string.IsNullOrEmpty(folder)) Directory.CreateDirectory(folder);
        // final: capture the composited screen, including Canvas/HUD overlays.
        // render: retain the legacy camera RenderTexture path.
        if (screenshotMode == "final")
        {
            bool requested = CaptureFinalScreen(screenshotPath);
            for (int i = 0; i < 3; i++) yield return new WaitForEndOfFrame();
            if (!requested || !File.Exists(screenshotPath))
            {
                Debug.LogWarning("DEX final screenshot unavailable; falling back to camera RenderTexture");
                CaptureCameraScreenshot();
            }
        }
        else
        {
            CaptureCameraScreenshot();
        }
        yield return new WaitForSeconds(0.15f);
        Application.Quit();
    }

    void CaptureCameraScreenshot()
    {
        if (cameraGo == null) return;
        Camera cam = cameraGo.GetComponent<Camera>();
        RenderTexture target = new RenderTexture(1280, 720, 24, RenderTextureFormat.ARGB32);
        RenderTexture previous = RenderTexture.active;
        cam.targetTexture = target;
        cam.Render();
        RenderTexture.active = target;
        Texture2D image = new Texture2D(1280, 720, TextureFormat.RGB24, false);
        image.ReadPixels(new Rect(0f, 0f, 1280f, 720f), 0, 0);
        image.Apply();
        cam.targetTexture = null;
        RenderTexture.active = previous;
        target.Release();
        File.WriteAllBytes(screenshotPath, image.EncodeToPNG());
        UnityEngine.Object.Destroy(image);
    }

    bool CaptureFinalScreen(string path)
    {
        try
        {
            Type type = Type.GetType("UnityEngine.ScreenCapture, UnityEngine.ScreenCaptureModule");
            if (type == null)
            {
                foreach (var assembly in AppDomain.CurrentDomain.GetAssemblies())
                {
                    type = assembly.GetType("UnityEngine.ScreenCapture");
                    if (type != null) break;
                }
            }
            if (type == null) return false;
            var method = type.GetMethod("CaptureScreenshot", new Type[] { typeof(string) });
            if (method == null) return false;
            method.Invoke(null, new object[] { path });
            return true;
        }
        catch (Exception error)
        {
            Debug.LogWarning($"DEX final screen capture failed: {error.Message}");
            return false;
        }
    }

    IEnumerator CaptureSequence()
    {
        Screen.SetResolution(1280, 720, false);
        sequenceMode = true;
        for (int i = 0; i < 40; i++) yield return new WaitForEndOfFrame();
        Directory.CreateDirectory(sequenceDir);
        Vector3 origin = playerSpawnPosition;
        Vector3 enemyOrigin = enemy != null ? enemy.transform.position : Vector3.zero;
        if (fireLight != null) fireLight.enabled = false;
        Camera sequenceCamera = cameraGo != null ? cameraGo.GetComponent<Camera>() : null;
        if (sequenceCamera != null)
        {
            sequenceCamera.aspect = 1280f / 720f;
            sequenceCamera.rect = new Rect(0f, 0f, 1f, 1f);
        }
        int count = Mathf.Clamp(sequenceCount, 2, 60);
        float fps = Mathf.Clamp(sequenceFps, 1f, 30f);
        for (int index = 0; index < count; index++)
        {
            float at = index / fps;
            if (player != null)
            {
                player.transform.position = origin + new Vector3(Mathf.Sin(at * 1.2f) * 1.5f, 0f, 0f);
                player.transform.rotation = Quaternion.Euler(0f, Mathf.Repeat(at * 40f, 360f), 0f);
            }
            if (enemy != null) enemy.transform.position = enemyOrigin;
            if (cameraGo != null)
            {
                cameraGo.transform.position = origin + new Vector3(0f, 4.6f, -9f);
                cameraGo.transform.LookAt(origin + new Vector3(0f, 1.2f, 0f));
            }
            if (sequenceCamera != null)
            {
                sequenceCamera.aspect = 1280f / 720f;
                sequenceCamera.rect = new Rect(0f, 0f, 1f, 1f);
            }
            if (playerAnimator != null) playerAnimator.speed = 0f;
            if (enemyAnimator != null) enemyAnimator.speed = 0f;
            string path = Path.Combine(sequenceDir, $"frame-{index + 1:0000}.png");
            if (sequenceCaptureMode == "final")
            {
                bool requested = CaptureFinalScreen(path);
                for (int wait = 0; wait < 3; wait++) yield return new WaitForEndOfFrame();
                if (!requested || !File.Exists(path))
                {
                    Debug.LogWarning($"DEX sequence frame {index + 1} unavailable");
                }
            }
            else
            {
                screenshotPath = path;
                CaptureCameraScreenshot();
                yield return new WaitForEndOfFrame();
            }
        }
        yield return new WaitForSeconds(0.15f);
        Application.Quit();
    }

    void Update()
    {
        if (player == null) return;
        if (sequenceMode) return;

        if (fireLight != null)
        {
            fireLight.intensity = fireBaseIntensity
                + Mathf.Sin(Time.time * 7.3f) * 0.22f
                + Mathf.Sin(Time.time * 13.7f) * 0.1f;
        }

        float speed = 6f;
        Vector3 move = Vector3.zero;
        if (Input.GetKey(KeyCode.W) || Input.GetKey(KeyCode.UpArrow)) move += Vector3.forward;
        if (Input.GetKey(KeyCode.S) || Input.GetKey(KeyCode.DownArrow)) move += Vector3.back;
        if (Input.GetKey(KeyCode.A) || Input.GetKey(KeyCode.LeftArrow)) move += Vector3.left;
        if (Input.GetKey(KeyCode.D) || Input.GetKey(KeyCode.RightArrow)) move += Vector3.right;
        Vector3 pilotMove = Vector3.zero;
        if (Time.time < pilotGoalUntil)
        {
            Vector3 delta = pilotGoal - player.transform.position;
            delta.y = 0f;
            if (delta.magnitude > Mathf.Max(0.05f, pilotStopDistance)) pilotMove = delta.normalized;
        }
        if (Time.time < pilotDirectionUntil) pilotMove += pilotDirection;
        if (pilotMove.sqrMagnitude > 0.0001f) move += pilotMove.normalized;
        if (move.sqrMagnitude > 0.01f)
        {
            move = move.normalized;
            player.transform.position += move * speed * Time.deltaTime;
            player.transform.rotation = Quaternion.LookRotation(move);
        }
        bool moving = move.sqrMagnitude > 0.01f;
        bool running = Input.GetKey(KeyCode.LeftShift) || pilotMove.sqrMagnitude > 0.01f;
        if (Time.time >= playerAttackUntil)
        {
            SetCharacterMotion(true, moving, running);
        }

        bool attackPressed = Input.GetKeyDown(KeyCode.Space) ||
            ((rtsProbe == null || !rtsProbe.SelectionMode) && Input.GetMouseButtonDown(0)) ||
            pilotAttack;
        pilotAttack = false;
        if (attackPressed)
        {
            attackCount++;
            playerAttackUntil = Time.time + (playerAttack != null ? Mathf.Max(0.4f, playerAttack.length) : 0.45f);
            TriggerCharacterAttack(true);
            if (swingClip != null && sfxSource != null) sfxSource.PlayOneShot(swingClip);
            if (!enemyDead && enemy != null && Vector3.Distance(player.transform.position, enemy.transform.position) < 3.2f)
            {
                enemyHealth -= 20;
                if (hitClip != null && sfxSource != null) sfxSource.PlayOneShot(hitClip);
                message = "Hit! Enemy health " + Mathf.Max(0, enemyHealth);
                messageUntil = Time.time + 2f;
                if (enemyHealth <= 0)
                {
                    enemyDead = true;
                    enemy.SetActive(false);
                    message = "Enemy defeated.";
                    messageUntil = Time.time + 3f;
                }
            }
        }

        bool interactPressed = Input.GetKeyDown(KeyCode.E) || pilotInteract;
        pilotInteract = false;
        if (interactPressed)
        {
            if (clickClip != null && sfxSource != null) sfxSource.PlayOneShot(clickClip);
            for (int i = 0; i < crates.Length; i++)
            {
                if (crates[i] != null && Vector3.Distance(player.transform.position, crates[i].transform.position) < 2.4f)
                {
                    crates[i].SetActive(false);
                    quest = 1;
                    message = "Supplies recovered. Report to the quest board.";
                    messageUntil = Time.time + 4f;
                }
            }
            if (quest == 1 && Vector3.Distance(player.transform.position, questBoardPosition) < 3.5f)
            {
                quest = 2;
                message = "Quest complete. Press F5 to save, F9 to load.";
                messageUntil = Time.time + 5f;
            }
        }

        enemyCooldown -= Time.deltaTime;
        if (!enemyDead && enemy != null)
        {
            float distance = Vector3.Distance(player.transform.position, enemy.transform.position);
            bool enemyMoving = false;
            if (distance < 8f && distance > 1.8f)
            {
                enemyMoving = true;
                Vector3 direction = (player.transform.position - enemy.transform.position).normalized;
                enemy.transform.position += new Vector3(direction.x, 0f, direction.z) * 2.2f * Time.deltaTime;
                if (direction.sqrMagnitude > 0.01f) enemy.transform.rotation = Quaternion.LookRotation(direction);
            }
            if (distance <= 1.9f && enemyCooldown <= 0f)
            {
                health -= 10;
                enemyCooldown = 1.2f;
                enemyAttackUntil = Time.time + (enemyAttack != null ? Mathf.Max(0.4f, enemyAttack.length) : 0.4f);
                TriggerCharacterAttack(false);
                if (hitClip != null && sfxSource != null) sfxSource.PlayOneShot(hitClip);
                message = "Enemy hit! Health " + Mathf.Max(0, health);
                messageUntil = Time.time + 2f;
                if (health <= 0)
                {
                    health = 100;
                    player.transform.position = playerSpawnPosition;
                    message = "Respawned at the gate.";
                    messageUntil = Time.time + 3f;
                }
            }
            if (Time.time >= enemyAttackUntil)
            {
                SetCharacterMotion(false, enemyMoving, false);
            }
        }

        if (Input.GetKeyDown(KeyCode.F5)) DexSaveGame();
        if (Input.GetKeyDown(KeyCode.F9)) DexLoadGame();
        PublishDiagnostics();
    }

    public void SaveData(GameData data)
    {
        if (data == null || player == null) return;
        data.playerPosition = player.transform.position;
        data.health = health;
        data.quest = quest;
        data.enemyHealth = enemyHealth;
        data.enemyDead = enemyDead;
    }

    public void LoadData(GameData data)
    {
        if (data == null) return;
        if (data.lastUpdated == 0) return;
        if (player == null)
        {
            pendingSaveData = data;
            return;
        }
        ApplyLoadedData(data);
    }

    void ApplyLoadedData(GameData data)
    {
        if (data == null || player == null) return;
        player.transform.position = data.playerPosition;
        health = data.health;
        quest = data.quest;
        enemyHealth = data.enemyHealth;
        enemyDead = data.enemyDead;
        if (enemy != null) enemy.SetActive(!enemyDead);
        message = "Loaded " + data.health + " HP, quest " + data.quest + ".";
        messageUntil = Time.time + 3f;
    }

    void DexSaveGame()
    {
        DataPersistenceManager manager = DataPersistenceManager.instance;
        if (manager != null)
        {
            if (!manager.HasGameData()) manager.NewGame();
            manager.SaveGame();
            message = "Saved with shapedbyrainstudios save-load-system.";
            messageUntil = Time.time + 3f;
        }
        else
        {
            SaveGame();
        }
    }

    void DexLoadGame()
    {
        DataPersistenceManager manager = DataPersistenceManager.instance;
        if (manager != null)
        {
            manager.LoadGame();
            message = "Loaded with shapedbyrainstudios save-load-system.";
            messageUntil = Time.time + 3f;
        }
        else
        {
            LoadGame();
        }
    }

    public bool PilotReady()
    {
        return player != null;
    }

    public static bool IsPilotAction(string action)
    {
        switch ((action ?? "").Trim().ToLowerInvariant())
        {
            case "approach":
            case "forward":
            case "back":
            case "left":
            case "right":
            case "attack":
            case "interact":
            case "retreat":
            case "wait":
            case "select":
            case "save":
            case "load":
                return true;
            default:
                return false;
        }
    }

    // Called from DexPilotBridge.Update() on the main thread. The bridge thread
    // only queues action ids; all Unity access stays here.
    public void ApplyPilotAction(string action)
    {
        if (player == null) return;
        string name = (action ?? "").Trim().ToLowerInvariant();
        pilotDirection = Vector3.zero;
        pilotDirectionUntil = 0f;
        pilotGoalUntil = 0f;
        switch (name)
        {
            case "approach":
                pilotGoal = PilotApproachTarget(out pilotStopDistance);
                pilotGoalUntil = Time.time + 4f;
                break;
            case "forward":
                pilotDirection = Vector3.forward;
                pilotDirectionUntil = Time.time + 0.8f;
                break;
            case "back":
                pilotDirection = Vector3.back;
                pilotDirectionUntil = Time.time + 0.8f;
                break;
            case "left":
                pilotDirection = Vector3.left;
                pilotDirectionUntil = Time.time + 0.8f;
                break;
            case "right":
                pilotDirection = Vector3.right;
                pilotDirectionUntil = Time.time + 0.8f;
                break;
            case "retreat":
                if (enemy != null)
                {
                    Vector3 away = player.transform.position - enemy.transform.position;
                    away.y = 0f;
                    pilotDirection = away.sqrMagnitude > 0.001f ? away.normalized : Vector3.back;
                    pilotDirectionUntil = Time.time + 0.9f;
                }
                break;
            case "attack":
                pilotAttack = true;
                break;
            case "interact":
                pilotInteract = true;
                break;
            case "select":
                if (rtsProbe != null) rtsProbe.SelectNext();
                break;
            case "save":
                DexSaveGame();
                break;
            case "load":
                DexLoadGame();
                break;
            case "wait":
                break;
        }
    }

    Vector3 PilotApproachTarget(out float stopDistance)
    {
        stopDistance = 1.8f;
        if (quest == 0)
        {
            Vector3 target = questBoardPosition;
            float best = float.MaxValue;
            for (int i = 0; i < crates.Length; i++)
            {
                if (crates[i] == null || !crates[i].activeSelf) continue;
                float distance = FlatDistance(player.transform.position, crates[i].transform.position);
                if (distance < best)
                {
                    best = distance;
                    target = crates[i].transform.position;
                }
            }
            if (best < float.MaxValue) return target;
            stopDistance = 2.8f;
            return questBoardPosition;
        }
        if (quest == 1)
        {
            stopDistance = 2.8f;
            return questBoardPosition;
        }
        if (enemy != null && !enemyDead)
        {
            stopDistance = 2.2f;
            return enemy.transform.position;
        }
        stopDistance = 0f;
        return player.transform.position;
    }

    static float FlatDistance(Vector3 a, Vector3 b)
    {
        a.y = 0f;
        b.y = 0f;
        return Vector3.Distance(a, b);
    }

    public string PilotStateJson()
    {
        if (player == null) return "{\"ready\":false}";

        int cratesRemaining = 0;
        float nearestCrate = float.MaxValue;
        for (int i = 0; i < crates.Length; i++)
        {
            if (crates[i] == null || !crates[i].activeSelf) continue;
            cratesRemaining++;
            float distance = FlatDistance(player.transform.position, crates[i].transform.position);
            if (distance < nearestCrate) nearestCrate = distance;
        }

        float objectiveDistance;
        if (quest == 0) objectiveDistance = cratesRemaining > 0 ? nearestCrate
            : FlatDistance(player.transform.position, questBoardPosition);
        else if (quest == 1) objectiveDistance = FlatDistance(player.transform.position, questBoardPosition);
        else objectiveDistance = 0f;

        bool enemyAlive = !enemyDead && enemy != null;
        float enemyDistance = enemyAlive
            ? FlatDistance(player.transform.position, enemy.transform.position) : -1f;

        var state = new PilotState
        {
            game = "__PRODUCT__",
            quest = quest,
            crates_remaining = cratesRemaining,
            attacks = attackCount,
            rts_selection_available = rtsProbe != null,
            rts_selected = rtsProbe != null ? rtsProbe.SelectedCount : 0,
            rts_units = rtsProbe != null ? rtsProbe.SnapshotUnits() : null,
            save_load_available = DataPersistenceManager.instance != null,
            save_has_data = DataPersistenceManager.instance != null &&
                DataPersistenceManager.instance.HasGameData(),
            save_profile = DataPersistenceManager.instance != null
                ? DataPersistenceManager.instance.SelectedProfileId : null,
            objective = quest == 0
                ? "Recover the supplies (" + cratesRemaining + " crate(s) left), then report to the quest board"
                : quest == 1
                    ? "Report to the quest board"
                    : "Quest complete",
            player = new PilotActor
            {
                x = player.transform.position.x,
                y = player.transform.position.y,
                z = player.transform.position.z,
                health = health,
                visible = true,
                dead = false,
            },
            enemy = new PilotActor
            {
                x = enemy != null ? enemy.transform.position.x : 0f,
                y = enemy != null ? enemy.transform.position.y : 0f,
                z = enemy != null ? enemy.transform.position.z : 0f,
                health = Mathf.Max(0, enemyHealth),
                visible = enemyAlive,
                dead = enemyDead,
            },
            distance_to_objective = objectiveDistance,
            distance_to_enemy = enemyDistance,
            actions = new PilotActions
            {
                approach = quest == 0
                    ? "move toward the nearest supply crate"
                    : quest == 1
                        ? "move toward the quest board"
                        : enemyAlive ? "move toward the enemy" : "no objective remains",
                interact = quest == 0
                    ? "pick up a supply crate when within 2.4 m"
                    : quest == 1
                        ? "report at the quest board when within 3.5 m"
                        : "no interaction remains",
                attack = enemyAlive ? "strike the enemy when within 3.2 m" : "no enemy remains",
                retreat = enemyAlive ? "back away from the enemy" : "no enemy remains",
                wait = "hold position and observe",
                select = rtsProbe != null
                    ? "select the next RTS unit for the module proof"
                    : null,
                save = DataPersistenceManager.instance != null
                    ? "save the pilot state with shapedbyrainstudios save-load-system"
                    : null,
                load = DataPersistenceManager.instance != null
                    ? "load the last saved pilot state"
                    : null,
            },
        };
        return JsonUtility.ToJson(state);
    }

    void PublishDiagnostics()
    {
#if UNITY_WEBGL && !UNITY_EDITOR
        diagnosticsTimer -= Time.deltaTime;
        if (diagnosticsTimer > 0f) return;
        diagnosticsTimer = 0.1f;
        Diagnostics data = new Diagnostics
        {
            x = player.transform.position.x,
            z = player.transform.position.z,
            health = health,
            enemyHealth = enemyHealth,
            quest = quest,
            enemyDead = enemyDead,
            attacks = attackCount,
            animator = playerAnimator != null
        };
        DEX_PublishState(JsonUtility.ToJson(data));
#endif
    }

    void LateUpdate()
    {
        if (player == null || cameraGo == null) return;
        cameraGo.transform.position = player.transform.position + CameraOffset;
        cameraGo.transform.LookAt(player.transform.position + Vector3.up * 1.15f);
    }

    void OnGUI()
    {
        GUIStyle title = new GUIStyle(GUI.skin.label);
        title.fontSize = 22;
        title.fontStyle = FontStyle.Bold;
        title.normal.textColor = Color.white;
        GUIStyle normal = new GUIStyle(GUI.skin.label);
        normal.fontSize = 15;
        normal.normal.textColor = Color.white;

        GUI.Box(new Rect(12, 12, 320, 150), "");
        GUI.Label(new Rect(24, 20, 300, 30), "__PRODUCT_UPPER__", title);
        GUI.Label(new Rect(24, 54, 300, 22), "Health: " + Mathf.Max(0, health), normal);
        GUI.Label(new Rect(24, 78, 300, 22), "Objective: " + (quest == 0 ? "Find the supplies" : quest == 1 ? "Report to the quest board" : "Complete"), normal);
        GUI.Label(new Rect(24, 102, 300, 22), "Enemy: " + (enemyDead ? "defeated" : Mathf.Max(0, enemyHealth) + " HP"), normal);
        GUI.Box(new Rect(12, Screen.height - 84, 640, 70), "");
        GUI.Label(new Rect(24, Screen.height - 76, 620, 22), "WASD move   Space/Click attack   E interact   F5 save   F9 load", normal);
        GUI.Label(new Rect(24, Screen.height - 52, 620, 22), "Imported DEX assets with reviewed licences.", normal);
        if (Time.time < messageUntil && !string.IsNullOrEmpty(message))
        {
            GUI.Label(new Rect(Screen.width / 2 - 210, 40, 420, 24), message, normal);
        }
    }

    void SaveGame()
    {
        var data = new LegacySaveData
        {
            px = player.transform.position.x,
            py = player.transform.position.y,
            pz = player.transform.position.z,
            health = health,
            quest = quest
        };
        File.WriteAllText(Path.Combine(Application.persistentDataPath, "outpost7-save.json"), JsonUtility.ToJson(data));
        message = "Saved to " + Application.persistentDataPath;
        messageUntil = Time.time + 3f;
    }

    void LoadGame()
    {
        string path = Path.Combine(Application.persistentDataPath, "outpost7-save.json");
        if (!File.Exists(path)) return;
        var data = JsonUtility.FromJson<LegacySaveData>(File.ReadAllText(path));
        if (data == null) return;
        player.transform.position = new Vector3(data.px, data.py, data.pz);
        health = data.health;
        quest = data.quest;
        message = "Loaded save.";
        messageUntil = Time.time + 3f;
    }
}