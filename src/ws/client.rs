use futures_util::{SinkExt, StreamExt};
use tokio::net::TcpStream;
use tokio_tungstenite::{
    MaybeTlsStream, WebSocketStream, connect_async,
    tungstenite::{Message, client::IntoClientRequest},
};

use super::{ClientMessage, ServerMessage, Subscription};
use crate::{Error, MAINNET_WS_URL};

/// A connection to the WebSocket feed.
///
/// The connection answers the server's pings on its own while
/// [`next_message`](Self::next_message) is polled. Poll it continuously: the
/// server closes a connection that does not read a frame within 15 s.
pub struct WsClient {
    stream: WebSocketStream<MaybeTlsStream<TcpStream>>,
    next_id: u64,
}

impl WsClient {
    pub async fn connect(url: impl IntoClientRequest + Unpin) -> Result<Self, Error> {
        let (stream, _) = connect_async(url).await?;
        Ok(Self { stream, next_id: 1 })
    }

    pub async fn connect_mainnet() -> Result<Self, Error> {
        Self::connect(MAINNET_WS_URL).await
    }

    /// Returns the request id the `subscribed` acknowledgement echoes.
    pub async fn subscribe(&mut self, subscriptions: impl IntoIterator<Item = Subscription>) -> Result<u64, Error> {
        let id = self.take_id();
        self.send(&ClientMessage::Subscribe {
            id: Some(id),
            subscription: subscriptions.into_iter().collect(),
        })
        .await?;
        Ok(id)
    }

    /// Returns the request id the `unsubscribed` acknowledgement echoes.
    pub async fn unsubscribe(&mut self, subscriptions: impl IntoIterator<Item = Subscription>) -> Result<u64, Error> {
        let id = self.take_id();
        self.send(&ClientMessage::Unsubscribe {
            id: Some(id),
            subscription: subscriptions.into_iter().collect(),
        })
        .await?;
        Ok(id)
    }

    /// Sends an application-level ping. The server answers with
    /// [`ServerMessage::Pong`].
    pub async fn ping(&mut self) -> Result<(), Error> {
        self.send(&ClientMessage::Ping).await
    }

    pub async fn send(&mut self, message: &ClientMessage) -> Result<(), Error> {
        let text = serde_json::to_string(message)?;
        self.stream.send(Message::text(text)).await?;
        Ok(())
    }

    /// The next message from the server. `None` once the connection is
    /// closed.
    pub async fn next_message(&mut self) -> Option<Result<ServerMessage, Error>> {
        while let Some(frame) = self.stream.next().await {
            match frame {
                Ok(Message::Text(text)) => return Some(serde_json::from_str(text.as_str()).map_err(Error::from)),
                Ok(Message::Close(_)) => return None,
                // The server sends text only. Pings are answered by the stream.
                Ok(_) => continue,
                Err(error) => return Some(Err(error.into())),
            }
        }
        None
    }

    pub async fn close(mut self) -> Result<(), Error> {
        self.stream.close(None).await?;
        Ok(())
    }

    fn take_id(&mut self) -> u64 {
        let id = self.next_id;
        self.next_id += 1;
        id
    }
}
