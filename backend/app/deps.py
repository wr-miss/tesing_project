from typing import Annotated

from fastapi import Header

Actor = Annotated[str, Header(alias="X-Actor")]


def actor(x_actor: str | None = Header(default="system", alias="X-Actor")) -> str:
    return x_actor or "system"
