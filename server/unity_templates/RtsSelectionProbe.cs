// DEX integration probe for the lexonegit/Unity-RTS-Selection module.
//
// The upstream module supplies the selection logic, ISelectable contract and
// RTSUnit component. This probe creates a small playable selection drill in the
// existing pilot scene, and exposes deterministic hooks for the DEX bridge and
// screenshot path. Unit meshes are built by hand so the release geometry scan
// stays clean.

using System.Collections.Generic;
using UnityEngine;

public class RtsSelectionProbe : MonoBehaviour
{
    [System.Serializable]
    public class UnitSnapshot
    {
        public string name;
        public float screen_x;
        public float screen_y;
        public bool selected;
    }

    public bool SelectionMode = true;

    RTSSelection selection;
    readonly List<RTSUnit> units = new List<RTSUnit>();
    int nextIndex;

    public int SelectedCount
    {
        get { return selection == null ? 0 : selection.toBeSelected.Count; }
    }

    void Start()
    {
        BuildSelectionRig();
        BuildUnits();
        Debug.Log("RTS_SELECTION_READY units=" + units.Count +
                  " module=MOD-lexonegit-unity-rts-selection");
    }

    void BuildSelectionRig()
    {
        GameObject rig = new GameObject("RTS Selection Rig");
        rig.transform.SetParent(transform, false);
        selection = rig.AddComponent<RTSSelection>();

        MeshCollider collider = rig.AddComponent<MeshCollider>();
        collider.convex = true;
        collider.isTrigger = true;

        Rigidbody body = rig.AddComponent<Rigidbody>();
        body.isKinematic = true;
        body.useGravity = false;

        GameObject rect = new GameObject("RTS Selection Rect");
        rect.transform.SetParent(transform, false);
        RectTransform rectTransform = rect.AddComponent<RectTransform>();
        rectTransform.anchorMin = Vector2.zero;
        rectTransform.anchorMax = Vector2.zero;
        rectTransform.pivot = new Vector2(0.5f, 0.5f);
        rect.SetActive(false);

        selection.selectionCollider = collider;
        selection.selectionRect = rectTransform;
        selection.team = -1;
        selection.raycastLayerMask = ~0;
        selection.raycastMaxDistance = 500f;
        selection.minSelectionSize = 4;
        selection.singleSelectionRadius = 0f;
        selection.defaultModeStartBehavior = RTSSelection.DefaultModeStartBehavior.Clear;
    }

    void BuildUnits()
    {
        GameObject player = GameObject.Find("PlayerSpawn");
        Vector3 origin = player != null
            ? player.transform.position
            : new Vector3(0f, 0f, -9f);
        Vector3[] offsets =
        {
            new Vector3(-4.2f, 0.75f, 3.8f),
            new Vector3(-1.8f, 0.75f, 4.6f),
            new Vector3(3.8f, 0.75f, 3.8f),
            new Vector3(2.0f, 0.75f, 2.8f),
        };
        Mesh cube = CreateCubeMesh();
        Shader shader = Shader.Find("Standard");
        if (shader == null) shader = Shader.Find("Unlit/Color");
        if (shader == null) shader = Shader.Find("Sprites/Default");
        for (int i = 0; i < offsets.Length; i++)
        {
            GameObject go = new GameObject("RTSUnit_" + (i + 1));
            go.transform.SetParent(transform, false);
            go.transform.position = origin + offsets[i];
            go.transform.localScale = new Vector3(1.15f, 1.5f, 1.15f);

            MeshFilter filter = go.AddComponent<MeshFilter>();
            filter.sharedMesh = cube;
            MeshRenderer renderer = go.AddComponent<MeshRenderer>();
            Material material = new Material(shader);
            material.color = new Color(0.23f, 0.66f, 0.86f);
            renderer.material = material;

            BoxCollider box = go.AddComponent<BoxCollider>();
            box.size = Vector3.one;
            RTSUnit unit = go.AddComponent<RTSUnit>();
            unit.team = -1;
            units.Add(unit);
        }
    }

