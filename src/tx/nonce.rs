use std::{
    sync::atomic::{AtomicU64, Ordering},
    time::{SystemTime, UNIX_EPOCH},
};

static LAST: AtomicU64 = AtomicU64::new(0);

/// The next nonce of this process: the current unix time in milliseconds, or
/// one more than the previous nonce when the clock has not moved past it.
///
/// Nonces are per signer. The chain keeps a signer's last 100 and refuses one
/// more than a day from the block time. Several processes that sign with the
/// same key must not use this counter alone.
pub fn next() -> u64 {
    let now = unix_ms();
    let previous = LAST
        .fetch_update(Ordering::Relaxed, Ordering::Relaxed, |last| Some(now.max(last + 1)))
        .unwrap_or_else(|last| last);
    now.max(previous + 1)
}

pub(crate) fn unix_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |elapsed| elapsed.as_millis() as u64)
}
