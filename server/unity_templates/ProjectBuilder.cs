using System.IO;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class ProjectBuilder
{
    [System.Serializable]
    class CompositionAnchorProbe
    {
        public string role;
    }

    [System.Serializable]
    class CompositionProbe
    {
        public string layout;
        public bool authored;
        public CompositionAnchorProbe[] anchors;
    }

    static void PrepareScene()
    {
        Directory.CreateDirectory("Assets/Scenes");
        OutpostAnimatorSetup.Configure("__PLAYER_MODEL_ASSET__", "__ENEMY_MODEL_ASSET__");
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        var bootstrap = new GameObject("GameBootstrap");
        bootstrap.AddComponent<GameBootstrap>();
        bootstrap.AddComponent<DexPilotBridge>();
        if (__SAVE_LOAD_ENABLED__)
        {
            bootstrap.AddComponent<DataPersistenceManager>();
        }
        EditorSceneManager.SaveScene(scene, "Assets/Scenes/Main.unity");
        EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene("Assets/Scenes/Main.unity", true) };

        PlayerSettings.companyName = "__COMPANY__";
        PlayerSettings.productName = "__PRODUCT__";
        PlayerSettings.bundleVersion = "__VERSION__";

        var animationClips = Resources.LoadAll<AnimationClip>("Outpost/Animations");
        var audioClips = Resources.LoadAll<AudioClip>("Outpost/Audio");
        var textureAssets = Resources.LoadAll<Texture2D>("Outpost/Textures");
        Debug.Log("IMPORTED_CLIPS animations=" + animationClips.Length + " audio=" + audioClips.Length + " textures=" + textureAssets.Length);

        var compositionAsset = Resources.Load<TextAsset>("Outpost/composition");
        string compositionLayout = "none";
        bool compositionAuthored = false;
        int compositionAnchors = 0;
        if (compositionAsset != null)
        {
            var probe = JsonUtility.FromJson<CompositionProbe>(compositionAsset.text);
            if (probe != null)
            {
                compositionLayout = probe.layout;
                compositionAuthored = probe.authored;
                compositionAnchors = probe.anchors != null ? probe.anchors.Length : 0;
            }
        }
        Debug.Log("AUTHORED_COMPOSITION layout=" + compositionLayout + " anchors=" + compositionAnchors +
                  " authored=" + compositionAuthored + " textAsset=" + (compositionAsset != null));

        // Keep animation FBX imports on the default generic type. Legacy clips
        // played with the wrong root orientation for this rig, so they are
        // explicitly reverted if an older build left them legacy.
        string[] animationGuids = AssetDatabase.FindAssets(
            "t:Model", new[] { "Assets/Resources/Outpost/Animations" });
        int reverted = 0;
        foreach (string guid in animationGuids)
        {
            string animationPath = AssetDatabase.GUIDToAssetPath(guid);
            ModelImporter importer = AssetImporter.GetAtPath(animationPath) as ModelImporter;
            if (importer != null && importer.animationType == ModelImporterAnimationType.Legacy)
            {
                importer.animationType = ModelImporterAnimationType.Generic;
                importer.SaveAndReimport();
                reverted++;
            }
        }
        if (reverted > 0)
        {
            AssetDatabase.Refresh();
        }
        Debug.Log("ANIMATION_IMPORT generic_reverted=" + reverted);
    }

    [MenuItem("Build/Windows")]
    public static void BuildWindows()
    {
        PrepareScene();
        Directory.CreateDirectory("Builds/Windows");
        var options = new BuildPlayerOptions
        {
            scenes = new[] { "Assets/Scenes/Main.unity" },
            locationPathName = "Builds/Windows/__EXE__",
            target = BuildTarget.StandaloneWindows64,
            options = BuildOptions.None
        };
        BuildReport report = BuildPipeline.BuildPlayer(options);
        if (report.summary.result != BuildResult.Succeeded)
        {
            Debug.LogError("BUILD_FAILED windows " + report.summary.result +
                           " errors=" + report.summary.totalErrors);
            EditorApplication.Exit(1);
        }
        Debug.Log("BUILD_OK target=windows bytes=" + report.summary.totalSize +
                  " output=" + Path.GetFullPath("Builds/Windows/__EXE__"));
    }

    [MenuItem("Build/WebGL")]
    public static void BuildWebGL()
    {
        PrepareScene();
        Directory.CreateDirectory("Builds/WebGL");
        // Disabled compression keeps the artifact portable on any static host.
        PlayerSettings.WebGL.compressionFormat = WebGLCompressionFormat.Disabled;
        PlayerSettings.WebGL.template = "PROJECT:Outpost";
        var options = new BuildPlayerOptions
        {
            scenes = new[] { "Assets/Scenes/Main.unity" },
            locationPathName = "Builds/WebGL",
            target = BuildTarget.WebGL,
            options = BuildOptions.None
        };
        BuildReport report = BuildPipeline.BuildPlayer(options);
        string index = Path.Combine("Builds", "WebGL", "index.html");
        if (report.summary.result != BuildResult.Succeeded || !File.Exists(index))
        {
            Debug.LogError("BUILD_FAILED webgl " + report.summary.result +
                           " errors=" + report.summary.totalErrors +
                           " index=" + File.Exists(index));
            EditorApplication.Exit(1);
        }
        Debug.Log("BUILD_OK target=webgl bytes=" + report.summary.totalSize +
                  " output=" + Path.GetFullPath("Builds/WebGL/index.html"));
    }

    [MenuItem("Build/Linux")]
    public static void BuildLinux()
    {
        PrepareScene();
        Directory.CreateDirectory("Builds/Linux");
        var options = new BuildPlayerOptions
        {
            scenes = new[] { "Assets/Scenes/Main.unity" },
            locationPathName = "Builds/Linux/__EXE_STEM__",
            target = BuildTarget.StandaloneLinux64,
            options = BuildOptions.None
        };
        BuildReport report = BuildPipeline.BuildPlayer(options);
        string binary = Path.Combine("Builds", "Linux", "__EXE_STEM__");
        if (report.summary.result != BuildResult.Succeeded || !File.Exists(binary))
        {
            Debug.LogError("BUILD_FAILED linux " + report.summary.result +
                           " errors=" + report.summary.totalErrors +
                           " binary=" + File.Exists(binary));
            EditorApplication.Exit(1);
        }
        Debug.Log("BUILD_OK target=linux bytes=" + report.summary.totalSize +
                  " output=" + Path.GetFullPath(binary));
    }

    [MenuItem("Build/macOS")]
    public static void BuildMacOS()
    {
        PrepareScene();
        Directory.CreateDirectory("Builds/macOS");
        var options = new BuildPlayerOptions
        {
            scenes = new[] { "Assets/Scenes/Main.unity" },
            locationPathName = "Builds/macOS/__EXE_STEM__.app",
            target = BuildTarget.StandaloneOSX,
            options = BuildOptions.None
        };
        BuildReport report = BuildPipeline.BuildPlayer(options);
        string app = Path.Combine("Builds", "macOS", "__EXE_STEM__.app");
        if (report.summary.result != BuildResult.Succeeded || !Directory.Exists(app))
        {
            Debug.LogError("BUILD_FAILED macos " + report.summary.result +
                           " errors=" + report.summary.totalErrors +
                           " app=" + Directory.Exists(app));
            EditorApplication.Exit(1);
        }
        Debug.Log("BUILD_OK target=macos bytes=" + report.summary.totalSize +
                  " output=" + Path.GetFullPath(app));
    }
}