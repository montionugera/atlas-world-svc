using System;
using Godot;
using Atlas.Protocol;

namespace AtlasWorld.Client.Net
{
    /// <summary>
    /// Native Godot WebSocket client for server-rs.
    /// Uses Godot's built-in WebSocketPeer to communicate with the Rust backend via FlatBuffers.
    /// Runs seamlessly across PC, macOS, Android, and iOS.
    /// </summary>
    public partial class ServerRsConnection : Node
    {
        [Signal]
        public delegate void ConnectedEventHandler();

        [Signal]
        public delegate void DisconnectedEventHandler(int code, string reason);

        [Signal]
        public delegate void SnapshotReceivedEventHandler(int tick, ulong serverTimeMs, int entityCount);

        /// <summary>
        /// Zero-copy callback carrying the full FlatBuffers <see cref="WorldSnapshot"/> struct
        /// so <see cref="World.EntityManager"/> or <see cref="VerticalSliceRoot"/> can read
        /// all EntityDelta and GameEvent entries directly.
        /// </summary>
        public event Action<WorldSnapshot>? RawSnapshotReceived;

        private readonly WebSocketPeer _peer = new();
        private string _targetUrl = "ws://127.0.0.1:2567/ws";
        // At most 28.6 moves/s, each followed by at most one stop: under the server's 60 packets/s bucket.
        private const ulong StreamIntervalMs = 35;
        private ulong _nextStreamMs;
        private WebSocketPeer.State _lastState = WebSocketPeer.State.Closed;

        public bool IsConnectedToHost => TestTransport != null || _peer.GetReadyState() == WebSocketPeer.State.Open;

        /// Probe seams: a recording sender (moveX, moveY, attack) -> accepted, and the stream clock.
        internal Func<float, float, bool, bool>? TestTransport;
        internal Func<ulong>? TestClockMs;

        private bool _deliveredMoving;
        /// The server keeps swinging after a delivered attack until it accepts a packet without one.
        internal bool AttackReleasePending { get; private set; }
        private (uint Id, float X, float Y)? _pendingStop;

        /// <summary>Session name parsed from the endpoint token (e.g. "mont-ipad").</summary>
        public string SessionName { get; private set; } = "mont-ipad";

        /// <summary>FNV-1a 32-bit wire entity ID for this client's own player avatar on server-rs.</summary>
        public uint LocalWireId { get; private set; } = PacketCodec.Fnv1a32("mont-ipad");

        public override void _Ready()
        {
            // Configure binary buffer limit (up to 256 KB)
            _peer.InboundBufferSize = 262144;
            _peer.OutboundBufferSize = 262144;
        }

        public Error ConnectToHost(string url)
        {
            ForgetMovement();
            _targetUrl = url;
            SessionName = PacketCodec.ExtractSessionName(url);
            LocalWireId = PacketCodec.Fnv1a32(SessionName);

            GD.Print($"[ServerRsConnection] Connecting to: {_targetUrl} (session={SessionName}, wireId={LocalWireId})");
            Error err = _peer.ConnectToUrl(_targetUrl);
            if (err != Error.Ok)
            {
                GD.PrintErr($"[ServerRsConnection] Failed to initiate connection: {err}");
            }
            return err;
        }

        public void DisconnectFromHost(int code = 1000, string reason = "Normal Closure")
        {
            if (_peer.GetReadyState() != WebSocketPeer.State.Closed)
            {
                _peer.Close(code, reason);
            }
        }

        public override void _Process(double delta)
        {
            _peer.Poll();
            var state = _peer.GetReadyState();

            if (state != _lastState)
            {
                GD.Print($"[ServerRsConnection] State changed: {_lastState} -> {state}");
                if (state == WebSocketPeer.State.Open)
                {
                    // Send initial bootstrap input frame so server-rs spawns our player avatar on the next tick
                    SendInput(0f, 0f);
                    EmitSignal(SignalName.Connected);
                }
                else if (state == WebSocketPeer.State.Closed)
                {
                    ForgetMovement();
                    int code = _peer.GetCloseCode();
                    string reason = _peer.GetCloseReason();
                    EmitSignal(SignalName.Disconnected, code, reason);
                }
                _lastState = state;
            }

            FlushPendingStop();

            if (state == WebSocketPeer.State.Open)
            {
                while (_peer.GetAvailablePacketCount() > 0)
                {
                    byte[] packet = _peer.GetPacket();
                    ProcessInboundPacket(packet);
                }
            }
        }

        private void ProcessInboundPacket(byte[] packet)
        {
            try
            {
                WorldSnapshot snapshot = PacketCodec.DecodeSnapshot(packet);
                int entityCount = snapshot.EntitiesLength;
                RawSnapshotReceived?.Invoke(snapshot);
                EmitSignal(SignalName.SnapshotReceived, (int)snapshot.Tick, snapshot.ServerTimeMs, entityCount);
            }
            catch (Exception ex)
            {
                GD.PrintErr($"[ServerRsConnection] Packet decode error: {ex.Message}");
            }
        }

        // Slots stay on a fixed schedule, so frame quantisation does not lower the steady rate.
        private bool TryTakeStreamSlot(ulong nowMs)
        {
            if (nowMs < _nextStreamMs) return false;
            _nextStreamMs = (nowMs > _nextStreamMs + StreamIntervalMs ? nowMs : _nextStreamMs) + StreamIntervalMs;
            return true;
        }

        /// <summary>
        /// Halts the server copy and releases a held attack. Does nothing when neither is outstanding, which keeps
        /// move/stop flicker inside the packet budget. A rejected stop is retried until accepted or disconnect.
        /// </summary>
        public void SendStop(uint targetId = 0, float targetX = 0f, float targetY = 0f)
        {
            if (_deliveredMoving || AttackReleasePending)
                SendInput(0f, 0f, targetId: targetId, targetX: targetX, targetY: targetY);
        }

        internal void FlushPendingStop()
        {
            if (_pendingStop is { } stop)
                SendStop(stop.Id, stop.X, stop.Y);
        }

        internal void ForgetMovement()
        {
            AttackReleasePending = false;
            _deliveredMoving = false;
            _pendingStop = null;
        }

        /// <summary>
        /// Sends movement and action intent to server-rs encoded as a FlatBuffers ClientInput.
        /// Per-frame movement passes <paramref name="stream"/>: it is capped below 30 packets/s, because the server drops
        /// everything past 60/s per connection, attack presses included.
        /// </summary>
        public bool SendInput(
            float moveX,
            float moveY,
            bool attack = false,
            byte skillSlot = 0,
            uint targetId = 0,
            float targetX = 0f,
            float targetY = 0f,
            bool respawn = false,
            bool stream = false)
        {
            if (!IsConnectedToHost) return false;
            if (stream)
            {
                if (!TryTakeStreamSlot(TestClockMs?.Invoke() ?? Time.GetTicksMsec())) return false;
            }

            bool delivered = TestTransport?.Invoke(moveX, moveY, attack)
                ?? _peer.PutPacket(PacketCodec.EncodeClientInput(
                    moveX,
                    moveY,
                    attack,
                    skillSlot,
                    targetId,
                    targetX,
                    targetY,
                    respawn)) == Error.Ok;
            bool moving = moveX != 0f || moveY != 0f;
            if (delivered)
            {
                _deliveredMoving = moving;
                AttackReleasePending = attack;
                _pendingStop = null;
            }
            else if (!moving && !attack && (_deliveredMoving || AttackReleasePending))
            {
                _pendingStop = (targetId, targetX, targetY);
            }
            return delivered;
        }
    }
}
