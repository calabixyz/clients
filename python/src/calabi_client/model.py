from typing import dataclass_transform

import msgspec


# msgspec passes `frozen` and `kw_only` down to subclasses, but type checkers
# read them from each class statement. The transform tells them the defaults.
@dataclass_transform(field_specifiers=(msgspec.field,), frozen_default=True, kw_only_default=True)
class Model(msgspec.Struct, rename="camel", frozen=True, kw_only=True):
    """A JSON object of the API: camelCase on the wire, snake_case here.

    Unknown fields are ignored, so a newer server does not break an older
    client.
    """
