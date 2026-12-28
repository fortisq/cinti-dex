// DexPilotBridge - loopback action bridge for live playtests and TypeSafe Jev.
//
// The bridge is opt-in: it starts only when DEX_BRIDGE_PORT is set, or when the
// player is launched with "-dex-bridge [port]" / "--dex-bridge=<port>". The
// server-side live-test runner sets DEX_BRIDGE_PORT for "bridge" and "jev" runs.
//
// Contract (docs/LIVE_PLAYTEST.md):
//   GET  /state -> {"player":..., "enemy":..., "objective":..., "actions":{...}}
//   POST /act   {"action":"approach","request_id":"..."} -> {"ok":true}
//
// The listener binds to 127.0.0.1 only and uses a raw TcpListener so it needs no
// Windows URL ACL / administrator rights. Network I/O runs on a background
// thread; Unity objects are only touched from Update() on the main thread.

#if !UNITY_WEBGL || UNITY_EDITOR

using System;
using System.Collections.Concurrent;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using UnityEngine;

public class DexPilotBridge : MonoBehaviour
{
    public const int DefaultPort = 8770;
    const int MaxRequestBytes = 64 * 1024;
    const int MaxLineBytes = 8 * 1024;

    [Serializable]
    class ActRequest
    {
        public string action;
        public string request_id;
    }

    GameBootstrap bootstrap;
    TcpListener listener;
    Thread thread;
    volatile bool running;
    int port;

    readonly ConcurrentQueue<string> pendingActions = new ConcurrentQueue<string>();
    readonly object stateLock = new object();
    string stateJson = "{\"ready\":false}";

    void Awake()
    {
        bootstrap = GetComponent<GameBootstrap>();
    }

    void Start()
    {
        int configuredPort;
        if (!TryReadPort(out configuredPort))
        {
            return;
        }
        try
        {
            listener = new TcpListener(IPAddress.Loopback, configuredPort);
            listener.Start();
            port = ((IPEndPoint)listener.LocalEndpoint).Port;
            running = true;
            thread = new Thread(Serve)
            {
                IsBackground = true,
                Name = "DexPilotBridge",
            };
            thread.Start();
            Debug.Log("DEX_PILOT_BRIDGE url=http://127.0.0.1:" + port);
        }
        catch (Exception error)
        {
            running = false;
            Debug.LogError("DEX_PILOT_BRIDGE failed to start on 127.0.0.1:" +
                           configuredPort + ": " + error.Message);
        }
    }

