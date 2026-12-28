using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Animations;
using UnityEngine;

// Builds humanoid avatars, player/enemy AnimatorControllers with locomotion
// blend trees, and the runtime config asset used by GameBootstrap.
public static class OutpostAnimatorSetup
{
    const string AnimatorDir = "Assets/Resources/Outpost/Animator";
    const string PlayerControllerPath = AnimatorDir + "/OutpostPlayer.controller";
    const string EnemyControllerPath = AnimatorDir + "/OutpostEnemy.controller";
    const string LegacyControllerPath = AnimatorDir + "/Outpost.controller";
    const string ConfigPath = AnimatorDir + "/OutpostAnimator.asset";
    const string ClipMapPath = AnimatorDir + "/clip-map.json";
    const string AnimationsDir = "Assets/Resources/Outpost/Animations";

    [System.Serializable]
    class ClipEntry
    {
        public string role;
        public string path;
    }

    [System.Serializable]
    class ClipMap
    {
        public ClipEntry[] clips;
    }

    public static void Configure(string playerModel, string enemyModel)
    {
        Directory.CreateDirectory(AnimatorDir);
        AssetDatabase.Refresh();

        Avatar playerAvatar = ConfigureCharacter(playerModel);
        Avatar enemyAvatar = ConfigureCharacter(enemyModel);
        ConfigureAnimationClips();

        List<AnimationClip> clips = new List<AnimationClip>();
        if (Directory.Exists(AnimationsDir))
        {
            foreach (string file in Directory.GetFiles(AnimationsDir, "*.fbx"))
            {
                clips.AddRange(LoadClips(file.Replace('\\', '/')));
            }
        }
        ClipMap clipMap = LoadClipMap();
        AnimationClip playerIdle = ResolveClip(clipMap, clips, "player_idle",
                                               "idle_standing_masc", "idle");
        AnimationClip playerWalk = ResolveClip(clipMap, clips, "player_walk", "walk_f_masc", "walk");
        AnimationClip playerRun = ResolveClip(clipMap, clips, "player_run", "run_f_masc", "run");
        AnimationClip playerAttack = ResolveClip(clipMap, clips, "player_attack",
                                                 "attack_lightcombo01a", "attack");
        AnimationClip enemyIdle = ResolveClip(clipMap, clips, "enemy_idle",
                                              "idle_standing_femn", "idle");
        AnimationClip enemyWalk = ResolveClip(clipMap, clips, "enemy_walk", "walk_f_femn", "walk");
        AnimationClip enemyRun = ResolveClip(clipMap, clips, "enemy_run", "run_f_femn");
        AnimationClip enemyAttack = ResolveClip(clipMap, clips, "enemy_attack",
                                                "attack_heavycombo01a", "attack_lightcombo01a", "attack");
        Debug.Log("ANIMATOR_CLIPS player=" + ClipName(playerIdle) + "/" + ClipName(playerWalk) +
                  "/" + ClipName(playerRun) + "/" + ClipName(playerAttack) +
                  " enemy=" + ClipName(enemyIdle) + "/" + ClipName(enemyWalk) +
                  "/" + ClipName(enemyRun) + "/" + ClipName(enemyAttack));

        if (playerIdle == null && playerWalk == null)
        {
            Debug.LogError("ANIMATOR_SETUP no usable player clips; leaving legacy fallback");
            return;
        }

        if (AssetDatabase.LoadAssetAtPath<OutpostAnimatorConfig>(ConfigPath) != null)
            AssetDatabase.DeleteAsset(ConfigPath);
        foreach (string oldPath in new[]
                 {
                     PlayerControllerPath, EnemyControllerPath, LegacyControllerPath
                 })
        {
            if (AssetDatabase.LoadAssetAtPath<RuntimeAnimatorController>(oldPath) != null)
                AssetDatabase.DeleteAsset(oldPath);
        }

        RuntimeAnimatorController playerController =
            BuildController(PlayerControllerPath, "PlayerLocomotion",
                            playerIdle, playerWalk, playerRun, playerAttack);
        RuntimeAnimatorController enemyController =
            BuildController(EnemyControllerPath, "EnemyLocomotion",
                            enemyIdle != null ? enemyIdle : playerIdle,
                            enemyWalk != null ? enemyWalk : playerWalk,
                            enemyRun, enemyAttack != null ? enemyAttack : playerAttack);

        OutpostAnimatorConfig config = ScriptableObject.CreateInstance<OutpostAnimatorConfig>();
        config.playerController = playerController;
        config.enemyController = enemyController;
        config.playerAvatar = playerAvatar;
        config.enemyAvatar = enemyAvatar;
        AssetDatabase.CreateAsset(config, ConfigPath);
        AssetDatabase.SaveAssets();
        AssetDatabase.Refresh();
        Debug.Log("ANIMATOR_SETUP playerController=" + PlayerControllerPath +
                  " enemyController=" + EnemyControllerPath +
                  " playerAvatar=" + (playerAvatar != null) +
                  " enemyAvatar=" + (enemyAvatar != null) +
                  " clips=" + clips.Count);
    }

    static ClipMap LoadClipMap()
    {
        string path = ClipMapPath;
        if (!File.Exists(path)) return null;
        try
        {
            return JsonUtility.FromJson<ClipMap>(File.ReadAllText(path));
        }
        catch (System.Exception error)
        {
            Debug.LogWarning("ANIMATOR_SETUP clip-map unreadable: " + error.Message);
            return null;
        }
    }

