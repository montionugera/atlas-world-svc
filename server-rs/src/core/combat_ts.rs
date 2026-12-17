//! `[combat-ts]` log lines that pair server combat events with client video time.
//! Wall and monotonic time here are for the log only: the simulation never reads them (it runs on `SimClock`).

use std::sync::OnceLock;
use std::time::{Instant, SystemTime, UNIX_EPOCH};

static PROCESS_START: OnceLock<Instant> = OnceLock::new();

/// Pins `mono_ms = 0` to server start. Without it, zero is the first logged event.
pub fn mark_process_start() {
    PROCESS_START.get_or_init(Instant::now);
}

#[cfg(test)]
thread_local! {
    /// Lines emitted on this test thread, so sim-level tests can assert on real emit calls.
    pub static CAPTURED: std::cell::RefCell<Vec<String>> = const { std::cell::RefCell::new(Vec::new()) };
}

/// Logs `[combat-ts] event=<event> player=<player> tick=<tick> utc=<RFC3339 ms Z> mono_ms=<ms> <detail>`
/// under the `combat_ts` tracing target (`RUST_LOG=info,combat_ts=off` silences it).
pub fn emit(event: &str, player: &str, tick: u32, detail: &str) {
    if !cfg!(test) && !tracing::enabled!(target: "combat_ts", tracing::Level::INFO) {
        return;
    }
    let mono_ms = PROCESS_START
        .get_or_init(Instant::now)
        .elapsed()
        .as_millis();
    let unix_ms = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_millis());
    let line = line(event, player, tick, unix_ms, mono_ms, detail);
    #[cfg(test)]
    CAPTURED.with(|c| c.borrow_mut().push(line.clone()));
    tracing::info!(target: "combat_ts", "{}", line);
}

pub fn line(
    event: &str,
    player: &str,
    tick: u32,
    unix_ms: u128,
    mono_ms: u128,
    detail: &str,
) -> String {
    let base = format!(
        "[combat-ts] event={event} player={player} tick={tick} utc={} mono_ms={mono_ms}",
        rfc3339_ms(unix_ms)
    );
    if detail.is_empty() {
        base
    } else {
        format!("{base} {detail}")
    }
}

/// UTC `YYYY-MM-DDTHH:MM:SS.mmmZ` from Unix milliseconds (civil-from-days, proleptic Gregorian).
pub fn rfc3339_ms(unix_ms: u128) -> String {
    let secs = (unix_ms / 1000) as i64;
    let (days, sod) = (secs.div_euclid(86_400), secs.rem_euclid(86_400));
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = yoe + era * 400 + i64::from(month <= 2);
    format!(
        "{year:04}-{month:02}-{day:02}T{:02}:{:02}:{:02}.{:03}Z",
        sod / 3600,
        sod % 3600 / 60,
        sod % 60,
        unix_ms % 1000
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rfc3339_ms_matches_known_instants() {
        assert_eq!(rfc3339_ms(0), "1970-01-01T00:00:00.000Z");
        assert_eq!(rfc3339_ms(951_782_400_123), "2000-02-29T00:00:00.123Z");
        assert_eq!(rfc3339_ms(1_709_208_000_999), "2024-02-29T12:00:00.999Z");
        assert_eq!(rfc3339_ms(1_766_000_000_123), "2025-12-17T19:33:20.123Z");
    }

    #[test]
    fn line_has_the_frozen_prefix_and_optional_detail() {
        assert_eq!(
            line("player_death", "live1", 42, 1_766_000_000_123, 2_100, ""),
            "[combat-ts] event=player_death player=live1 tick=42 utc=2025-12-17T19:33:20.123Z mono_ms=2100"
        );
        assert_eq!(
            line("melee_hit", "live1", 7, 0, 5, "role=victim other=mob-1 amount=4.0"),
            "[combat-ts] event=melee_hit player=live1 tick=7 utc=1970-01-01T00:00:00.000Z mono_ms=5 role=victim other=mob-1 amount=4.0"
        );
    }

    #[derive(Clone, Default)]
    struct Buf(std::sync::Arc<std::sync::Mutex<Vec<u8>>>);
    impl std::io::Write for Buf {
        fn write(&mut self, b: &[u8]) -> std::io::Result<usize> {
            self.0.lock().unwrap().extend_from_slice(b);
            Ok(b.len())
        }
        fn flush(&mut self) -> std::io::Result<()> {
            Ok(())
        }
    }

    fn printed(filter: &str) -> String {
        let buf = Buf::default();
        let sub = tracing_subscriber::fmt()
            .with_env_filter(tracing_subscriber::EnvFilter::new(filter))
            .with_writer({
                let b = buf.clone();
                move || b.clone()
            })
            .finish();
        tracing::subscriber::with_default(sub, || emit("player_death", "p1", 3, ""));
        let out = String::from_utf8(buf.0.lock().unwrap().clone()).unwrap();
        out
    }

    #[test]
    fn main_default_filter_prints_and_target_off_silences() {
        assert!(printed("info,server_rs=debug").contains("[combat-ts] event=player_death"));
        assert!(printed("info,combat_ts=off").is_empty());
    }
}
