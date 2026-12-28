using System;
using System.IO;
using UnityEngine;

public class GameBootstrap : MonoBehaviour
{
    [Serializable]
    class SaveData
    {
        public float px;
        public float py;
        public float pz;
        public int health;
        public int quest;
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
    }

    GameObject player;
    GameObject enemy;
    GameObject cameraGo;
    GameObject[] crates = new GameObject[0];
    int health = 100;
    int enemyHealth = 60;
    int quest = 0;
    bool enemyDead = false;
    float enemyCooldown = 0f;
    string message = "";
    float messageUntil = 0f;
    Vector3 questBoardPosition = new Vector3(0f, 1f, 8f);
    int attackCount = 0;
    Vector3 pilotDirection = Vector3.zero;
    float pilotDirectionUntil = 0f;
    Vector3 pilotGoal = Vector3.zero;
    float pilotGoalUntil = 0f;
    float pilotStopDistance = 0f;
    bool pilotAttack = false;
    bool pilotInteract = false;

    void Start()
    {
        Application.targetFrameRate = 60;
        QualitySettings.vSyncCount = 0;

        var ground = GameObject.CreatePrimitive(PrimitiveType.Plane);
        ground.name = "Ground";
        ground.transform.localScale = new Vector3(4f, 1f, 4f);
        ground.GetComponent<Renderer>().material.color = new Color(0.22f, 0.31f, 0.20f);

        player = GameObject.CreatePrimitive(PrimitiveType.Capsule);
        player.name = "Player";
        player.transform.position = new Vector3(0f, 1f, -2f);
        player.GetComponent<Renderer>().material.color = new Color(0.22f, 0.55f, 0.85f);

        enemy = GameObject.CreatePrimitive(PrimitiveType.Capsule);
        enemy.name = "Wolf";
        enemy.transform.position = new Vector3(4f, 1f, 5f);
        enemy.transform.localScale = new Vector3(0.9f, 0.7f, 1.3f);
        enemy.GetComponent<Renderer>().material.color = new Color(0.55f, 0.18f, 0.16f);

        cameraGo = new GameObject("Main Camera");
        cameraGo.tag = "MainCamera";
        var cam = cameraGo.AddComponent<Camera>();
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = new Color(0.55f, 0.62f, 0.66f);
        cameraGo.transform.position = player.transform.position + new Vector3(0f, 4f, -7f);
        cameraGo.transform.LookAt(player.transform.position + Vector3.up * 1.2f);

        var sun = new GameObject("Sun");
        var light = sun.AddComponent<Light>();
        light.type = LightType.Directional;
        light.intensity = 1.1f;
        sun.transform.rotation = Quaternion.Euler(50f, -30f, 0f);

        crates = new GameObject[3];
        for (int i = 0; i < crates.Length; i++)
        {
            var crate = GameObject.CreatePrimitive(PrimitiveType.Cube);
            crate.name = "SupplyCrate" + i;
            crate.transform.position = new Vector3(-4f + i * 2.2f, 0.5f, 3f + i * 1.5f);
            crate.transform.localScale = new Vector3(0.8f, 0.8f, 0.8f);
            crate.GetComponent<Renderer>().material.color = new Color(0.53f, 0.36f, 0.18f);
            crates[i] = crate;
        }

        for (int i = 0; i < 8; i++)
        {
            float angle = i * Mathf.PI * 2f / 8f;
            var tree = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            tree.name = "Pine" + i;
            tree.transform.position = new Vector3(Mathf.Cos(angle) * 16f, 3f, Mathf.Sin(angle) * 16f);
            tree.transform.localScale = new Vector3(1.2f, 3f, 1.2f);
            tree.GetComponent<Renderer>().material.color = new Color(0.12f, 0.24f, 0.16f);
        }

        var banner = GameObject.CreatePrimitive(PrimitiveType.Cube);
        banner.name = "OutpostBanner";
        banner.transform.position = new Vector3(0f, 2f, 8f);
        banner.transform.localScale = new Vector3(0.2f, 4f, 0.2f);
        banner.GetComponent<Renderer>().material.color = new Color(0.70f, 0.55f, 0.20f);

        message = "Find the supplies, then return to the banner.";
        messageUntil = Time.time + 6f;
    }

