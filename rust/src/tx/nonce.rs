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
    // Not `fetch_update`: Rust 1.100 deprecates it, and its replacement
    // `try_update` is newer than this crate's `rust-version`.
    let mut last = LAST.load(Ordering::Relaxed);
    loop {
        let nonce = now.max(last + 1);
        match LAST.compare_exchange_weak(last, nonce, Ordering::Relaxed, Ordering::Relaxed) {
            Ok(_) => return nonce,
            Err(current) => last = current,
        }
    }
}

pub(crate) fn unix_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |elapsed| elapsed.as_millis() as u64)
}
