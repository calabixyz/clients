//! Field encodings that differ between JSON (the request body) and BCS (the
//! signed bytes). Each one branches on `is_human_readable`.

/// An address: `0x` hex in JSON, 20 bytes with no length prefix in BCS.
pub(crate) mod address {
    use alloy_primitives::Address;
    use serde::{Deserialize, Deserializer, Serialize, Serializer};

    pub(crate) fn serialize<S: Serializer>(address: &Address, serializer: S) -> Result<S::Ok, S::Error> {
        if serializer.is_human_readable() {
            address.serialize(serializer)
        } else {
            address.0.0.serialize(serializer)
        }
    }

    pub(crate) fn deserialize<'de, D: Deserializer<'de>>(deserializer: D) -> Result<Address, D::Error> {
        if deserializer.is_human_readable() {
            Address::deserialize(deserializer)
        } else {
            <[u8; 20]>::deserialize(deserializer).map(Address::from)
        }
    }
}

/// `vaultRequestWithdraw.amount`: an optional decimal in JSON. BCS writes one
/// decimal string, with `"0"` for `null` (the whole balance), so records from
/// before the field became optional still decode.
pub(crate) mod vault_amount {
    use rust_decimal::Decimal;
    use serde::{Deserializer, Serializer};

    pub(crate) fn serialize<S: Serializer>(amount: &Option<Decimal>, serializer: S) -> Result<S::Ok, S::Error> {
        if serializer.is_human_readable() {
            rust_decimal::serde::str_option::serialize(amount, serializer)
        } else {
            rust_decimal::serde::str::serialize(&amount.unwrap_or(Decimal::ZERO), serializer)
        }
    }

    pub(crate) fn deserialize<'de, D: Deserializer<'de>>(deserializer: D) -> Result<Option<Decimal>, D::Error> {
        if deserializer.is_human_readable() {
            rust_decimal::serde::str_option::deserialize(deserializer)
        } else {
            let amount = rust_decimal::serde::str::deserialize(deserializer)?;
            Ok((!amount.is_zero()).then_some(amount))
        }
    }
}

/// A signature as `0x` followed by 65 bytes of hex (`r ‖ s ‖ v`).
pub(crate) mod signature {
    use alloy_primitives::{Signature, hex};
    use serde::{Deserialize, Deserializer, Serializer, de::Error};

    pub(crate) fn serialize<S: Serializer>(signature: &Signature, serializer: S) -> Result<S::Ok, S::Error> {
        serializer.serialize_str(&hex::encode_prefixed(signature.as_bytes()))
    }

    pub(crate) fn deserialize<'de, D: Deserializer<'de>>(deserializer: D) -> Result<Signature, D::Error> {
        let text = String::deserialize(deserializer)?;
        let bytes = hex::decode(text).map_err(D::Error::custom)?;
        Signature::try_from(bytes.as_slice()).map_err(D::Error::custom)
    }
}
