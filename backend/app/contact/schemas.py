from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints

# Single-line fields: control characters are refused so they can never reach an
# email header or forge extra lines in the message.
SingleLine = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f]*$"
    ),
]


class ContactRequest(BaseModel):
    name: SingleLine
    email: EmailStr
    company: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=120, pattern=r"^[^\x00-\x1f\x7f]*$"),
    ] = ""
    topic: Literal["sales", "support", "security", "partnership", "other"]
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=10, max_length=5000)
    ]
    # Honeypot: hidden in the form, so only bots fill it in.
    website: str = Field(default="", max_length=200)


class ContactAccepted(BaseModel):
    received: bool = True
