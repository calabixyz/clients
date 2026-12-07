use std::time::Duration;

use alloy_primitives::{Address, B256};
use reqwest::{Response, StatusCode, header::HeaderMap};
use serde::{Deserialize, Serialize, de::DeserializeOwned};
use url::Url;

use crate::{
    ApiError, Error, ErrorDetails, MAINNET_REST_URL, SignedTransaction,
    invite::{InviteCodesRequest, InviteRedeemRequest},
    types::{
        AccountState, ApiVersionResponse, CandleResolution, CandlesResponse, CommittedTransaction, FeesResponse,
        FillsResponse, FundingResponse, InviteCodeView, InviteCodesResponse, InviteRedeemResponse, L2Book,
        LeaderboardResponse, LedgerEntryKind, LedgerResponse, MarketId, MarketState, MarketsResponse, MetaResponse,
        OrdersResponse, PortfolioRange, PortfolioResponse, RefereesResponse, ReferralCodeView, ReferralConfigView,
        ReferralSummary, SignerNonces, TransactionOutcome, VaultAccountResponse, VaultResponse, WhitelistStatus,
    },
};

/// A client of the exchange REST API.
///
/// Errors: a refused request is [`Error::Api`] with the server's code. A
/// transaction whose payload failed is [`Error::Failed`]; its nonce is used.
#[derive(Clone, Debug)]
pub struct RestClient {
    http: reqwest::Client,
    base_url: String,
}

/// Pagination and time range of the history lists. Lists are newest first.
#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct HistoryQuery {
    /// 1 to 1,000. The server's default is 100.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub limit: Option<u32>,
    /// The previous page's `next_cursor`. Valid only for the same list,
    /// address and time range.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub cursor: Option<String>,
    /// Unix milliseconds, inclusive.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub start_time: Option<u64>,
    /// Unix milliseconds, inclusive.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub end_time: Option<u64>,
}

impl HistoryQuery {
    /// The same query for the page after `cursor`.
    pub fn page(&self, cursor: impl Into<String>) -> Self {
        Self {
            cursor: Some(cursor.into()),
            ..self.clone()
        }
    }
}

/// `GET /v1/markets/:marketId/candles`. The answer holds the newest `limit`
/// bars in the range, oldest first.
#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct CandlesQuery {
    pub resolution: CandleResolution,
    /// Earliest open time, unix milliseconds, inclusive.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub start_time: Option<u64>,
    /// Latest open time, unix milliseconds, inclusive.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub end_time: Option<u64>,
    /// 1 to 1,000. The server's default is 500.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub limit: Option<u32>,
}

impl CandlesQuery {
    pub fn new(resolution: CandleResolution) -> Self {
        Self {
            resolution,
            start_time: None,
            end_time: None,
            limit: None,
        }
    }
}

/// The server refuses unknown query parameters, so an empty query sends none.
#[derive(Serialize)]
struct NoQuery {}

impl RestClient {
    /// `base_url` is the API's origin, such as `https://api.calabi.xyz`.
    pub fn new(base_url: &str) -> Result<Self, Error> {
        Self::with_http_client(base_url, reqwest::Client::new())
    }

    pub fn mainnet() -> Self {
        Self::new(MAINNET_REST_URL).expect("the mainnet URL is valid")
    }

    pub fn with_http_client(base_url: &str, http: reqwest::Client) -> Result<Self, Error> {
        Url::parse(base_url)?;
        Ok(Self {
            http,
            base_url: base_url.trim_end_matches('/').to_owned(),
        })
    }

    pub fn base_url(&self) -> &str {
        &self.base_url
    }

    // ─── Server ──────────────────────────────────────────────────────────────

    pub async fn healthy(&self) -> Result<(), Error> {
        self.get::<serde_json::Value>("/v1/-/healthy", &NoQuery {})
            .await
            .map(drop)
    }

    pub async fn api_version(&self) -> Result<u32, Error> {
        let response: ApiVersionResponse = self.get("/v1/version", &NoQuery {}).await?;
        Ok(response.api_version)
    }

    // ─── Markets ─────────────────────────────────────────────────────────────

    pub async fn meta(&self) -> Result<MetaResponse, Error> {
        self.get("/v1/meta", &NoQuery {}).await
    }

    pub async fn markets(&self) -> Result<MarketsResponse, Error> {
        self.get("/v1/markets", &NoQuery {}).await
    }

    pub async fn market(&self, market_id: MarketId) -> Result<MarketState, Error> {
        self.get(&format!("/v1/markets/{market_id}"), &NoQuery {}).await
    }

    /// `nlevels` is 1 to 10; the server's default is 10.
    pub async fn l2_book(&self, market_id: MarketId, nlevels: Option<u8>) -> Result<L2Book, Error> {
        #[derive(Serialize)]
        struct Query {
            #[serde(skip_serializing_if = "Option::is_none")]
            nlevels: Option<u8>,
        }
        self.get(&format!("/v1/markets/{market_id}/l2Book"), &Query { nlevels })
            .await
    }