    static bool TryReadPort(out int port)
    {
        port = 0;
        string environment = Environment.GetEnvironmentVariable("DEX_BRIDGE_PORT");
        if (!string.IsNullOrEmpty(environment))
        {
            if (TryParsePort(environment, out port))
            {
                return true;
            }
            Debug.LogError("DEX_PILOT_BRIDGE invalid DEX_BRIDGE_PORT=" + environment);
            return false;
        }

        string[] args = Environment.GetCommandLineArgs();
        for (int i = 0; i < args.Length; i++)
        {
            string arg = args[i];
            if (arg == "-dex-bridge" || arg == "--dex-bridge")
            {
                port = DefaultPort;
                if (i + 1 < args.Length && TryParsePort(args[i + 1], out port))
                {
                    return true;
                }
                return true;
            }
            const string prefix = "--dex-bridge=";
            if (arg.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
            {
                return TryParsePort(arg.Substring(prefix.Length), out port);
            }
        }
        return false;
    }

    static bool TryParsePort(string value, out int port)
    {
        if (int.TryParse((value ?? "").Trim(), out port) && port > 0 && port <= 65535)
        {
            return true;
        }
        port = 0;
        return false;
    }

    void Update()
    {
        if (!running)
        {
            return;
        }

        string action;
        while (pendingActions.TryDequeue(out action))
        {
            if (bootstrap != null)
            {
                bootstrap.ApplyPilotAction(action);
            }
        }

        if (bootstrap != null)
        {
            string json = bootstrap.PilotStateJson();
            lock (stateLock)
            {
                stateJson = json;
            }
        }
    }

    void OnDestroy()
    {
        Stop();
    }

    void OnApplicationQuit()
    {
        Stop();
    }

    void Stop()
    {
        running = false;
        TcpListener current = listener;
        listener = null;
        if (current != null)
        {
            try
            {
                current.Stop();
            }
            catch (Exception)
            {
                // Shutdown races are harmless.
            }
        }
        Thread worker = thread;
        thread = null;
        if (worker != null && worker.IsAlive)
        {
            try
            {
                worker.Join(500);
            }
            catch (Exception)
            {
                // Never block shutdown on the bridge thread.
            }
        }
    }

    void Serve()
    {
        while (running)
        {
            TcpClient client = null;
            try
            {
                client = listener.AcceptTcpClient();
            }
            catch (SocketException)
            {
                if (!running)
                {
                    return;
                }
                continue;
            }
            catch (ObjectDisposedException)
            {
                return;
            }
            catch (Exception error)
            {
                if (running)
                {
                    Debug.LogWarning("DEX_PILOT_BRIDGE accept error: " + error.Message);
                }
                continue;
            }

            try
            {
                client.NoDelay = true;
                client.ReceiveTimeout = 5000;
                client.SendTimeout = 5000;
                using (NetworkStream stream = client.GetStream())
                {
                    Handle(stream);
                }
            }
            catch (Exception error)
            {
                if (running)
                {
                    Debug.LogWarning("DEX_PILOT_BRIDGE request error: " + error.Message);
                }
            }
            finally
            {
                try
                {
                    client.Close();
                }
                catch (Exception)
                {
                    // Ignore close races.
                }
            }
        }
    }

    void Handle(NetworkStream stream)
    {
        string requestLine = ReadLine(stream);
        if (string.IsNullOrEmpty(requestLine))
        {
            return;
        }

        string[] parts = requestLine.Split(' ');
        if (parts.Length < 2)
        {
            WriteJson(stream, 400, "{\"ok\":false,\"error\":\"bad request line\"}");
            return;
        }

        string method = parts[0].ToUpperInvariant();
        string path = parts[1].Split('?')[0];

        int contentLength = 0;
        string header;
        while (!string.IsNullOrEmpty(header = ReadLine(stream)))
        {
            int colon = header.IndexOf(':');
            if (colon <= 0)
            {
                continue;
            }
            string name = header.Substring(0, colon).Trim();
            string value = header.Substring(colon + 1).Trim();
            if (name.Equals("Content-Length", StringComparison.OrdinalIgnoreCase))
            {
                int.TryParse(value, out contentLength);
            }
        }

        if (contentLength < 0 || contentLength > MaxRequestBytes)
        {
            WriteJson(stream, 413, "{\"ok\":false,\"error\":\"request body too large\"}");
            return;
        }

        string body = "";
        if (contentLength > 0)
        {
            byte[] buffer = new byte[contentLength];
            int read = 0;
            while (read < contentLength)
            {
                int chunk = stream.Read(buffer, read, contentLength - read);
                if (chunk <= 0)
                {
                    break;
                }
                read += chunk;
            }
            body = Encoding.UTF8.GetString(buffer, 0, read);
        }

        if (method == "OPTIONS")
        {
            WriteJson(stream, 204, "");
            return;
        }

        if (method == "GET" && (path == "/state" || path == "/"))
        {
            string json;
            lock (stateLock)
            {
                json = stateJson;
            }
            WriteJson(stream, 200, json);
            return;
        }

        if (method == "GET" && path == "/health")
        {
            WriteJson(stream, 200, "{\"ok\":true,\"port\":" + port +
                                   ",\"ready\":" + (bootstrap != null && bootstrap.PilotReady() ? "true" : "false") + "}");
            return;
        }

        if (method == "POST" && path == "/act")
        {
            ActRequest request = null;
            try
            {
                request = JsonUtility.FromJson<ActRequest>(body);
            }
            catch (Exception error)
            {
                WriteJson(stream, 400, "{\"ok\":false,\"error\":\"invalid json: " +
                                       Escape(error.Message) + "\"}");
                return;
            }

            string action = request == null ? "" : (request.action ?? "").Trim().ToLowerInvariant();
            if (!GameBootstrap.IsPilotAction(action))
            {
                WriteJson(stream, 400, "{\"ok\":false,\"error\":\"unknown action\",\"action\":\"" +
                                       Escape(action) + "\"}");
                return;
            }

            pendingActions.Enqueue(action);
            WriteJson(stream, 200, "{\"ok\":true,\"action\":\"" + Escape(action) +
                                   "\",\"request_id\":\"" + Escape(request.request_id ?? "") + "\"}");
            return;
        }

        WriteJson(stream, 404, "{\"ok\":false,\"error\":\"not found\"}");
    }

    static string ReadLine(NetworkStream stream)
    {
        var line = new StringBuilder();
        while (line.Length <= MaxLineBytes)
        {
            int value = stream.ReadByte();
            if (value < 0)
            {
                return line.Length == 0 ? null : line.ToString();
            }
            if (value == '\n')
            {
                return line.ToString().TrimEnd('\r');
            }
            line.Append((char)value);
        }
        return null;
    }

    static string Escape(string value)
    {
        if (string.IsNullOrEmpty(value))
        {
            return "";
        }
        return value.Replace("\\", "\\\\").Replace("\"", "\\\"")
                    .Replace("\r", "\\r").Replace("\n", "\\n");
    }

    void WriteJson(NetworkStream stream, int status, string json)
    {
        byte[] payload = Encoding.UTF8.GetBytes(json ?? "");
        string reason = status == 200 ? "OK" :
                        status == 204 ? "No Content" :
                        status == 400 ? "Bad Request" :
                        status == 404 ? "Not Found" :
                        status == 413 ? "Payload Too Large" : "Error";
        string head = "HTTP/1.1 " + status + " " + reason + "\r\n" +
                      "Content-Type: application/json; charset=utf-8\r\n" +
                      "Content-Length: " + payload.Length + "\r\n" +
                      "Access-Control-Allow-Origin: *\r\n" +
                      "Access-Control-Allow-Headers: Content-Type\r\n" +
                      "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n" +
                      "Cache-Control: no-store\r\n" +
                      "Connection: close\r\n\r\n";
        byte[] header = Encoding.ASCII.GetBytes(head);
        stream.Write(header, 0, header.Length);
        if (payload.Length > 0)
        {
            stream.Write(payload, 0, payload.Length);
        }
        stream.Flush();
    }
}

#endif