    static Mesh CreateCubeMesh()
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
            0, 1, 2, 0, 2, 3,
            4, 6, 5, 4, 7, 6,
            4, 5, 1, 4, 1, 0,
            3, 2, 6, 3, 6, 7,
            1, 5, 6, 1, 6, 2,
            4, 0, 3, 4, 3, 7,
        };
        Mesh mesh = new Mesh();
        mesh.name = "DexRtsUnitCube";
        mesh.vertices = vertices;
        mesh.triangles = triangles;
        mesh.RecalculateNormals();
        mesh.RecalculateBounds();
        return mesh;
    }

    void Update()
    {
        if (!SelectionMode || selection == null)
        {
            return;
        }
        if (Input.GetKeyDown(KeyCode.F2))
        {
            SelectionMode = false;
            Debug.Log("RTS_SELECTION_MODE off");
            return;
        }
        if (Input.GetMouseButtonDown(0))
        {
            RTSSelection.SelectionModifier mode = RTSSelection.SelectionModifier.Default;
            if (Input.GetKey(KeyCode.LeftShift)) mode = RTSSelection.SelectionModifier.Additive;
            else if (Input.GetKey(KeyCode.LeftControl)) mode = RTSSelection.SelectionModifier.Subtractive;
            selection.BeginSelection(mode);
        }
        if (Input.GetMouseButtonUp(0) && selection.selecting)
        {
            selection.ConfirmSelection();
            Debug.Log("RTS_SELECTION selected=" + SelectedCount);
        }
    }

    public void SelectNext()
    {
        if (units.Count == 0) return;
        int index = nextIndex % units.Count;
        nextIndex++;
        SelectUnit(index, "bridge");
    }

    public void SelectUnitForScreenshot(int index)
    {
        if (units.Count == 0) return;
        SelectUnit(Mathf.Clamp(index, 0, units.Count - 1), "screenshot");
    }

    public UnitSnapshot[] SnapshotUnits()
    {
        Camera camera = Camera.main;
        UnitSnapshot[] snapshots = new UnitSnapshot[units.Count];
        for (int i = 0; i < units.Count; i++)
        {
            RTSUnit unit = units[i];
            Vector3 point = camera != null
                ? camera.WorldToScreenPoint(unit.transform.position + Vector3.up * 0.2f)
                : Vector3.zero;
            snapshots[i] = new UnitSnapshot
            {
                name = unit.name,
                screen_x = point.x,
                screen_y = Screen.height - point.y,
                selected = selection != null && selection.toBeSelected.Contains(unit),
            };
        }
        return snapshots;
    }

    void SelectUnit(int index, string source)
    {
        RTSUnit unit = units[index];
        if (unit == null) return;
        if (!selection.toBeSelected.Contains(unit))
        {
            selection.toBeSelected.Add(unit);
        }
        unit.Select();
        Debug.Log("RTS_SELECTION_" + source.ToUpperInvariant() +
                  " unit=" + unit.name + " selected=" + SelectedCount);
    }

    void OnGUI()
    {
        GUIStyle style = new GUIStyle(GUI.skin.label);
        style.fontSize = 14;
        style.normal.textColor = Color.white;
        GUI.Label(new Rect(Screen.width - 420, 12, 408, 22),
                  "RTS selection: drag to select, Shift add, Ctrl remove", style);
        GUI.Label(new Rect(Screen.width - 420, 34, 408, 22),
                  "Selected units: " + SelectedCount, style);

        if (selection == null || selection.selectionRect == null ||
            !selection.selecting || !selection.multiSelecting)
        {
            return;
        }
        RectTransform rect = selection.selectionRect;
        float width = rect.sizeDelta.x;
        float height = rect.sizeDelta.y;
        float left = rect.anchoredPosition.x - width * 0.5f;
        float top = Screen.height - (rect.anchoredPosition.y + height * 0.5f);
        Color previous = GUI.color;
        GUI.color = new Color(0.25f, 0.9f, 0.55f, 0.18f);
        GUI.DrawTexture(new Rect(left, top, width, height), Texture2D.whiteTexture);
        GUI.color = previous;
    }
}