    pub async fn candles(&self, market_id: MarketId, query: &CandlesQuery) -> Result<CandlesResponse, Error> {
        self.get(&format!("/v1/markets/{market_id}/candles"), query).await
    }

    /// The fee tiers, and with `address` the tier that account trades at.
    pub async fn fees(&self, address: Option<Address>) -> Result<FeesResponse, Error> {
        #[derive(Serialize)]
        struct Query {
            #[serde(skip_serializing_if = "Option::is_none")]
            address: Option<Address>,
        }
        self.get("/v1/fees", &Query { address }).await
    }

    // ─── Accounts ────────────────────────────────────────────────────────────

    pub async fn account(&self, address: Address) -> Result<AccountState, Error> {
        self.get(&format!("/v1/accounts/{address:#x}"), &NoQuery {}).await
    }

    pub async fn whitelisted(&self, address: Address) -> Result<WhitelistStatus, Error> {
        self.get(&format!("/v1/accounts/{address:#x}/whitelisted"), &NoQuery {})
            .await
    }

    /// The highest nonce `signer` used. Nonces are per signer, not per
    /// account.
    pub async fn nonces(&self, signer: Address) -> Result<SignerNonces, Error> {
        self.get(&format!("/v1/accounts/{signer:#x}/nonces"), &NoQuery {}).await
    }

    pub async fn orders(&self, address: Address, query: &HistoryQuery) -> Result<OrdersResponse, Error> {
        self.get(&format!("/v1/accounts/{address:#x}/orders"), query).await
    }

    pub async fn fills(&self, address: Address, query: &HistoryQuery) -> Result<FillsResponse, Error> {
        self.get(&format!("/v1/accounts/{address:#x}/fills"), query).await
    }

    pub async fn funding(&self, address: Address, query: &HistoryQuery) -> Result<FundingResponse, Error> {
        self.get(&format!("/v1/accounts/{address:#x}/funding"), query).await
    }

