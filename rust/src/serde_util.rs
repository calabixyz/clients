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

/// A decimal in canonical plain form (no trailing fractional zeros, no `-0`),
/// as a string in both JSON and BCS.
pub(crate) mod decimal {
    use rust_decimal::Decimal;
    use serde::{Deserialize, Deserializer, Serializer, de::Error};

    pub(crate) fn canonical(value: Decimal) -> Decimal {
        if value.is_zero() {
            Decimal::ZERO
        } else {
            value.normalize()
        }
    }

    pub(crate) fn serialize<S: Serializer>(value: &Decimal, serializer: S) -> Result<S::Ok, S::Error> {
        rust_decimal::serde::str::serialize(&canonical(*value), serializer)
    }

    pub(crate) fn deserialize<'de, D: Deserializer<'de>>(deserializer: D) -> Result<Decimal, D::Error> {
        if deserializer.is_human_readable() {
            rust_decimal::serde::str::deserialize(deserializer).map(canonical)
        } else {
            let text = String::deserialize(deserializer)?;
            let value: Decimal = text.parse().map_err(D::Error::custom)?;
            let normalized = canonical(value);
            if text != normalized.to_string() {
                return Err(D::Error::custom(format!("decimal is not canonical: {text:?}")));
            }
            Ok(normalized)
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
