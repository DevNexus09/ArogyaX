from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

BODY_MAX = 20_000


def _clean_tags(tags: list[str]) -> list[str]:
    return list(dict.fromkeys(t.strip() for t in tags if t.strip()))


class NoteFields(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    body: Annotated[str, StringConstraints(max_length=BODY_MAX)] = ""
    tags: Annotated[
        list[Annotated[str, StringConstraints(max_length=50)]],
        Field(max_length=20),
        AfterValidator(_clean_tags),
    ] = []