    /// The account's ledger. An empty `kinds` lists every kind.
    pub async fn history(
        &self,
        address: Address,
        query: &HistoryQuery,
        kinds: &[LedgerEntryKind],
    ) -> Result<LedgerResponse, Error> {
        #[derive(Serialize)]
        struct Query<'a> {
            #[serde(flatten)]
            page: &'a HistoryQuery,
            #[serde(skip_serializing_if = "Option::is_none")]
            kind: Option<String>,
        }
        let kind = (!kinds.is_empty()).then(|| kinds.iter().map(|kind| kind.as_str()).collect::<Vec<_>>().join(","));
        self.get(
            &format!("/v1/accounts/{address:#x}/history"),
            &Query { page: query, kind },
        )
        .await
    }

    /// One account's equity over `range`. A master address does not include
    /// its subaccounts.
    pub async fn portfolio(&self, address: Address, range: PortfolioRange) -> Result<PortfolioResponse, Error> {
        #[derive(Serialize)]
        struct Query {
            range: PortfolioRange,
        }
        self.get(&format!("/v1/accounts/{address:#x}/portfolio"), &Query { range })
            .await
    }

    // ─── Referrals and invites ───────────────────────────────────────────────

    pub async fn referral(&self, address: Address) -> Result<ReferralSummary, Error> {
        self.get(&format!("/v1/accounts/{address:#x}/referral"), &NoQuery {})
            .await
    }

    pub async fn referees(&self, address: Address, query: &HistoryQuery) -> Result<RefereesResponse, Error> {
        self.get(&format!("/v1/accounts/{address:#x}/referees"), query).await
    }

    pub async fn referral_config(&self) -> Result<ReferralConfigView, Error> {
        self.get("/v1/referral/config", &NoQuery {}).await
    }

    /// `code` is sent as given: drop a leading `@` and lowercase it first.
    pub async fn referral_code(&self, code: &str) -> Result<ReferralCodeView, Error> {
        self.get(&format!("/v1/referral/codes/{code}"), &NoQuery {}).await
    }

    pub async fn invite_code(&self, code: &str) -> Result<InviteCodeView, Error> {
        self.get(&format!("/v1/invite-codes/{code}"), &NoQuery {}).await
    }

    /// Lists, creates or cancels the wallet's invite codes, by the request's
    /// action.
    pub async fn invite_codes(&self, request: &InviteCodesRequest) -> Result<InviteCodesResponse, Error> {
        self.post(&format!("/v1/invite-codes/{}", request.action().as_str()), request)
            .await
    }

    /// Joins with a referral or invite code. `registration` is the new
    /// wallet's own signed `registerTradingKey`.
    pub async fn redeem_invite(
        &self,
        code: &str,
        registration: SignedTransaction,
    ) -> Result<InviteRedeemResponse, Error> {
        let request = InviteRedeemRequest {
            code: code.to_owned(),
            registration,
        };
        self.post("/v1/invite/redeem", &request).await
    }

    // ─── Vault ───────────────────────────────────────────────────────────────

    pub async fn vault(&self) -> Result<VaultResponse, Error> {
        self.get("/v1/vault", &NoQuery {}).await
    }

    pub async fn vault_account(&self, address: Address) -> Result<VaultAccountResponse, Error> {
        self.get(&format!("/v1/vault/accounts/{address:#x}"), &NoQuery {}).await
    }

    // ─── Leaderboard ─────────────────────────────────────────────────────────

    /// The wallets with a fill at or after `start_time` (unix ms), highest PnL
    /// first. `None`: from the first block. The server keeps each answer for
    /// 30 seconds.
    pub async fn leaderboard(&self, start_time: Option<u64>) -> Result<LeaderboardResponse, Error> {
        #[derive(Serialize)]
        #[serde(rename_all = "camelCase")]
        struct Query {
            #[serde(skip_serializing_if = "Option::is_none")]
            start_time: Option<u64>,
        }
        self.get("/v1/leaderboard", &Query { start_time }).await
    }

    // ─── Transactions ────────────────────────────────────────────────────────

    /// Submits a transaction and waits for its final outcome (at most about
    /// 10 s).
    ///
    /// On [`ErrorCode::TransactionNotIncluded`](crate::ErrorCode) the
    /// transaction can still execute until it expires: submit the same
    /// signed transaction again to learn its outcome.
    pub async fn submit(&self, transaction: &SignedTransaction) -> Result<CommittedTransaction, Error> {
        let response = self
            .http
            .post(self.url("/v1/exchange"))
            .json(transaction)
            .send()
            .await?;
        read_outcome(response).await
    }

    /// The outcome of a transaction by hash, as [`submit`](Self::submit)
    /// answers it.
    pub async fn transaction(&self, hash: B256) -> Result<CommittedTransaction, Error> {
        let response = self
            .http
            .get(self.url(&format!("/v1/transactions/{hash:#x}")))
            .send()
            .await?;
        read_outcome(response).await
    }

    // ─── Plumbing ────────────────────────────────────────────────────────────

    fn url(&self, path: &str) -> String {
        format!("{}{path}", self.base_url)
    }

    async fn get<T: DeserializeOwned>(&self, path: &str, query: &impl Serialize) -> Result<T, Error> {
        let response = self.http.get(self.url(path)).query(query).send().await?;
        read(response).await
    }

    async fn post<T: DeserializeOwned>(&self, path: &str, body: &impl Serialize) -> Result<T, Error> {
        let response = self.http.post(self.url(path)).json(body).send().await?;
        read(response).await
    }
}

/// Every error answer, except a bare 404 or 405, is an `err` envelope.
#[derive(Deserialize)]
struct ErrorEnvelope {
    details: ErrorDetails,
}

async fn read<T: DeserializeOwned>(response: Response) -> Result<T, Error> {
    let status = response.status();
    let retry_after = retry_after(response.headers());
    let body = response.bytes().await?;
    if status.is_success() {
        return Ok(serde_json::from_slice(&body)?);
    }
    match serde_json::from_slice::<ErrorEnvelope>(&body) {
        Ok(envelope) => Err(api_error(status, retry_after, envelope.details)),
        Err(_) => Err(Error::Status(status.as_u16())),
    }
}

/// The transaction routes answer an outcome envelope with every status.
async fn read_outcome(response: Response) -> Result<CommittedTransaction, Error> {
    let status = response.status();
    let retry_after = retry_after(response.headers());
    let body = response.bytes().await?;
    match serde_json::from_slice::<TransactionOutcome>(&body) {
        Ok(TransactionOutcome::Ok(committed)) => Ok(committed),
        Ok(TransactionOutcome::Failed(failed)) => Err(Error::Failed(Box::new(failed))),
        Ok(TransactionOutcome::Err(details)) => Err(api_error(status, retry_after, details)),
        Err(error) if status.is_success() => Err(error.into()),
        Err(_) => Err(Error::Status(status.as_u16())),
    }
}

fn api_error(status: StatusCode, retry_after: Option<Duration>, details: ErrorDetails) -> Error {
    Error::Api(Box::new(ApiError {
        status: Some(status.as_u16()),
        retry_after,
        details,
    }))
}

/// `X-RateLimit-Reset-Ms`, or `Retry-After` in whole seconds.
fn retry_after(headers: &HeaderMap) -> Option<Duration> {
    let header = |name: &str| headers.get(name)?.to_str().ok()?.parse::<u64>().ok();
    header("x-ratelimit-reset-ms")
        .map(Duration::from_millis)
        .or_else(|| header("retry-after").map(Duration::from_secs))
}