    void Update()
    {
        if (player == null) return;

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

        bool attackPressed = Input.GetKeyDown(KeyCode.Space) || Input.GetMouseButtonDown(0) || pilotAttack;
        pilotAttack = false;
        if (attackPressed)
        {
            attackCount++;
            if (!enemyDead && enemy != null && Vector3.Distance(player.transform.position, enemy.transform.position) < 3.2f)
            {
                enemyHealth -= 20;
                message = "Hit! Wolf health " + Mathf.Max(0, enemyHealth);
                messageUntil = Time.time + 2f;
                if (enemyHealth <= 0)
                {
                    enemyDead = true;
                    enemy.SetActive(false);
                    message = "Wolf defeated.";
                    messageUntil = Time.time + 3f;
                }
            }
        }

        bool interactPressed = Input.GetKeyDown(KeyCode.E) || pilotInteract;
        pilotInteract = false;
        if (interactPressed)
        {
            for (int i = 0; i < crates.Length; i++)
            {
                if (crates[i] != null && Vector3.Distance(player.transform.position, crates[i].transform.position) < 2.4f)
                {
                    crates[i].SetActive(false);
                    quest = 1;
                    message = "Supplies recovered. Return to the banner.";
                    messageUntil = Time.time + 4f;
                }
            }
            if (quest == 1 && Vector3.Distance(player.transform.position, questBoardPosition) < 3f)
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
            if (distance < 8f && distance > 1.8f)
            {
                Vector3 direction = (player.transform.position - enemy.transform.position).normalized;
                enemy.transform.position += new Vector3(direction.x, 0f, direction.z) * 2.2f * Time.deltaTime;
            }
            if (distance <= 1.9f && enemyCooldown <= 0f)
            {
                health -= 10;
                enemyCooldown = 1.2f;
                message = "Wolf bite! Health " + Mathf.Max(0, health);
                messageUntil = Time.time + 2f;
                if (health <= 0)
                {
                    health = 100;
                    player.transform.position = new Vector3(0f, 1f, -2f);
                    message = "Respawned at the gate.";
                    messageUntil = Time.time + 3f;
                }
            }
        }

        if (Input.GetKeyDown(KeyCode.F5)) SaveGame();
        if (Input.GetKeyDown(KeyCode.F9)) LoadGame();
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
                return true;
            default:
                return false;
        }
    }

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
            objective = quest == 0
                ? "Recover the supplies (" + cratesRemaining + " crate(s) left), then report to the banner"
                : quest == 1
                    ? "Report to the banner"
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
                        ? "move toward the banner"
                        : enemyAlive ? "move toward the wolf" : "no objective remains",
                interact = quest == 0
                    ? "pick up a supply crate when within 2.4 m"
                    : quest == 1
                        ? "report at the banner when within 3 m"
                        : "no interaction remains",
                attack = enemyAlive ? "strike the wolf when within 3.2 m" : "no enemy remains",
                retreat = enemyAlive ? "back away from the wolf" : "no enemy remains",
                wait = "hold position and observe",
            },
        };
        return JsonUtility.ToJson(state);
    }

    void LateUpdate()
    {
        if (player == null || cameraGo == null) return;
        cameraGo.transform.position = player.transform.position + new Vector3(0f, 4f, -7f);
        cameraGo.transform.LookAt(player.transform.position + Vector3.up * 1.2f);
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

        GUI.Box(new Rect(12, 12, 310, 150), "");
        GUI.Label(new Rect(24, 20, 290, 30), "__PRODUCT_UPPER__ - PROTOTYPE", title);
        GUI.Label(new Rect(24, 54, 290, 22), "Health: " + Mathf.Max(0, health), normal);
        GUI.Label(new Rect(24, 78, 290, 22), "Objective: " + (quest == 0 ? "Find the supplies" : quest == 1 ? "Return to the banner" : "Complete"), normal);
        GUI.Label(new Rect(24, 102, 290, 22), "Wolf: " + (enemyDead ? "defeated" : Mathf.Max(0, enemyHealth) + " HP"), normal);
        GUI.Box(new Rect(12, Screen.height - 84, 620, 70), "");
        GUI.Label(new Rect(24, Screen.height - 76, 600, 22), "WASD move   Space/Click attack   E interact   F5 save   F9 load", normal);
        GUI.Label(new Rect(24, Screen.height - 52, 600, 22), "Prototype: primitives only. No final art, textures, or AI geometry.", normal);
        if (Time.time < messageUntil && !string.IsNullOrEmpty(message))
        {
            GUI.Label(new Rect(Screen.width / 2 - 210, 40, 420, 24), message, normal);
        }
    }

    void SaveGame()
    {
        var data = new SaveData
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
        var data = JsonUtility.FromJson<SaveData>(File.ReadAllText(path));
        if (data == null) return;
        player.transform.position = new Vector3(data.px, data.py, data.pz);
        health = data.health;
        quest = data.quest;
        message = "Loaded save.";
        messageUntil = Time.time + 3f;
    }
}