    static AnimationClip ResolveClip(ClipMap map, List<AnimationClip> all, string role,
                                     params string[] fallbackTokens)
    {
        if (map != null && map.clips != null)
        {
            foreach (ClipEntry entry in map.clips)
            {
                if (entry != null && entry.role == role && !string.IsNullOrEmpty(entry.path))
                {
                    List<AnimationClip> clips = LoadClips(entry.path);
                    if (clips.Count > 0) return clips[0];
                }
            }
        }
        return FindClip(all, fallbackTokens);
    }

    static RuntimeAnimatorController BuildController(string path, string locoName,
                                                     AnimationClip idle, AnimationClip walk,
                                                     AnimationClip run, AnimationClip attack)
    {
        if (idle == null && walk == null && run == null) return null;
        AnimatorController controller = AnimatorController.CreateAnimatorControllerAtPath(path);
        controller.AddParameter("Speed", AnimatorControllerParameterType.Float);
        controller.AddParameter("Moving", AnimatorControllerParameterType.Bool);
        controller.AddParameter("Running", AnimatorControllerParameterType.Bool);
        controller.AddParameter("Attack", AnimatorControllerParameterType.Trigger);
        AnimatorStateMachine machine = controller.layers[0].stateMachine;

        BlendTree tree;
        AnimatorState locomotion = controller.CreateBlendTreeInController(locoName, out tree);
        tree.blendType = BlendTreeType.Simple1D;
        tree.blendParameter = "Speed";
        tree.useAutomaticThresholds = false;
        if (idle != null) tree.AddChild(idle, 0f);
        if (walk != null) tree.AddChild(walk, 1f);
        if (run != null) tree.AddChild(run, 2f);
        machine.defaultState = locomotion;

        if (attack != null)
        {
            AnimatorState attackState = AddState(machine, "Attack", attack);
            AnimatorStateTransition any = machine.AddAnyStateTransition(attackState);
            any.hasExitTime = false;
            any.duration = 0.05f;
            any.canTransitionToSelf = false;
            any.AddCondition(AnimatorConditionMode.If, 0f, "Attack");
            AnimatorStateTransition back = attackState.AddTransition(locomotion);
            back.hasExitTime = true;
            back.exitTime = 1f;
            back.duration = 0.15f;
        }
        return controller;
    }

    static Avatar ConfigureCharacter(string assetPath)
    {
        if (string.IsNullOrEmpty(assetPath)) return null;
        ModelImporter importer = AssetImporter.GetAtPath(assetPath) as ModelImporter;
        if (importer == null)
        {
            Debug.LogError("ANIMATOR_SETUP no ModelImporter for " + assetPath);
            return null;
        }
        importer.animationType = ModelImporterAnimationType.Human;
        importer.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
        importer.SaveAndReimport();
        Avatar avatar = AssetDatabase.LoadAllAssetsAtPath(assetPath).OfType<Avatar>().FirstOrDefault();
        if (avatar == null || !avatar.isValid)
        {
            Debug.LogWarning("ANIMATOR_SETUP humanoid avatar failed for " + assetPath +
                             "; falling back to generic");
            importer.animationType = ModelImporterAnimationType.Generic;
            importer.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
            importer.SaveAndReimport();
            avatar = AssetDatabase.LoadAllAssetsAtPath(assetPath).OfType<Avatar>().FirstOrDefault();
        }
        else
        {
            Debug.Log("ANIMATOR_SETUP humanoid avatar ok for " + assetPath);
        }
        return avatar;
    }

    static void ConfigureAnimationClips()
    {
        if (!Directory.Exists(AnimationsDir)) return;
        foreach (string file in Directory.GetFiles(AnimationsDir, "*.fbx"))
        {
            string assetPath = file.Replace('\\', '/');
            ModelImporter importer = AssetImporter.GetAtPath(assetPath) as ModelImporter;
            if (importer == null) continue;
            importer.importAnimation = true;
            // Each animation FBX creates its own humanoid avatar. Clips are
            // retargeted onto the character avatar by the Animator.
            importer.animationType = ModelImporterAnimationType.Human;
            importer.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
            importer.SaveAndReimport();
            if (LoadClips(assetPath).Count == 0)
            {
                Debug.LogWarning("ANIMATOR_SETUP humanoid clips missing for " + assetPath +
                                 "; retrying generic");
                importer.animationType = ModelImporterAnimationType.Generic;
                importer.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
                importer.SaveAndReimport();
            }
        }
    }

    static List<AnimationClip> LoadClips(string assetPath)
    {
        return AssetDatabase.LoadAllAssetsAtPath(assetPath)
            .OfType<AnimationClip>()
            .Where(clip => !clip.name.StartsWith("__preview__"))
            .ToList();
    }

    static AnimationClip FindClip(List<AnimationClip> clips, params string[] tokens)
    {
        foreach (string token in tokens)
        {
            string lower = token.ToLowerInvariant();
            foreach (AnimationClip clip in clips)
            {
                if (clip.name.ToLowerInvariant().Contains(lower)) return clip;
            }
        }
        return null;
    }

    static AnimatorState AddState(AnimatorStateMachine machine, string name, AnimationClip clip)
    {
        AnimatorState state = machine.AddState(name);
        state.motion = clip;
        return state;
    }

    static string ClipName(AnimationClip clip)
    {
        return clip == null ? "none" : clip.name;
    }
}