use serde::{Deserialize, Serialize};

/// Base URL of the mainnet REST API.
pub const MAINNET_REST_URL: &str = "https://api.calabi.xyz";

/// URL of the mainnet WebSocket feed.
pub const MAINNET_WS_URL: &str = "wss://api.calabi.xyz/ws";

/// The chain a transaction is signed for.
///
/// The envelope carries one byte: `1` for mainnet, `0` for every other chain.
/// A node refuses any other value.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(into = "u8", try_from = "u8")]
pub enum ChainId {
    /// Testnets and local chains.
    Testnet,
    Mainnet,
}

impl ChainId {
    pub const fn id(self) -> u8 {
        match self {
            Self::Testnet => 0,
            Self::Mainnet => 1,
        }
    }
}

impl From<ChainId> for u8 {
    fn from(chain: ChainId) -> Self {
        chain.id()
    }
}

impl TryFrom<u8> for ChainId {
    type Error = String;

    fn try_from(id: u8) -> Result<Self, Self::Error> {
        match id {
            0 => Ok(Self::Testnet),
            1 => Ok(Self::Mainnet),
            other => Err(format!("unknown chain id {other}")),
        }
    }
}
