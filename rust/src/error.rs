use std::{fmt, time::Duration};

use alloy_primitives::{Address, B256};
use serde::{Deserialize, Deserializer, Serialize, Serializer};
use serde_json::Value;

use crate::types::FailedTransaction;

/// Errors of this crate.
#[derive(Debug, thiserror::Error)]
#[non_exhaustive]
pub enum Error {
    /// The server refused the request. For a transaction, nothing happened
    /// and its nonce is not used.
    #[error(transparent)]
    Api(Box<ApiError>),

    /// The transaction committed but its payload failed. Its nonce is used:
    /// a retry must be signed again with a new nonce.
    #[error("transaction {} failed: {}", .0.hash, .0.error)]
    Failed(Box<FailedTransaction>),

    /// A non-2xx answer without an error body: an unknown route, or a page
    /// from a proxy.
    #[error("unexpected http status {0}")]
    Status(u16),

    #[error("signing failed: {0}")]
    Signer(#[from] alloy_signer::Error),

    #[error("bcs: {0}")]
    Bcs(#[from] calabi_bcs::Error),

    /// Signed bytes that do not hold a transaction.
    #[error("malformed signed bytes: {0}")]
    MalformedBytes(&'static str),

    #[error("json: {0}")]
    Json(#[from] serde_json::Error),

    #[error("invalid url: {0}")]
    Url(#[from] url::ParseError),

    #[cfg(feature = "rest")]
    #[error("http: {0}")]
    Http(#[from] reqwest::Error),

    #[cfg(feature = "ws")]
    #[error("websocket: {0}")]
    WebSocket(#[from] Box<tokio_tungstenite::tungstenite::Error>),
}

impl Error {
    /// The API error code, when the server answered with one.
    pub fn code(&self) -> Option<&ErrorCode> {
        match self {
            Self::Api(error) => Some(&error.details.error.code),
            Self::Failed(failed) => Some(&failed.error.error.code),
            _ => None,
        }
    }
}

#[cfg(feature = "ws")]
impl From<tokio_tungstenite::tungstenite::Error> for Error {
    fn from(error: tokio_tungstenite::tungstenite::Error) -> Self {
        Self::WebSocket(Box::new(error))
    }
}

/// An error answer of the API.
#[derive(Clone, Debug, PartialEq, Eq, thiserror::Error)]
#[error("{}{details}", .status.map(|status| format!("{status} ")).unwrap_or_default())]
pub struct ApiError {
    /// HTTP status. `None` for an outcome embedded in another response.
    pub status: Option<u16>,
    /// How long to wait before the next request, sent with `429 rateLimited`.
    pub retry_after: Option<Duration>,
    pub details: ErrorDetails,
}

/// The error object every error response, result and frame uses.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ExchangeErrorView {
    pub code: ErrorCode,
    /// A fixed text per code. Match on [`code`](Self::code), not on this.
    pub message: String,
    /// The values of the condition, such as `required` and `available`.
    pub data: Option<Value>,
}

impl fmt::Display for ExchangeErrorView {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{} ({})", self.code, self.message)?;
        if let Some(data) = &self.data {
            write!(f, " {data}")?;
        }
        Ok(())
    }
}

/// An error about a transaction, or about a request when all three
/// transaction fields are `None`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ErrorDetails {
    pub hash: Option<B256>,
    /// The envelope account, not the signer.
    pub account: Option<Address>,
    pub nonce: Option<u64>,
    #[serde(flatten)]
    pub error: ExchangeErrorView,
}

impl fmt::Display for ErrorDetails {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        self.error.fmt(f)?;
        if let Some(hash) = self.hash {
            write!(f, ", transaction {hash}")?;
        }
        Ok(())
    }
}

macro_rules! error_codes {
    ($($(#[$attr:meta])* $variant:ident = $code:literal,)+) => {
        /// The `code` of an API error. Codes are unique across the API, so
        /// a client matches on the code alone.
        #[derive(Clone, Debug, PartialEq, Eq, Hash)]
        #[non_exhaustive]
        pub enum ErrorCode {
            $($(#[$attr])* $variant,)+
            /// A code this version of the crate does not know.
            Other(String),
        }

        impl ErrorCode {
            pub fn as_str(&self) -> &str {
                match self {
                    $(Self::$variant => $code,)+
                    Self::Other(code) => code,
                }
            }
        }

        impl From<&str> for ErrorCode {
            fn from(code: &str) -> Self {
                match code {
                    $($code => Self::$variant,)+
                    other => Self::Other(other.to_owned()),
                }
            }
        }
    };
}

error_codes! {
    // Raised by the API itself.
    /// The body of a transaction submit is not a transaction request: not
    /// JSON, an unknown or missing field, or a value of the wrong type. The
    /// other checks of a submit have their own codes.
    InvalidPayload = "invalidPayload",
    InvalidRequest = "invalidRequest",
    InvalidAddress = "invalidAddress",
    InvalidHash = "invalidHash",
    ExpiryOutOfRange = "expiryOutOfRange",
    TransactionNotFound = "transactionNotFound",
    /// No outcome by the deadline. The transaction can still execute until it
    /// expires: send the same signed bytes again to learn the outcome.
    TransactionNotIncluded = "transactionNotIncluded",
    RateLimited = "rateLimited",
    PayloadTooLarge = "payloadTooLarge",
    NotFound = "notFound",
    MethodNotAllowed = "methodNotAllowed",
    /// The server failed. `data.errorId` names the failure in its log.
    Internal = "internal",
    /// Nothing happened. Retry later; resending the same signed bytes is safe.
    ServiceUnavailable = "serviceUnavailable",
    ApiDisabled = "apiDisabled",
    MarketNotFound = "marketNotFound",
    InvalidNlevels = "invalidNlevels",
    InvalidResolution = "invalidResolution",
    InvalidCursor = "invalidCursor",
    InvalidLimit = "invalidLimit",
    InvalidTimeRange = "invalidTimeRange",
    InvalidHistoryKind = "invalidHistoryKind",
    InvalidTopic = "invalidTopic",
    UnknownMarket = "unknownMarket",
    TooManySubscriptions = "tooManySubscriptions",
    ReferralCodeNotFound = "referralCodeNotFound",
    InviteCodeNotFound = "inviteCodeNotFound",
    InviteCodeUsed = "inviteCodeUsed",
    TooManyInviteCodes = "tooManyInviteCodes",
    SignatureExpired = "signatureExpired",

    // Envelope checks.
    InvalidSignature = "invalidSignature",
    InvalidNonce = "invalidNonce",
    NonceAlreadyUsed = "nonceAlreadyUsed",
    TransactionExpired = "transactionExpired",
    BadChainId = "badChainId",
    InvalidPayloadField = "invalidPayloadField",

    // Accounts and authorization.
    AccountNotFoundDepositFirst = "accountNotFoundDepositFirst",
    SignerNotAuthorizedForAccount = "signerNotAuthorizedForAccount",
    UnauthorizedOrderCancel = "unauthorizedOrderCancel",
    UnauthorizedOrderModify = "unauthorizedOrderModify",
    NotWhitelisted = "notWhitelisted",
    TradingKeyAlreadyRegistered = "tradingKeyAlreadyRegistered",
    TransactionAccountMustEqualSigner = "transactionAccountMustEqualSigner",
    TradingKeyMustTargetMasterAccount = "tradingKeyMustTargetMasterAccount",
    TradingKeyNotFound = "tradingKeyNotFound",
    TradingKeyNotOwnedByAccount = "tradingKeyNotOwnedByAccount",
    TradingKeyNameTooLong = "tradingKeyNameTooLong",
    SubaccountLimitReached = "subaccountLimitReached",
    SameAccount = "sameAccount",
    CannotChangeMarginMode = "cannotChangeMarginMode",
    CannotChangeLeverageWithOpenOrders = "cannotChangeLeverageWithOpenOrders",
    CannotLowerIsolatedLeverage = "cannotLowerIsolatedLeverage",
    InvalidLeverage = "invalidLeverage",
    NoIsolatedPosition = "noIsolatedPosition",
    InsufficientBalance = "insufficientBalance",
    InvalidTransferAmount = "invalidTransferAmount",
    WithdrawalAmountBelowFee = "withdrawalAmountBelowFee",
    InvalidWithdrawalFee = "invalidWithdrawalFee",

    // Referrals and invites.
    SelfReferral = "selfReferral",
    InvalidReferrer = "invalidReferrer",
    ReferrerNotWhitelisted = "referrerNotWhitelisted",
    ReferrerAlreadyBound = "referrerAlreadyBound",
    ReferrerNotQualified = "referrerNotQualified",
    BindReferrerClosed = "bindReferrerClosed",
    InvitesNotEnabled = "invitesNotEnabled",
    ReferralCodeAlreadyOwned = "referralCodeAlreadyOwned",
    ReferralCodeTaken = "referralCodeTaken",
    NoSeats = "noSeats",
    NoSeatsLeft = "noSeatsLeft",
    AlreadyHasAccess = "alreadyHasAccess",
    AccessRevoked = "accessRevoked",
    InviterNoAccess = "inviterNoAccess",
    NoReferralRewards = "noReferralRewards",

    // Markets and orders.
    MarketNotAcceptingOrders = "marketNotAcceptingOrders",
    MarketPostOnlyMode = "marketPostOnlyMode",
    InvalidOrderSize = "invalidOrderSize",
    InvalidLotSize = "invalidLotSize",
    InvalidTickSize = "invalidTickSize",
    InvalidPrice = "invalidPrice",
    InvalidSlippage = "invalidSlippage",
    ReduceOnlyNoPosition = "reduceOnlyNoPosition",
    ReduceOnlySizeExceedsPosition = "reduceOnlySizeExceedsPosition",
    TooManyRestingOrders = "tooManyRestingOrders",
    OrderNotionalTooLarge = "orderNotionalTooLarge",
    OrderPriceOutsideBand = "orderPriceOutsideBand",
    InvalidTriggerPrice = "invalidTriggerPrice",
    TriggerLimitTooFar = "triggerLimitTooFar",
    TooManyTriggerOrders = "tooManyTriggerOrders",
    InvalidTriggerOrder = "invalidTriggerOrder",
    TakerQueueFull = "takerQueueFull",
    IsolatedMarginOnly = "isolatedMarginOnly",
    OracleDegraded = "oracleDegraded",
    OracleHalted = "oracleHalted",
    OracleStale = "oracleStale",
    MarkPriceUnavailable = "markPriceUnavailable",
    OrderNotFound = "orderNotFound",
    DuplicateClientOrderId = "duplicateClientOrderId",

    // Risk.
    InsufficientMargin = "insufficientMargin",
    PreLiquidationSizeIncrease = "preLiquidationSizeIncrease",
    PreLiquidationHealthRatioDecrease = "preLiquidationHealthRatioDecrease",
    OpenInterestCapExceeded = "openInterestCapExceeded",

    // Protocol vault.
    DepositCapExceeded = "depositCapExceeded",
    NonPositiveDepositAmount = "nonPositiveDepositAmount",
    NonPositiveWithdrawalShares = "nonPositiveWithdrawalShares",
    InsufficientShares = "insufficientShares",
    InsufficientVaultBalance = "insufficientVaultBalance",
    WithdrawalNotFound = "withdrawalNotFound",
    WithdrawalNotYetMature = "withdrawalNotYetMature",
    InsufficientVaultLiquidity = "insufficientVaultLiquidity",
    VaultInsolvent = "vaultInsolvent",
    OperationNotAllowedForVault = "operationNotAllowedForVault",
}

impl fmt::Display for ErrorCode {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(self.as_str())
    }
}

impl Serialize for ErrorCode {
    fn serialize<S: Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        serializer.serialize_str(self.as_str())
    }
}

impl<'de> Deserialize<'de> for ErrorCode {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        let code = String::deserialize(deserializer)?;
        Ok(Self::from(code.as_str()))
    }
}
