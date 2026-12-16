using System.Reflection;
using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// ATLAS_LIVE_DRIVE=1: test driver for a fight against a real local server (plan §5.4). It runs first every frame and owns
    /// its own death and revival timing from the server's alive flag; HeroStateLog only reads and never feeds it.
    /// Presses attack every 0.3 s, alive and dead (dead presses are refused by the game, as a real player's would be).
    /// After revival: 2 s still, 2 s stick forward, then quits 0 at revival + 5 s. No revival within
    /// ATLAS_LIVE_TIMEOUT_SEC (default 240, never below 180) quits 1.
    /// </summary>
    public partial class HeroLiveDriver : Node
    {
        const string Tag = "[HeroLiveDriver]";
        const BindingFlags F = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;
        double _t, _press, _deadAt = -1, _revAt = -1, _timeout;
        bool _wasAlive = true;

        public static bool Requested() => OS.GetEnvironment("ATLAS_LIVE_DRIVE") == "1";

        public override void _Ready()
        {
            ProcessPriority = -100000;
            _timeout = double.TryParse(OS.GetEnvironment("ATLAS_LIVE_TIMEOUT_SEC"), out double s) && double.IsFinite(s) ? System.Math.Max(180, s) : 240;
            GD.Print($"{Tag} start, timeout {_timeout:F0} s");
        }

        public override void _Process(double delta)
        {
            _t += delta;
            if (_t > _timeout)
                Fail($"timeout (dead at {_deadAt:F2}, revived at {_revAt:F2})");
            else if (GetParent() is not VerticalSliceRoot v)
                Fail("not under VerticalSliceRoot");
            else
            {
                try { Step(v, delta); }
                catch (System.Exception e) { Fail($"{e.GetType().Name}: {e.Message}"); }
            }
        }

        void Fail(string why)
        {
            SetProcess(false);
            GD.Print($"{Tag} t={_t:F2} FAIL {why}");
            GetTree().Quit(1);
        }

        void Step(VerticalSliceRoot v, double delta)
        {
            EntityManager em = v.Entities;
            if (!em.HasOwnPlayerState)
            {
                // A lost or reset connection is never a revival.
                if (_deadAt >= 0 && _revAt < 0)
                    Fail("own player state lost while dead");
                return;
            }
            bool alive = em.OwnPlayerAlive;
            if (!alive && _wasAlive && _deadAt < 0)
            {
                _deadAt = _t;
                GD.Print($"{Tag} t={_t:F2} server says dead");
            }
            if (alive && !_wasAlive && _deadAt >= 0 && _revAt < 0)
            {
                _revAt = _t;
                GD.Print($"{Tag} t={_t:F2} server says alive, delay {_revAt - _deadAt:F2} s");
            }
            _wasAlive = alive;

            _press += delta;
            if (_press >= 0.3 && _revAt < 0)
            {
                _press = 0;
                typeof(VerticalSliceRoot).GetMethod("TriggerAttack", F)!.Invoke(v, null);
            }
            if (_revAt >= 0)
            {
                double s = _t - _revAt;
                typeof(VerticalSliceRoot).GetField("_touchMoveIntent", F)!.SetValue(v, s > 2 && s < 4 ? new Vector2(0f, -1f) : Vector2.Zero);
                if (s > 5)
                {
                    SetProcess(false);
                    GD.Print($"{Tag} t={_t:F2} done");
                    GetTree().Quit(0);
                }
            }
        }
    }
}
